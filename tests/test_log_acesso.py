"""Log de acesso (requisito 8, ADR 0005): cada evento de login vira um registro."""

from datetime import timedelta

from sqlmodel import select

from app import acesso
from app.main import app
from app.models import EventoAcesso, RegistroAcesso, Usuaria, agora
from tests.conftest import SENHA_TESTE
from tests.test_login import RelogioFalso, _criar_usuaria


def _eventos(sessao_db):
    sessao_db.expire_all()  # lê de novo do banco o que as telas gravaram
    return [r.evento for r in sessao_db.exec(select(RegistroAcesso).order_by(RegistroAcesso.id))]


def test_primeiro_acesso_fica_no_log(cliente_anonimo, sessao_db):
    cliente_anonimo.post("/primeiro-acesso", data={"nome": "Ana", "senha": "frase secreta", "confirmacao": "frase secreta"})
    assert _eventos(sessao_db) == [EventoAcesso.PRIMEIRO_ACESSO]


def test_entrada_senha_errada_e_saida_ficam_no_log(cliente_anonimo, sessao_db):
    _criar_usuaria(sessao_db)
    cliente_anonimo.post("/entrar", data={"senha": "errada-123"})
    cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE})
    cliente_anonimo.post("/sair")
    assert _eventos(sessao_db) == [EventoAcesso.SENHA_ERRADA, EventoAcesso.ENTRADA, EventoAcesso.SAIDA]


def test_log_nunca_guarda_a_senha(cliente_anonimo, sessao_db):
    _criar_usuaria(sessao_db)
    cliente_anonimo.post("/entrar", data={"senha": "tentativa-secreta"})
    for r in sessao_db.exec(select(RegistroAcesso)):
        assert "tentativa-secreta" not in (r.detalhe or "")


def test_bloqueio_por_inatividade_fica_no_log_uma_vez_so(cliente_anonimo, sessao_db):
    relogio = RelogioFalso()
    app.state.sessoes = acesso.Sessoes(15, relogio=relogio)
    _criar_usuaria(sessao_db)
    cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE})
    relogio.avancar(16)
    cliente_anonimo.get("/")  # o porteiro manda para /entrar?motivo=expirou
    cliente_anonimo.get("/entrar?motivo=expirou")  # recarregar a página não duplica
    assert _eventos(sessao_db) == [EventoAcesso.ENTRADA, EventoAcesso.BLOQUEIO]


def test_bloqueio_pela_pagina_tambem_fica_no_log(cliente, sessao_db):
    """O relógio da página manda para /entrar?motivo=expirou antes de o servidor vencer o código."""
    cliente.get("/entrar?motivo=expirou")
    assert _eventos(sessao_db)[-1] == EventoAcesso.BLOQUEIO
    assert cliente.get("/", follow_redirects=False).status_code == 303


def test_codigo_inventado_nao_gera_bloqueio(cliente_anonimo, sessao_db):
    _criar_usuaria(sessao_db)
    cliente_anonimo.cookies.set(acesso.COOKIE, "codigo-inventado")
    cliente_anonimo.get("/entrar?motivo=expirou")
    cliente_anonimo.post("/sair")
    assert _eventos(sessao_db) == []


def test_tela_do_log_mostra_eventos_e_acesso_anterior(cliente, sessao_db):
    ontem = agora() - timedelta(days=1)
    sessao_db.add(RegistroAcesso(evento=EventoAcesso.ENTRADA, quando=ontem))
    sessao_db.add(RegistroAcesso(evento=EventoAcesso.SENHA_ERRADA, quando=ontem))
    sessao_db.commit()

    html = cliente.get("/acessos").text
    assert "Senha errada" in html and "Entrada" in html
    assert ontem.astimezone().strftime("%d/%m/%Y às %H:%M") in html  # acesso anterior = ontem

    resumo = acesso.resumo_acessos(sessao_db)
    assert resumo.contagem[EventoAcesso.ENTRADA] == 2  # ontem + o login do teste
    assert resumo.contagem[EventoAcesso.SENHA_ERRADA] == 1
    assert abs(resumo.acesso_anterior - ontem) < timedelta(seconds=1)


def test_registro_antigo_fica_fora_da_contagem_de_30_dias(sessao_db):
    sessao_db.add(RegistroAcesso(evento=EventoAcesso.SENHA_ERRADA, quando=agora() - timedelta(days=45)))
    sessao_db.commit()
    assert acesso.resumo_acessos(sessao_db).contagem[EventoAcesso.SENHA_ERRADA] == 0
    assert len(acesso.ultimos_registros(sessao_db)) == 1  # mas continua no log


def test_tela_do_log_exige_login(cliente_anonimo):
    assert cliente_anonimo.get("/acessos", follow_redirects=False).status_code == 303
