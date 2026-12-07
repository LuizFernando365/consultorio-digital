"""Configurações do sistema, lidas de variáveis de ambiente ou do arquivo .env."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _carregar_env() -> None:
    """Lê o .env (formato CHAVE=valor) sem sobrescrever variáveis já definidas."""
    arquivo = RAIZ / ".env"
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip())


_carregar_env()


def caminho_db() -> Path:
    return Path(os.environ.get("CONSULTORIO_DB", RAIZ / "dados" / "consultorio.db"))


def chave_db() -> str:
    chave = os.environ.get("CONSULTORIO_CHAVE_DB")
    if not chave:
        raise RuntimeError(
            "CONSULTORIO_CHAVE_DB não definida. Copie .env.exemplo para .env e defina a chave."
        )
    return chave


def ambiente() -> str:
    return os.environ.get("CONSULTORIO_AMBIENTE", "producao")


def nome_usuaria() -> str:
    """Nome exibido na saudação ("Olá, Fulana!"). Vazio mostra só "Olá!"."""
    return os.environ.get("CONSULTORIO_NOME_USUARIA", "").strip()
