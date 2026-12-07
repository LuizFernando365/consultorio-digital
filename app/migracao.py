"""Atualiza o banco ao abrir o sistema (Alembic), com cópia de segurança antes de mudar algo (ADR 0009).

- Banco novo (primeira vez): cria todas as tabelas.
- Banco já na versão mais nova: não faz nada (é o caso de quase toda abertura).
- Banco antigo com dados (o sistema foi atualizado): copia para backups/ e depois atualiza.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from app import backup, config
from app.models import agora


def _config_alembic() -> Config:
    return Config(str(config.RECURSOS / "alembic.ini"))


def versao_do_banco(engine: Engine) -> str | None:
    """Versão em que o banco está (None = banco novo, sem tabelas)."""
    with engine.connect() as conexao:
        return MigrationContext.configure(conexao).get_current_revision()


def versao_mais_nova() -> str:
    return ScriptDirectory.from_config(_config_alembic()).get_current_head()


def atualizar_banco(engine: Engine, pasta_copias: Path | None) -> Path | None:
    """Aplica as migrações que faltam. Devolve a cópia de segurança feita antes, se houve."""
    atual = versao_do_banco(engine)
    if atual == versao_mais_nova():
        return None

    copia = None
    if atual is not None and pasta_copias is not None:
        # Já existem dados: guarda uma cópia antes de mexer na estrutura.
        copia = backup.fazer_copia(Path(engine.url.database), engine.url.password, pasta_copias, agora())

    cfg = _config_alembic()
    with engine.begin() as conexao:
        cfg.attributes["connection"] = conexao  # usa o mesmo banco (e a mesma chave) do sistema
        command.upgrade(cfg, "head")
    return copia
