"""Valor da sessão, pagamento, ganhos do mês e relatório mensal (ADR 0010)."""

from datetime import date

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlmodel import SQLModel, select

from app import financeiro, servicos
from app.models import Paciente, Sessao, StatusPagamento

HOJE = date.today()
MES_PASSADO = servicos.mes_anterior(HOJE)


def _paciente(s, nome="Paciente Fictício"):
    p = Paciente(nome=nome, nascimento=date(1990, 1, 1), contato="(11) 90000-0000", data_inicio=date(2024, 1, 1))
    s.add(p)
    s.commit()
    return p


def _sessao(s, paciente, dia=HOJE, valor=10000, pago=False):
    sessao = Sessao(paciente_id=paciente.id, data_sessao=dia, observacao="Sessão de teste.", valor_centavos=valor)
    s.add(sessao)
    s.commit()
    if pago:
        financeiro.marcar_pago(s, sessao)
    return sessao


# ---------- dinheiro ----------

@pytest.mark.parametrize("texto, centavos", [
    ("100", 10000),
    ("100,5", 10050),
    ("100,50", 10050),
    ("R$ 150", 15000),
    ("1.234,56", 123456),
    ("1234,56", 123456),
    (" 80 ", 8000),
    ("0", 0),
])
def test_ler_valor_aceita_o_jeito_brasileiro(texto, centavos):
    assert financeiro.ler_valor(texto) == centavos


@pytest.mark.parametrize("texto", ["", "   ", None, "R$"])
def test_valor_vazio_vira_nenhum(texto):
    assert financeiro.ler_valor(texto) is None


@pytest.mark.parametrize("texto", ["abc", "100,505", "-50", "1.50", "10.0000", "999999999"])
def test_valor_invalido_da_erro(texto):
    with pytest.raises(ValueError):
        financeiro.ler_valor(texto)


def test_formatar_em_reais():
    assert financeiro.reais(10000) == "R$ 100,00"
    assert financeiro.reais(123456) == "R$ 1.234,56"
    assert financeiro.reais(5) == "R$ 0,05"
    assert financeiro.reais(None) == "—"
    assert financeiro.valor_para_campo(15050) == "150,50"
    assert financeiro.valor_para_campo(None) == ""


# ---------- banco ----------

def test_migracoes_batem_com_os_modelos(engine):
    """Se alguém mudar um modelo e esquecer a migração, este teste avisa."""
    with engine.connect() as conexao:
        diferencas = compare_metadata(MigrationContext.configure(conexao), SQLModel.metadata)
    assert diferencas == []


def test_sessao_nasce_pendente_e_sem_valor(sessao_db):
    p = _paciente(sessao_db)
    sessao = Sessao(paciente_id=p.id, data_sessao=HOJE, observacao="Texto.")
    sessao_db.add(sessao)
    sessao_db.commit()
    sessao_db.refresh(sessao)
    assert sessao.pagamento == StatusPagamento.PENDENTE
    assert sessao.valor_centavos is None and sessao.pago_em is None


def test_marcar_pago_e_desfazer(sessao_db):
    sessao = _sessao(sessao_db, _paciente(sessao_db))
    financeiro.marcar_pago(sessao_db, sessao)
    assert sessao.pagamento == StatusPagamento.PAGO and sessao.pago_em is not None
    financeiro.desfazer_pagamento(sessao_db, sessao)
    assert sessao.pagamento == StatusPagamento.PENDENTE and sessao.pago_em is None


# ---------- ganhos do mês ----------

def test_ganhos_so_contam_sessoes_pagas_do_mes(sessao_db):
    ana, bia = _paciente(sessao_db, "Ana Fictícia"), _paciente(sessao_db, "Bia Fictícia")
    _sessao(sessao_db, ana, valor=10000, pago=True)
    _sessao(sessao_db, ana, valor=10000, pago=False)  # pendente: ainda não é ganho
    _sessao(sessao_db, bia, valor=15000, pago=True)
    _sessao(sessao_db, bia, valor=None)  # sem valor: não entra em nada
    _sessao(sessao_db, bia, dia=MES_PASSADO, valor=20000, pago=True)  # outro mês

    ganhos = financeiro.ganhos_do_mes(sessao_db, HOJE)
    assert ganhos.recebido == 25000
    assert ganhos.a_receber == 10000
    assert ganhos.sessoes_pendentes == 1


