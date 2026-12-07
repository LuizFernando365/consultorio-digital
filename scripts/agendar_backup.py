"""Cria (ou atualiza) a tarefa agendada do Windows que faz o backup todo dia.

    .venv\\Scripts\\python -m scripts.agendar_backup            # cria a tarefa
    .venv\\Scripts\\python -m scripts.agendar_backup --mostrar  # só mostra o comando

- Roda todo dia no horário escolhido (padrão 12:30, quando o notebook costuma estar ligado).
- Se o computador estiver desligado nesse horário, roda assim que ligar (StartWhenAvailable).
- Usa o Consultorio.exe --backup (no desenvolvimento, o pythonw.exe): não abre janela preta.
- Roda com o usuário do Windows, sem precisar de administrador.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from app import config

NOME_TAREFA = "Consultorio Digital - Backup"


def _aspas(texto: str) -> str:
    """Texto entre aspas simples para o PowerShell."""
    return "'" + texto.replace("'", "''") + "'"


def python_sem_janela(python: Path) -> Path:
    candidato = python.with_name("pythonw.exe")
    return candidato if candidato.exists() else python


def programa_da_tarefa() -> tuple[Path, str]:
    """O que a tarefa executa: o Consultorio.exe (ADR 0015) ou, no desenvolvimento, o pythonw."""
    if getattr(sys, "frozen", False):
        return config.RAIZ / "Consultorio.exe", "--backup"
    return python_sem_janela(Path(sys.executable)), "-m scripts.backup"


def comando_powershell(programa: Path, argumento: str, pasta: Path, hora: str = "12:30") -> str:
    return "; ".join([
        f"$acao = New-ScheduledTaskAction -Execute {_aspas(str(programa))} "
        f"-Argument {_aspas(argumento)} -WorkingDirectory {_aspas(str(pasta))}",
        f"$gatilho = New-ScheduledTaskTrigger -Daily -At {_aspas(hora)}",
        "$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries "
        "-DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)",
        f"Register-ScheduledTask -TaskName {_aspas(NOME_TAREFA)} -Action $acao -Trigger $gatilho "
        "-Settings $ajustes -Description 'Backup criptografado do Consultório Digital (ADR 0008)' -Force",
    ])


def main(argv: list[str] | None = None) -> int:
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--hora", default="12:30", help="horário diário, ex.: 12:30")
    argumentos.add_argument("--mostrar", action="store_true", help="só mostra o comando, sem criar a tarefa")
    opcoes = argumentos.parse_args(argv)

    comando = comando_powershell(*programa_da_tarefa(), config.RAIZ, opcoes.hora)
    if opcoes.mostrar:
        print(comando)
        return 0
    resultado = subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True)
    if resultado.returncode != 0:
        print("Não consegui criar a tarefa:", resultado.stderr.strip())
        return 1
    print(f"Tarefa '{NOME_TAREFA}' criada: backup todo dia às {opcoes.hora}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
