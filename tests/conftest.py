"""Preparação compartilhada dos testes: um banco temporário e criptografado."""

import pytest
from alembic import command
from alembic.config import Config
from sqlmodel import Session

from app import config
from app.db import criar_engine

CHAVE_TESTE = "chave-so-para-teste"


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
