"""Confere se uma cópia de backup abre e mostra quantos registros ela tem.

    .venv\\Scripts\\python -m scripts.verificar_backup backups\\consultorio-2026-12-07_123000.db

Use depois de baixar uma cópia do Google Drive (veja docs/backup.md), antes de restaurar.
Precisa da mesma chave do banco (CONSULTORIO_CHAVE_DB no .env).
"""

import sys
from pathlib import Path

from app import backup, config


def resumo(caminho: Path, chave: str) -> dict[str, int]:
    backup.conferir_copia(caminho, chave)
    conexao = backup._abrir(caminho, chave)
    try:
        return {tabela: conexao.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]
                for tabela in ("paciente", "sessao", "anexo")}
    finally:
        conexao.close()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    caminho = Path(argv[0])
    if not caminho.exists():
        print(f"Arquivo não encontrado: {caminho}")
        return 1
    try:
        contagem = resumo(caminho, config.chave_db())
    except backup.FalhaBackup as erro:
        print(f"Cópia com problema: {erro}")
        return 1
    print(f"Cópia OK: {contagem['paciente']} pacientes, {contagem['sessao']} sessões, {contagem['anexo']} anexos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
