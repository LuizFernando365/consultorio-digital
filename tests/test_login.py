"""Login com senha (Argon2), rotas protegidas e bloqueio por inatividade (ADR 0004)."""

from datetime import date

import pytest
from sqlmodel import select

from app import acesso
from app.main import app
from app.models import Paciente, Sessao, Usuaria
from tests.conftest import SENHA_TESTE


class RelogioFalso:
    """Relógio controlado pelo teste, para "passar" minutos sem esperar."""

    def __init__(self):
        self.agora = 0.0

    def __call__(self):
        return self.agora

    def avancar(self, minutos):
        self.agora += minutos * 60


def _criar_usuaria(sessao_db, senha=SENHA_TESTE):
    usuaria = Usuaria(nome="Ana Teste", senha_hash=acesso.gerar_hash(senha))
    sessao_db.add(usuaria)
    sessao_db.commit()
    return usuaria


# ---------- sem login, nada abre ----------

@pytest.mark.parametrize("caminho", ["/", "/pacientes", "/pacientes/novo", "/pacientes/1", "/sessoes/nova",
                                     "/painel/agenda", "/pacientes/semelhantes?nome=a"])
def test_sem_login_toda_tela_manda_para_o_login(cliente_anonimo, caminho):
    resposta = cliente_anonimo.get(caminho, follow_redirects=False)
    assert resposta.status_code == 303
    assert resposta.headers["location"] == "/entrar"


def test_sem_login_nao_grava_nada(cliente_anonimo, sessao_db):
    sessao_db.add(p := Paciente(nome="Fulano Fictício", nascimento=date(1990, 1, 1), contato="x",
                                data_inicio=date(2024, 1, 1)))
    sessao_db.commit()
    cliente_anonimo.post("/sessoes", data={"paciente_id": str(p.id), "data_sessao": "2025-01-10",
                                           "observacao": "não deveria gravar"}, follow_redirects=False)
    cliente_anonimo.post("/pacientes", data={"nome": "Intruso"}, follow_redirects=False)
    assert sessao_db.exec(select(Sessao)).all() == []
    assert len(sessao_db.exec(select(Paciente)).all()) == 1


def test_pedido_do_htmx_sem_login_leva_a_pagina_inteira_para_o_login(cliente_anonimo):
    resposta = cliente_anonimo.get("/painel/agenda", headers={"HX-Request": "true"})
    assert resposta.status_code == 401
    assert resposta.headers["HX-Redirect"] == "/entrar"


def test_rotas_livres_abrem_sem_login(cliente_anonimo):
    assert cliente_anonimo.get("/saude").status_code == 200
    assert cliente_anonimo.get("/static/css/estilo.css").status_code == 200


# ---------- primeiro acesso ----------

def test_primeiro_acesso_cria_senha_com_hash_e_entra(cliente_anonimo, sessao_db):
    assert cliente_anonimo.get("/entrar", follow_redirects=False).headers["location"] == "/primeiro-acesso"
    resposta = cliente_anonimo.post("/primeiro-acesso", data={
        "nome": "  Ana   Teste ", "senha": "uma frase secreta", "confirmacao": "uma frase secreta"})
    assert resposta.status_code == 200
    assert "Olá, Ana!" in resposta.text

    usuaria = sessao_db.exec(select(Usuaria)).one()
    assert usuaria.nome == "Ana Teste"
    assert "uma frase secreta" not in usuaria.senha_hash  # a senha nunca é guardada
    assert usuaria.senha_hash.startswith("$argon2id$")


@pytest.mark.parametrize("senha, confirmacao, campo", [
    ("curta", "curta", "senha"),
    ("senha-longa-1", "senha-longa-2", "confirmacao"),
])
def test_primeiro_acesso_recusa_senha_fraca_ou_diferente(cliente_anonimo, sessao_db, senha, confirmacao, campo):
    resposta = cliente_anonimo.post("/primeiro-acesso", data={"nome": "Ana", "senha": senha,
                                                              "confirmacao": confirmacao})
    assert resposta.status_code == 422
    assert acesso.validar_cadastro("Ana", senha, confirmacao).keys() == {campo}
    assert sessao_db.exec(select(Usuaria)).all() == []


