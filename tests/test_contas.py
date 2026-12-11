"""Finanças: contas, lançamentos, transferência fixa entre contas e a virada do mês (ADR 0018).

Os testes montam as contas do jeito dela (faturamento no "Banco A", salário de R$ 1.800 para o
"Banco B", despesas pessoais no "Banco C"), com nomes fictícios.
"""

from datetime import date

from sqlmodel import select

from app import contas, financeiro, servicos
from app.models import ContaFinanceira, EntradaConta, Lancamento, MesFinanceiro, Paciente, Sessao, Transferencia

HOJE = date.today()
MES = HOJE.replace(day=1)
MES_PASSADO = servicos.mes_anterior(MES)
RETRASADO = servicos.mes_anterior(MES_PASSADO)


def _conta(s, nome, entrada=EntradaConta.NENHUMA, origem=None, valor=None, rotulo=None):
    conta = ContaFinanceira(nome=nome, entrada=entrada, origem_id=origem.id if origem else None,
                            valor_fixo_centavos=valor, rotulo_fixo=rotulo)
    s.add(conta)
    s.commit()
    return conta


def _contas_dela(s):
    a = _conta(s, "Banco A", EntradaConta.FATURAMENTO)
    b = _conta(s, "Banco B", EntradaConta.TRANSFERENCIA, origem=a, valor=180000, rotulo="Salário")
    c = _conta(s, "Banco C")
    return a, b, c


def _despesa(s, conta, mes, nome="Despesa", valor=10000, fixa=False, receita=False):
    d = Lancamento(conta_id=conta.id, mes=mes, nome=nome, valor_centavos=valor, fixa=fixa, receita=receita)
    s.add(d)
    s.commit()
    return d


def _sessao_paga(s, valor, dia=HOJE):
    p = Paciente(nome="Paciente Fictício", nascimento=date(1990, 1, 1), contato="(11) 90000-0000",
                 data_inicio=date(2024, 1, 1))
    s.add(p)
    s.commit()
    sessao = Sessao(paciente_id=p.id, data_sessao=dia, observacao="Sessão de teste.", valor_centavos=valor)
    s.add(sessao)
    s.commit()
    financeiro.marcar_pago(s, sessao)
    return sessao


def _cartao(tela, conta):
    return next(c for c in tela.cartoes if c.conta.id == conta.id)


# ---------- começa vazio ----------

def test_comeca_sem_nenhuma_conta(cliente, sessao_db):
    html = cliente.get("/financeiro").text
    assert "Nenhuma conta cadastrada ainda." in html
    assert 'href="/financeiro/contas"' in html
    assert sessao_db.exec(select(ContaFinanceira)).all() == []


def test_menu_tem_o_financeiro(cliente):
    assert 'href="/financeiro"' in cliente.get("/").text


# ---------- cadastrar as contas ----------

def _form_conta(**campos):
    return dict(nome="Banco A", entrada="faturamento", origem_id="", valor="", rotulo="") | campos


def test_cadastrar_as_tres_contas_pela_tela(cliente, sessao_db):
    assert cliente.post("/financeiro/contas", data=_form_conta(), follow_redirects=False).status_code == 303
    a = sessao_db.exec(select(ContaFinanceira)).one()
    cliente.post("/financeiro/contas", data=_form_conta(nome="Banco B", entrada="transferencia",
                                                       origem_id=str(a.id), valor="1.800,00", rotulo="Salário"))
    cliente.post("/financeiro/contas", data=_form_conta(nome="Banco C", entrada="nenhuma"))
    a, b, c = sessao_db.exec(select(ContaFinanceira).order_by(ContaFinanceira.id)).all()
    assert (a.entrada, b.entrada, c.entrada) == (EntradaConta.FATURAMENTO, EntradaConta.TRANSFERENCIA, EntradaConta.NENHUMA)
    assert (b.origem_id, b.valor_fixo_centavos, b.rotulo_fixo) == (a.id, 180000, "Salário")
    html = cliente.get("/financeiro/contas").text
    assert "Salário de R$ 1.800,00" in html and "da conta Banco A" in html


def test_so_uma_conta_recebe_o_faturamento(cliente, sessao_db):
    _conta(sessao_db, "Banco A", EntradaConta.FATURAMENTO)
    resposta = cliente.post("/financeiro/contas", data=_form_conta(nome="Banco B"))
    assert resposta.status_code == 422
    assert "O faturamento já cai na conta Banco A" in resposta.text


