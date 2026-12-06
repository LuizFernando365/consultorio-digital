"""Conexão com o banco SQLite criptografado (SQLCipher)."""

from pathlib import Path

from sqlalchemy import URL, Engine, event
from sqlmodel import Session, create_engine

from app import config


def criar_engine(caminho: Path | None = None, chave: str | None = None) -> Engine:
    caminho = caminho or config.caminho_db()
    chave = chave or config.chave_db()
    caminho.parent.mkdir(parents=True, exist_ok=True)

    # "sqlite+pysqlcipher" = SQLite com criptografia; a senha vira o PRAGMA key.
    url = URL.create("sqlite+pysqlcipher", password=chave, database=str(caminho))
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def _ativar_chaves_estrangeiras(conexao, _registro):
        cursor = conexao.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    return engine


def abrir_sessao(engine: Engine) -> Session:
    return Session(engine)
