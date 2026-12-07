"""Conexão com o banco SQLite criptografado (SQLCipher)."""

from collections.abc import Iterator
from functools import lru_cache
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
    def _configurar_conexao(conexao, _registro):
        cursor = conexao.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        # O que é apagado (ex.: anexo removido) é sobrescrito com zeros, e não só marcado como livre.
        cursor.execute("PRAGMA secure_delete = ON")
        cursor.close()

    return engine


def abrir_sessao(engine: Engine) -> Session:
    return Session(engine)


@lru_cache
def engine_padrao() -> Engine:
    """Engine do banco real, criado uma única vez."""
    return criar_engine()


def obter_sessao() -> Iterator[Session]:
    """Dependência do FastAPI: uma sessão de banco por requisição (os testes substituem)."""
    with Session(engine_padrao()) as sessao:
        yield sessao