def test_valor_fixo_precisa_de_origem_e_valor(sessao_db):
    erros, _ = contas.validar_conta(sessao_db, "Banco B", "transferencia", "", "", "")
    assert set(erros) == {"origem_id", "valor"}


def test_valor_fixo_nao_sai_da_propria_conta(sessao_db):
    b = _conta(sessao_db, "Banco B")
    erros, _ = contas.validar_conta(sessao_db, "Banco B", "transferencia", str(b.id), "100", "", conta_id=b.id)
    assert "origem_id" in erros


def test_nome_da_conta_obrigatorio_e_sem_repetir(sessao_db):
    _conta(sessao_db, "Banco A")
    assert "nome" in contas.validar_conta(sessao_db, "  ", "nenhuma", "", "", "")[0]
    assert "nome" in contas.validar_conta(sessao_db, "banco a", "nenhuma", "", "", "")[0]


def test_nome_da_transferencia_tem_padrao(sessao_db):
    a = _conta(sessao_db, "Banco A")
    _, dados = contas.validar_conta(sessao_db, "Banco B", "transferencia", str(a.id), "1800", "  ")
    assert dados.rotulo_fixo == "Transferência fixa"


# ---------- o mês na tela ----------

def test_mes_com_as_contas_dela(cliente, sessao_db):
    a, b, c = _contas_dela(sessao_db)
    _sessao_paga(sessao_db, 300000)
    html = cliente.get("/financeiro").text  # abre o mês: cria o salário do mês
    _despesa(sessao_db, a, MES, "Aluguel da sala", 10000, fixa=True)
    _despesa(sessao_db, b, MES, "Mercado", 10000)
    _despesa(sessao_db, c, MES, "Cartão", 10000)

    tela = contas.mes_na_tela(sessao_db, HOJE)
    ca, cb, cc = (_cartao(tela, x) for x in (a, b, c))
    assert ca.faturamento == 300000 and ca.saldo == 300000 - 180000 - 10000
    assert [t.valor_centavos for t in cb.entradas] == [180000] and cb.saldo == 180000 - 10000
    assert not cc.tem_entrada and cc.total_despesas == 10000
    assert tela.total_despesas == 30000

    html = cliente.get("/financeiro").text
    assert "Faturamento de" in html and "R$ 3.000,00" in html
    assert "Transferência fixa da conta Banco A" in html and "Para a conta Banco B" in html
    assert "R$ 1.100,00" in html  # saldo do Banco A
    assert "R$ 1.700,00" in html  # saldo do Banco B
    assert "Total das despesas" in html


def test_faturamento_e_o_mesmo_do_painel(sessao_db):
    a = _conta(sessao_db, "Banco A", EntradaConta.FATURAMENTO)
    _sessao_paga(sessao_db, 15000)
    _sessao_paga(sessao_db, 20000, dia=MES_PASSADO)  # outro mês: não conta
    sessao_db.add(Sessao(paciente_id=1, data_sessao=HOJE, observacao="Pendente.", valor_centavos=50000))
    sessao_db.commit()
    contas.abrir_mes_atual(sessao_db, HOJE)
    assert _cartao(contas.mes_na_tela(sessao_db, HOJE), a).faturamento == financeiro.ganhos_do_mes(sessao_db, HOJE).recebido == 15000


def test_saldo_negativo_aparece_com_sinal(cliente, sessao_db):
    a = _conta(sessao_db, "Banco A", EntradaConta.FATURAMENTO)
    cliente.get("/financeiro")
    _despesa(sessao_db, a, MES, "Aluguel", 50000)
    assert "−R$ 500,00" in cliente.get("/financeiro").text


def test_mes_futuro_mostra_o_atual(cliente, sessao_db):
    _contas_dela(sessao_db)
    futuro = servicos.mes_seguinte(MES).strftime("%Y-%m")
    html = cliente.get(f"/financeiro?mes={futuro}").text
    assert f"{servicos.MESES[MES.month - 1]} de {MES.year}" in html


def test_mes_passado_sem_registro(cliente, sessao_db):
    _contas_dela(sessao_db)
    html = cliente.get(f"/financeiro?mes={MES_PASSADO.strftime('%Y-%m')}").text
    assert "Nada registrado em" in html
    assert sessao_db.get(MesFinanceiro, MES_PASSADO) is None


