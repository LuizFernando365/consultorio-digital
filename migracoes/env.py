"""Configuração do Alembic: usa o mesmo banco criptografado do sistema."""

from alembic import context
from sqlmodel import SQLModel

from app import models  # noqa: F401  (registra as tabelas no metadata)
from app.db import criar_engine

target_metadata = SQLModel.metadata


def rodar_migracoes() -> None:
    # Permite que testes passem uma conexão pronta (banco temporário).
    conexao_externa = context.config.attributes.get("connection")
    if conexao_externa is not None:
        _migrar(conexao_externa)
        return
    with criar_engine().connect() as conexao:
        _migrar(conexao)


def _migrar(conexao) -> None:
    # render_as_batch: necessário no SQLite para alterar colunas no futuro.
    context.configure(connection=conexao, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


rodar_migracoes()