def test_primeiro_acesso_nunca_troca_senha_existente(cliente_anonimo, sessao_db):
    usuaria = _criar_usuaria(sessao_db)
    hash_original = usuaria.senha_hash
    resposta = cliente_anonimo.post("/primeiro-acesso", data={
        "nome": "Invasor", "senha": "outra-senha-123", "confirmacao": "outra-senha-123"}, follow_redirects=False)
    assert resposta.headers["location"] == "/entrar"
    sessao_db.refresh(usuaria)
    assert usuaria.senha_hash == hash_original
    assert len(sessao_db.exec(select(Usuaria)).all()) == 1
    assert cliente_anonimo.get("/", follow_redirects=False).status_code == 303  # e não ficou logado


# ---------- entrar e sair ----------

def test_senha_errada_nao_entra(cliente_anonimo, sessao_db):
    _criar_usuaria(sessao_db)
    resposta = cliente_anonimo.post("/entrar", data={"senha": "senha-errada"})
    assert resposta.status_code == 401
    assert "Senha incorreta" in resposta.text
    assert acesso.COOKIE not in resposta.cookies
    assert cliente_anonimo.get("/", follow_redirects=False).status_code == 303


def test_senha_certa_entra_e_cookie_e_protegido(cliente_anonimo, sessao_db):
    _criar_usuaria(sessao_db)
    resposta = cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE}, follow_redirects=False)
    assert resposta.headers["location"] == "/"
    cookie = resposta.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert cliente_anonimo.get("/").status_code == 200


def test_sair_encerra_a_sessao_de_verdade(cliente):
    codigo = cliente.cookies.get(acesso.COOKIE)
    assert cliente.post("/sair", follow_redirects=False).headers["location"] == "/entrar"
    assert cliente.get("/", follow_redirects=False).status_code == 303
    # Mesmo quem guardou o cookie antigo não entra mais.
    cliente.cookies.set(acesso.COOKIE, codigo)
    assert cliente.get("/", follow_redirects=False).status_code == 303


def test_codigo_inventado_nao_entra(cliente_anonimo, sessao_db):
    _criar_usuaria(sessao_db)
    cliente_anonimo.cookies.set(acesso.COOKIE, "codigo-inventado")
    assert cliente_anonimo.get("/", follow_redirects=False).status_code == 303


# ---------- inatividade ----------

def test_bloqueia_depois_de_15_minutos_sem_uso(cliente_anonimo, sessao_db):
    relogio = RelogioFalso()
    app.state.sessoes = acesso.Sessoes(15, relogio=relogio)
    _criar_usuaria(sessao_db)
    cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE})

    relogio.avancar(14)
    assert cliente_anonimo.get("/", follow_redirects=False).status_code == 200
    relogio.avancar(14)  # 28 min desde o login, mas só 14 desde o último uso
    assert cliente_anonimo.get("/", follow_redirects=False).status_code == 200
    relogio.avancar(16)
    resposta = cliente_anonimo.get("/", follow_redirects=False)
    assert resposta.headers["location"] == "/entrar?motivo=expirou"
    assert "fechou depois de um tempo sem uso" in cliente_anonimo.get(resposta.headers["location"]).text


def test_digitar_mantem_a_sessao_aberta(cliente_anonimo, sessao_db):
    """A página chama /sessao/renovar enquanto a usuária digita uma observação longa."""
    relogio = RelogioFalso()
    app.state.sessoes = acesso.Sessoes(15, relogio=relogio)
    _criar_usuaria(sessao_db)
    cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE})
    for _ in range(4):
        relogio.avancar(10)
        assert cliente_anonimo.post("/sessao/renovar").status_code == 204
    assert cliente_anonimo.get("/", follow_redirects=False).status_code == 200


def test_sessoes_geram_codigos_diferentes_e_ignoram_vazio():
    sessoes = acesso.Sessoes(15)
    assert sessoes.abrir("A") != sessoes.abrir("A")
    assert sessoes.usar(None) is None
    assert sessoes.usar("") is None


def test_hash_confere_so_a_senha_certa():
    h = acesso.gerar_hash("frase secreta")
    assert acesso.senha_confere(h, "frase secreta")
    assert not acesso.senha_confere(h, "Frase secreta")
    assert not acesso.senha_confere("hash-quebrado", "frase secreta")