# ---------- virada do mês ----------

def test_virada_do_mes_traz_so_as_fixas(sessao_db):
    a, b, c = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, MES_PASSADO)
    _despesa(sessao_db, a, MES_PASSADO, "Aluguel", 90000, fixa=True)
    _despesa(sessao_db, c, MES_PASSADO, "Internet", 12000, fixa=True)
    _despesa(sessao_db, c, MES_PASSADO, "Presente", 5000, fixa=False)

    contas.abrir_mes_atual(sessao_db, HOJE)
    novas = sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES).order_by(Lancamento.id)).all()
    assert [(d.conta_id, d.nome, d.valor_centavos, d.fixa) for d in novas] == [
        (a.id, "Aluguel", 90000, True), (c.id, "Internet", 12000, True)]
    salario = sessao_db.exec(select(Transferencia).where(Transferencia.mes == MES)).one()
    assert (salario.origem_id, salario.destino_id, salario.valor_centavos) == (a.id, b.id, 180000)
    # O mês passado continua como estava.
    assert len(sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES_PASSADO)).all()) == 3


def test_abrir_o_mes_duas_vezes_nao_duplica(sessao_db):
    a, _, _ = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, MES_PASSADO)
    _despesa(sessao_db, a, MES_PASSADO, "Aluguel", 90000, fixa=True)
    contas.abrir_mes_atual(sessao_db, HOJE)
    contas.abrir_mes_atual(sessao_db, HOJE)
    assert len(sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES)).all()) == 1
    assert len(sessao_db.exec(select(Transferencia).where(Transferencia.mes == MES)).all()) == 1


def test_mes_sem_uso_copia_do_ultimo_aberto(sessao_db):
    a, _, _ = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, RETRASADO)
    _despesa(sessao_db, a, RETRASADO, "Aluguel", 90000, fixa=True)
    contas.abrir_mes_atual(sessao_db, HOJE)  # pulou o mês passado
    assert [d.nome for d in sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES))] == ["Aluguel"]


def test_despesa_fixa_excluida_nao_volta(sessao_db):
    a, _, _ = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, MES_PASSADO)
    d = _despesa(sessao_db, a, MES_PASSADO, "Academia", 10000, fixa=True)
    sessao_db.delete(d)
    sessao_db.commit()
    contas.abrir_mes_atual(sessao_db, HOJE)
    assert sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES)).all() == []


def test_conta_removida_nao_volta_no_mes_seguinte(sessao_db):
    a, _, c = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, MES_PASSADO)
    _despesa(sessao_db, c, MES_PASSADO, "Internet", 12000, fixa=True)
    contas.remover_conta(sessao_db, c, MES_PASSADO)
    contas.abrir_mes_atual(sessao_db, HOJE)
    assert sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES)).all() == []
    assert c.id in {x.conta.id for x in contas.mes_na_tela(sessao_db, MES_PASSADO).cartoes}
    assert c.id not in {x.conta.id for x in contas.mes_na_tela(sessao_db, MES).cartoes}


# ---------- despesas ----------

def _form_despesa(conta, **campos):
    return dict(conta_id=str(conta.id), mes=MES.strftime("%Y-%m"), nome="Internet", valor="120,00",
                tipo="fixa", descricao="Plano de 500 MB") | campos