def test_pendente_so_vira_ganho_quando_marcado_pago(sessao_db):
    sessao = _sessao(sessao_db, _paciente(sessao_db), valor=12000)
    assert financeiro.ganhos_do_mes(sessao_db, HOJE).recebido == 0
    financeiro.marcar_pago(sessao_db, sessao)
    assert financeiro.ganhos_do_mes(sessao_db, HOJE).recebido == 12000


# ---------- relatório mensal ----------

def test_relatorio_duas_sessoes_de_100_dao_200(sessao_db):
    """O exemplo da terapeuta: duas sessões de R$ 100 pagas -> 2 sessões e R$ 200."""
    p = _paciente(sessao_db, "Carla Fictícia")
    _sessao(sessao_db, p, valor=10000, pago=True)
    _sessao(sessao_db, p, valor=10000, pago=True)
    rel = financeiro.relatorio_mensal(sessao_db, HOJE)
    assert len(rel.linhas) == 1
    linha = rel.linhas[0]
    assert (linha.paciente.nome, linha.sessoes, linha.pago, linha.a_receber) == ("Carla Fictícia", 2, 20000, 0)


def test_relatorio_lista_todos_do_mes_em_ordem_alfabetica(sessao_db):
    bruno, ana, caio = (_paciente(sessao_db, n) for n in ("Bruno Fictício", "ana Fictícia", "Caio Fictício"))
    _sessao(sessao_db, bruno, valor=10000, pago=True)
    _sessao(sessao_db, ana, valor=8000)  # pendente
    _sessao(sessao_db, ana, valor=8000, pago=True)
    _sessao(sessao_db, caio, dia=MES_PASSADO, valor=10000, pago=True)  # fora do mês

    rel = financeiro.relatorio_mensal(sessao_db, HOJE)
    assert [l.paciente.nome for l in rel.linhas] == ["ana Fictícia", "Bruno Fictício"]
    assert (rel.linhas[0].sessoes, rel.linhas[0].pago, rel.linhas[0].a_receber) == (2, 8000, 8000)
    assert (rel.total_sessoes, rel.total_pago, rel.total_a_receber) == (3, 18000, 8000)
    assert [(p.nome, s.valor_centavos) for p, s in rel.pendentes] == [("ana Fictícia", 8000)]


def test_relatorio_conta_sessao_sem_valor(sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p, valor=None)
    linha = financeiro.relatorio_mensal(sessao_db, HOJE).linhas[0]
    assert (linha.sessoes, linha.pago, linha.a_receber) == (1, 0, 0)


def test_relatorio_do_mes_passado(sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p, dia=MES_PASSADO, valor=9000, pago=True)
    assert financeiro.relatorio_mensal(sessao_db, HOJE).linhas == []
    rel = financeiro.relatorio_mensal(sessao_db, MES_PASSADO)
    assert rel.total_pago == 9000 and rel.mes == MES_PASSADO.replace(day=1)


# ---------- telas ----------

def _form_sessao(paciente, **mudancas):
    return {"paciente_id": str(paciente.id), "data_sessao": HOJE.isoformat(), "origem": "atendimento",
            "observacao": "Sessão de teste."} | mudancas


def test_registrar_sessao_com_valor_fica_pendente(cliente, sessao_db):
    p = _paciente(sessao_db)
    r = cliente.post("/sessoes", data=_form_sessao(p, valor="150,00"), follow_redirects=False)
    assert r.status_code == 303
    sessao = sessao_db.exec(select(Sessao)).one()
    assert sessao.valor_centavos == 15000 and sessao.pagamento == StatusPagamento.PENDENTE


def test_registrar_sessao_ja_paga(cliente, sessao_db):
    p = _paciente(sessao_db)
    cliente.post("/sessoes", data=_form_sessao(p, valor="100", pagamento="pago"))
    sessao = sessao_db.exec(select(Sessao)).one()
    assert sessao.pagamento == StatusPagamento.PAGO and sessao.pago_em is not None


def test_registrar_sem_valor_continua_permitido(cliente, sessao_db):
    """Fichas antigas do papel podem não ter valor."""
    p = _paciente(sessao_db)
    assert cliente.post("/sessoes", data=_form_sessao(p), follow_redirects=False).status_code == 303
    assert sessao_db.exec(select(Sessao)).one().valor_centavos is None


def test_valor_invalido_volta_com_erro_e_mantem_o_texto(cliente, sessao_db):
    p = _paciente(sessao_db)
    r = cliente.post("/sessoes", data=_form_sessao(p, valor="cem reais", observacao="Texto que não pode sumir."))
    assert r.status_code == 422
    assert "Valor inválido" in r.text and "Texto que não pode sumir." in r.text
    assert sessao_db.exec(select(Sessao)).first() is None


