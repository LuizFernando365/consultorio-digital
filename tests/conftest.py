"""Preparação compartilhada dos testes: um banco temporário e criptografado."""

import pytest
from alembic import command
from alembic.config import Config
from sqlmodel import Session

from app import acesso, config
from app.db import criar_engine
from app.models import Usuaria

CHAVE_TESTE = "chave-so-para-teste"
SENHA_TESTE = "senha-so-para-teste"


@pytest.fixture
def caminho_db(tmp_path):
    return tmp_path / "teste.db"


@pytest.fixture
def engine(caminho_db):
    """Cria um banco novo em pasta temporária e aplica as migrações do Alembic."""
    eng = criar_engine(caminho_db, CHAVE_TESTE)
    cfg = Config(str(config.RAIZ / "alembic.ini"))
    with eng.begin() as conexao:
        cfg.attributes["connection"] = conexao
        command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def sessao_db(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture
def cliente_anonimo(engine):
    """Navegador de teste sem login. As telas usam o banco temporário, nunca o banco real."""
    from fastapi.testclient import TestClient

    from app.db import obter_sessao
    from app.main import app

    def sessao_de_teste():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[obter_sessao] = sessao_de_teste
    app.state.sessoes = acesso.Sessoes(15)  # cada teste começa sem ninguém logado
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def cliente(cliente_anonimo, sessao_db):
    """Navegador de teste já logado (usuária fictícia "Ana Teste")."""
    sessao_db.add(Usuaria(nome="Ana Teste", senha_hash=acesso.gerar_hash(SENHA_TESTE)))
    sessao_db.commit()
    resposta = cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE}, follow_redirects=False)
    assert resposta.status_code == 303
    return cliente_anonimo
