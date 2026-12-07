"""Correção de sessão: nova entrada com data, sem mexer no texto original (ADR 0012)."""

from datetime import date

from sqlmodel import select

from app import financeiro, preparo, servicos
from app.models import Paciente, Sessao

DIA = date(2026, 11, 10)
ORIGINAL = "Disse que faltou à escola na segunda."


def _paciente_com_sessao(s, valor=15000):
    p = Paciente(nome="Paciente Fictício", nascimento=date(2015, 1, 1), contato="(11) 90000-0000",
                 data_inicio=date(2025, 1, 1))
    s.add(p)
    s.commit()
    sessao = Sessao(paciente_id=p.id, data_sessao=DIA, observacao=ORIGINAL, valor_centavos=valor)
    s.add(sessao)
    s.commit()
    return p, sessao


def _corrigir(cliente, sessao_id, texto="Na verdade quem faltou foi o irmão."):
    return cliente.post(f"/sessoes/{sessao_id}/corrigir", data={"observacao": texto}, follow_redirects=False)


def test_correcao_vira_nova_entrada_e_nao_muda_o_original(cliente, sessao_db):
    p, sessao = _paciente_com_sessao(sessao_db)
    resposta = _corrigir(cliente, sessao.id)
    assert resposta.status_code == 303
    assert resposta.headers["location"] == f"/pacientes/{p.id}?aviso=correcao#sessao-{sessao.id}"

    sessao_db.expire_all()
    todas = sessao_db.exec(select(Sessao).order_by(Sessao.id)).all()
    assert len(todas) == 2
    original, correcao = todas
    assert original.observacao == ORIGINAL  # o texto original não muda
    assert original.corrige_sessao_id is None
    assert correcao.corrige_sessao_id == original.id
    assert correcao.observacao == "Na verdade quem faltou foi o irmão."
    assert correcao.data_sessao == DIA  # é sobre a mesma sessão…
    assert correcao.data_registro.date() == date.today()  # …mas registrada hoje
    assert correcao.valor_centavos is None  # sem dinheiro: não conta em dobro


def test_correcao_nao_conta_como_sessao_nem_soma_dinheiro(cliente, sessao_db):
    p, sessao = _paciente_com_sessao(sessao_db)
    financeiro.marcar_pago(sessao_db, sessao)
    _corrigir(cliente, sessao.id)
    sessao_db.expire_all()

    assert [x.id for x in servicos.sessoes_do_paciente(sessao_db, p.id)] == [sessao.id]
    assert servicos.correcoes_por_sessao(sessao_db, p.id)[sessao.id][0].observacao.startswith("Na verdade")
    assert servicos.listar_pacientes(sessao_db)[0].total_sessoes == 1
    assert [s.id for s, _ in servicos.sessoes_do_dia(sessao_db, DIA)] == [sessao.id]
    relatorio = financeiro.relatorio_mensal(sessao_db, DIA)
    assert relatorio.total_sessoes == 1
    assert financeiro.ganhos_do_mes(sessao_db, DIA).recebido == 15000


def test_correcao_vazia_nao_salva(cliente, sessao_db):
    _, sessao = _paciente_com_sessao(sessao_db)
    resposta = _corrigir(cliente, sessao.id, "   ")
    assert resposta.status_code == 422
    assert "Escreva a correção." in resposta.text
    assert len(sessao_db.exec(select(Sessao)).all()) == 1


def test_corrigir_uma_correcao_leva_para_a_original(cliente, sessao_db):
    _, sessao = _paciente_com_sessao(sessao_db)
    _corrigir(cliente, sessao.id)
    correcao = sessao_db.exec(select(Sessao).where(Sessao.corrige_sessao_id == sessao.id)).one()
    for resposta in (cliente.get(f"/sessoes/{correcao.id}/corrigir", follow_redirects=False),
                     _corrigir(cliente, correcao.id, "outra")):
        assert resposta.status_code == 303
        assert resposta.headers["location"] == f"/sessoes/{sessao.id}/corrigir"
    assert len(sessao_db.exec(select(Sessao)).all()) == 2


def test_sessao_que_nao_existe(cliente):
    assert cliente.get("/sessoes/999/corrigir").status_code == 404
    assert _corrigir(cliente, 999).status_code == 404


def test_telas_mostram_original_e_correcao(cliente, sessao_db):
    p, sessao = _paciente_com_sessao(sessao_db)
    tela = cliente.get(f"/sessoes/{sessao.id}/corrigir")
    assert tela.status_code == 200
    assert ORIGINAL in tela.text

    _corrigir(cliente, sessao.id)
    ficha = cliente.get(f"/pacientes/{p.id}?aviso=correcao").text
    assert "Correção salva" in ficha
    assert ORIGINAL in ficha and "Na verdade quem faltou foi o irmão." in ficha
    assert f'href="/sessoes/{sessao.id}/corrigir"' in ficha


def test_preparo_avisa_a_ia_que_e_uma_correcao(sessao_db):
    p, sessao = _paciente_com_sessao(sessao_db)
    correcao = Sessao(paciente_id=p.id, data_sessao=DIA, observacao="Era o irmão.", corrige_sessao_id=sessao.id)
    sessao_db.add(correcao)
    sessao_db.commit()
    texto = preparo.montar_mensagens(p, [sessao, correcao], None, date(2026, 12, 7))[1]["content"]
    assert "[Sessão de 10/11/2026]" in texto
    assert f"[Correção feita em {correcao.data_registro:%d/%m/%Y} à sessão de 10/11/2026]" in texto