def test_pago_sem_valor_nao_e_aceito(cliente, sessao_db):
    p = _paciente(sessao_db)
    r = cliente.post("/sessoes", data=_form_sessao(p, pagamento="pago"))
    assert r.status_code == 422 and "informe o valor" in r.text


def test_nova_sessao_sugere_o_ultimo_valor_do_paciente(cliente, sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p, dia=MES_PASSADO, valor=12000)
    _sessao(sessao_db, p, valor=13500)
    html = cliente.get(f"/sessoes/nova?paciente_id={p.id}").text
    assert 'value="135,00"' in html


def test_marcar_pago_pela_ficha(cliente, sessao_db):
    p = _paciente(sessao_db)
    sessao = _sessao(sessao_db, p, valor=10000)
    assert "Marcar como pago" in cliente.get(f"/pacientes/{p.id}").text
    r = cliente.post(f"/sessoes/{sessao.id}/pagamento", data={"acao": "pagar", "voltar": f"/pacientes/{p.id}"},
                     follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/pacientes/{p.id}"
    sessao_db.refresh(sessao)
    assert sessao.pagamento == StatusPagamento.PAGO
    assert "Pago em" in cliente.get(f"/pacientes/{p.id}").text


def test_desfazer_pagamento(cliente, sessao_db):
    sessao = _sessao(sessao_db, _paciente(sessao_db), pago=True)
    cliente.post(f"/sessoes/{sessao.id}/pagamento", data={"acao": "desfazer"})
    sessao_db.refresh(sessao)
    assert sessao.pagamento == StatusPagamento.PENDENTE


def test_sessao_sem_valor_nao_pode_ser_paga(cliente, sessao_db):
    sessao = _sessao(sessao_db, _paciente(sessao_db), valor=None)
    r = cliente.post(f"/sessoes/{sessao.id}/pagamento", data={"acao": "pagar"})
    assert r.status_code == 422


def test_informar_valor_depois(cliente, sessao_db):
    sessao = _sessao(sessao_db, _paciente(sessao_db), valor=None)
    cliente.post(f"/sessoes/{sessao.id}/valor", data={"valor": "90"})
    sessao_db.refresh(sessao)
    assert sessao.valor_centavos == 9000


def test_valor_de_sessao_paga_nao_muda(cliente, sessao_db):
    sessao = _sessao(sessao_db, _paciente(sessao_db), valor=10000, pago=True)
    assert cliente.post(f"/sessoes/{sessao.id}/valor", data={"valor": "1"}).status_code == 422
    sessao_db.refresh(sessao)
    assert sessao.valor_centavos == 10000


@pytest.mark.parametrize("voltar", ["https://outro-site.com", "//outro-site.com", "/\\outro-site.com", ""])
def test_voltar_nunca_leva_para_fora_do_sistema(cliente, sessao_db, voltar):
    p = _paciente(sessao_db)
    sessao = _sessao(sessao_db, p)
    r = cliente.post(f"/sessoes/{sessao.id}/pagamento", data={"acao": "pagar", "voltar": voltar},
                     follow_redirects=False)
    assert r.headers["location"] == f"/pacientes/{p.id}"


def test_painel_mostra_ganhos_do_mes(cliente, sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p, valor=10000, pago=True)
    _sessao(sessao_db, p, valor=5000)
    html = cliente.get("/").text
    assert "Ganhos em" in html and "R$ 100,00" in html and "R$ 50,00 a receber" in html
    assert "Sessões em" not in html


def test_tela_do_relatorio(cliente, sessao_db):
    p = _paciente(sessao_db, "Carla Fictícia")
    _sessao(sessao_db, p, valor=10000, pago=True)
    _sessao(sessao_db, p, valor=10000, pago=True)
    html = cliente.get("/relatorios/mensal").text
    assert "Carla Fictícia" in html and "2 sessões" in html and "R$ 200,00" in html
    assert MESES_ATUAL in html


def test_relatorio_de_outro_mes_e_mes_invalido(cliente, sessao_db):
    p = _paciente(sessao_db, "Dora Fictícia")
    _sessao(sessao_db, p, dia=MES_PASSADO, valor=7000, pago=True)
    assert "Dora Fictícia" in cliente.get(f"/relatorios/mensal?mes={MES_PASSADO:%Y-%m}").text
    assert "Dora Fictícia" not in cliente.get("/relatorios/mensal?mes=bobagem").text  # cai no mês atual


MESES_ATUAL = f"{servicos.MESES[HOJE.month - 1]} de {HOJE.year}"
