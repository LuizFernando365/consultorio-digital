"""Configurações do sistema, lidas de variáveis de ambiente ou do arquivo .env."""

import os
import sys
from pathlib import Path


def _pastas() -> tuple[Path, Path]:
    """(dados, arquivos do programa). No executável (ADR 0015), os dados ficam ao lado do .exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent, Path(sys._MEIPASS)
    raiz = Path(__file__).resolve().parent.parent
    return raiz, raiz


RAIZ, RECURSOS = _pastas()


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


def porta() -> int:
    """Porta do servidor no próprio computador (http://127.0.0.1:porta)."""
    try:
        return int(os.environ.get("CONSULTORIO_PORTA", "8000"))
    except ValueError:
        return 8000


def ambiente() -> str:
    return os.environ.get("CONSULTORIO_AMBIENTE", "producao")


def nome_usuaria() -> str:
    """Nome da saudação quando não há usuária cadastrada. Vazio mostra só "Olá!"."""
    return os.environ.get("CONSULTORIO_NOME_USUARIA", "").strip()


def caminho_modelo_ditado() -> Path:
    """Pasta do modelo Whisper "small" (baixado por scripts/baixar_modelo_ditado.py)."""
    return Path(os.environ.get("CONSULTORIO_MODELO_DITADO", RAIZ / "modelos" / "whisper-small"))


def pasta_backups() -> Path:
    """Cópias locais (fora do git). As últimas ficam aqui mesmo se a internet falhar."""
    return Path(os.environ.get("CONSULTORIO_PASTA_BACKUPS", RAIZ / "backups"))


def remoto_backup() -> str:
    """Destino do rclone (camada crypt sobre o Google Drive). Vazio = só cópia local."""
    return os.environ.get("CONSULTORIO_BACKUP_REMOTO", "consultorio-crypt:").strip()


def programa_rclone() -> str:
    """Caminho do rclone: variável, PATH ou o atalho que o winget cria."""
    if os.environ.get("CONSULTORIO_RCLONE"):
        return os.environ["CONSULTORIO_RCLONE"]
    import shutil

    no_path = shutil.which("rclone")
    if no_path:
        return no_path
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    candidatos = [winget / "Links" / "rclone.exe", *sorted((winget / "Packages").glob("Rclone.Rclone_*/*/rclone.exe"))]
    existentes = [c for c in candidatos if c.exists()]
    return str(existentes[-1]) if existentes else "rclone"  # o último é a versão mais nova


def minutos_inatividade() -> int:
    """Depois de quantos minutos sem uso o sistema pede a senha de novo."""
    try:
        return max(1, int(os.environ.get("CONSULTORIO_MINUTOS_INATIVIDADE", "15")))
    except ValueError:
        return 15


def endereco_ollama() -> str:
    """Onde o Ollama (IA local da preparação de sessão, ADR 0011) atende. Só no próprio computador."""
    return os.environ.get("CONSULTORIO_OLLAMA", "http://127.0.0.1:11434").rstrip("/")


def modelo_preparo() -> str:
    """Modelo do Ollama usado para resumir as sessões e sugerir o foco da próxima."""
    return os.environ.get("CONSULTORIO_MODELO_PREPARO", "gemma3:4b").strip()