def test_adicionar_despesa_pelo_popup(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    resposta = cliente.post("/financeiro/lancamentos", data=_form_despesa(c), follow_redirects=False)
    assert resposta.status_code == 303 and resposta.headers["location"].endswith(f"#conta-{c.id}")
    d = sessao_db.exec(select(Lancamento)).one()
    assert (d.conta_id, d.mes, d.nome, d.valor_centavos, d.fixa, d.descricao) == (
        c.id, MES, "Internet", 12000, True, "Plano de 500 MB")
    html = cliente.get("/financeiro").text
    assert 'value="Internet"' in html and "Plano de 500 MB" in html and "Fixa" in html


def test_despesa_invalida_reabre_o_popup(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    resposta = cliente.post("/financeiro/lancamentos", data=_form_despesa(c, nome=" ", valor="abc", tipo="variavel"))
    assert resposta.status_code == 422
    assert "data-abrir" in resposta.text
    assert "Informe o nome." in resposta.text and "Valor inválido" in resposta.text
    assert 'value="variavel" checked' in resposta.text
    assert sessao_db.exec(select(Lancamento)).all() == []


def test_nao_adiciona_em_mes_que_nao_foi_aberto(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    resposta = cliente.post("/financeiro/lancamentos", data=_form_despesa(c, mes=MES_PASSADO.strftime("%Y-%m")))
    assert resposta.status_code == 422


def test_editar_despesa_pelo_popup(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    d = _despesa(sessao_db, c, MES, "Internet", 12000, fixa=True)
    cliente.post(f"/financeiro/lancamentos/{d.id}", data=_form_despesa(c, nome="Internet nova", valor="99,90",
                                                                   tipo="variavel", descricao=""))
    sessao_db.refresh(d)
    assert (d.nome, d.valor_centavos, d.fixa, d.descricao) == ("Internet nova", 9990, False, None)


def test_editar_na_linha_salva_sem_recarregar(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    d = _despesa(sessao_db, c, MES, "Internet", 12000)
    resposta = cliente.post(f"/financeiro/lancamentos/{d.id}/rapido", data={"nome": "Luz", "valor": "250"})
    assert resposta.status_code == 204
    sessao_db.refresh(d)
    assert (d.nome, d.valor_centavos) == ("Luz", 25000)


def test_editar_na_linha_recusa_valor_errado(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    d = _despesa(sessao_db, c, MES, "Internet", 12000)
    resposta = cliente.post(f"/financeiro/lancamentos/{d.id}/rapido", data={"nome": "Internet", "valor": "12x"})
    assert resposta.status_code == 422 and "Valor inválido" in resposta.json()["erro"]
    sessao_db.refresh(d)
    assert d.valor_centavos == 12000


def test_excluir_despesa(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    d = _despesa(sessao_db, c, MES, "Internet", 12000)
    resposta = cliente.post(f"/financeiro/lancamentos/{d.id}/excluir", follow_redirects=False)
    assert resposta.status_code == 303
    assert sessao_db.exec(select(Lancamento)).all() == []


# ---------- valor fixo (salário) ----------

def test_mudar_o_salario_no_mes_atual_vale_para_os_proximos(cliente, sessao_db):
    _, b, _ = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    salario = sessao_db.exec(select(Transferencia)).one()
    assert cliente.post(f"/financeiro/transferencias/{salario.id}/valor", data={"valor": "2.000"}).status_code == 204
    sessao_db.refresh(salario)
    sessao_db.refresh(b)
    assert salario.valor_centavos == b.valor_fixo_centavos == 200000


def test_mudar_o_salario_de_um_mes_passado_nao_muda_o_padrao(sessao_db):
    _, b, _ = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, MES_PASSADO)
    salario = sessao_db.exec(select(Transferencia)).one()
    contas.mudar_valor_fixo(sessao_db, salario, 150000, HOJE)
    sessao_db.refresh(b)
    assert (salario.valor_centavos, b.valor_fixo_centavos) == (150000, 180000)


def test_salario_recusa_valor_vazio(cliente, sessao_db):
    _contas_dela(sessao_db)
    cliente.get("/financeiro")
    salario = sessao_db.exec(select(Transferencia)).one()
    assert cliente.post(f"/financeiro/transferencias/{salario.id}/valor", data={"valor": ""}).status_code == 422


def test_editar_a_conta_atualiza_o_salario_do_mes(cliente, sessao_db):
    a, b, _ = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    cliente.post(f"/financeiro/contas/{b.id}", data=_form_conta(nome="Banco B", entrada="transferencia",
                                                                origem_id=str(a.id), valor="2.100", rotulo="Pró-labore"))
    salario = sessao_db.exec(select(Transferencia)).one()
    assert (salario.valor_centavos, salario.rotulo) == (210000, "Pró-labore")
    cliente.post(f"/financeiro/contas/{b.id}", data=_form_conta(nome="Banco B", entrada="nenhuma"))
    assert sessao_db.exec(select(Transferencia)).all() == []


def test_conta_nova_entra_no_mes_ja_aberto(cliente, sessao_db):
    a = _conta(sessao_db, "Banco A", EntradaConta.FATURAMENTO)
    cliente.get("/financeiro")
    cliente.post("/financeiro/contas", data=_form_conta(nome="Banco B", entrada="transferencia",
                                                       origem_id=str(a.id), valor="1800", rotulo="Salário"))
    assert sessao_db.exec(select(Transferencia).where(Transferencia.mes == MES)).one().valor_centavos == 180000


# ---------- remover conta ----------

def test_remover_conta_sem_historico_apaga(cliente, sessao_db):
    c = _conta(sessao_db, "Banco C")
    cliente.post(f"/financeiro/contas/{c.id}/remover")
    assert sessao_db.exec(select(ContaFinanceira)).all() == []


def test_remover_conta_com_historico_guarda_os_meses(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    _despesa(sessao_db, c, MES, "Internet", 12000)
    resposta = cliente.post(f"/financeiro/contas/{c.id}/remover")
    assert "continuam guardados" in resposta.text
    sessao_db.refresh(c)
    assert c.ativa is False


def test_nao_remove_conta_de_onde_sai_o_salario(cliente, sessao_db):
    a, _, _ = _contas_dela(sessao_db)
    resposta = cliente.post(f"/financeiro/contas/{a.id}/remover")
    assert "A conta Banco B recebe o valor fixo desta" in resposta.text
    sessao_db.refresh(a)
    assert a.ativa is True


def test_remover_quem_recebe_o_salario_tira_o_salario_do_mes(cliente, sessao_db):
    _, b, _ = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    cliente.post(f"/financeiro/contas/{b.id}/remover")
    assert sessao_db.exec(select(Transferencia)).all() == []
    assert sessao_db.exec(select(ContaFinanceira).where(ContaFinanceira.id == b.id)).first() is None


def test_valor_com_sinal():
    assert financeiro.reais_com_sinal(-10000) == "−R$ 100,00"
    assert financeiro.reais_com_sinal(123456) == "R$ 1.234,56"


# ---------- entradas lançadas à mão e opções que servem para todos ----------

def test_lancar_entrada_avulsa(cliente, sessao_db):
    _, _, c = _contas_dela(sessao_db)
    cliente.get("/financeiro")
    resposta = cliente.post("/financeiro/lancamentos", data=_form_despesa(c, natureza="entrada", nome="Aluguel recebido",
                                                                         valor="900", tipo="fixa", descricao=""),
                            follow_redirects=False)
    assert resposta.status_code == 303
    item = sessao_db.exec(select(Lancamento)).one()
    assert (item.receita, item.nome, item.valor_centavos) == (True, "Aluguel recebido", 90000)
    _despesa(sessao_db, c, MES, "Internet", 12000)
    cartao = _cartao(contas.mes_na_tela(sessao_db, HOJE), c)
    assert cartao.tem_entrada and cartao.total_entradas == 90000 and cartao.saldo == 90000 - 12000
    html = cliente.get("/financeiro").text
    assert "Aluguel recebido" in html and "Saldo do mês" in html


def test_entrada_fixa_volta_no_mes_seguinte(sessao_db):
    _, _, c = _contas_dela(sessao_db)
    contas.abrir_mes_atual(sessao_db, MES_PASSADO)
    _despesa(sessao_db, c, MES_PASSADO, "Rendimento", 5000, fixa=True, receita=True)
    _despesa(sessao_db, c, MES_PASSADO, "Venda avulsa", 7000, fixa=False, receita=True)
    contas.abrir_mes_atual(sessao_db, HOJE)
    novos = sessao_db.exec(select(Lancamento).where(Lancamento.mes == MES)).all()
    assert [(i.nome, i.receita) for i in novos] == [("Rendimento", True)]


def test_conta_sem_entrada_oferece_lancar_entrada(cliente, sessao_db):
    _contas_dela(sessao_db)
    html = cliente.get("/financeiro").text
    assert "Lançar uma entrada nesta conta" in html and "Total das despesas" in html


def test_opcoes_de_entrada_nao_falam_de_consultorio():
    for texto in [*contas.ROTULO_ENTRADA.values(), *contas.AJUDA_ENTRADA.values()]:
        assert "consultório" not in texto.lower() and "terapeuta" not in texto.lower()


def test_tela_de_contas_explica_cada_opcao(cliente):
    html = cliente.get("/financeiro/contas").text
    assert "Faturamento do sistema" in html and "Transferência fixa de outra conta" in html
    assert "Sem entrada automática" in html and "pró-labore" in html
