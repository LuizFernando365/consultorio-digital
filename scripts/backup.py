"""Faz o backup agora: cópia criptografada → rclone crypt → Google Drive (ADR 0008).

    .venv\\Scripts\\python -m scripts.backup

A tarefa agendada do Windows (scripts/agendar_backup.py) roda este mesmo comando todo dia.
O resultado fica registrado no banco; a tela avisa se o último backup tiver mais de 2 dias.
"""

import sys

from sqlmodel import Session

from app import backup, config
from app.db import criar_engine


def main() -> int:
    with Session(criar_engine()) as s:
        registro = backup.executar(
            s,
            origem=config.caminho_db(),
            chave=config.chave_db(),
            pasta=config.pasta_backups(),
            remoto=config.remoto_backup(),
            rclone=config.programa_rclone(),
        )
    if registro.ok:
        print(f"Backup feito: {registro.arquivo}" + (f" ({registro.detalhe})" if registro.detalhe else ""))
        return 0
    print(f"Backup FALHOU: {registro.detalhe}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
