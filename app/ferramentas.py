"""Ferramentas de manutenção num só programa (ADR 0015), com menu se aberto sem argumentos.

    Ferramentas.exe criar-atalho
    Ferramentas.exe verificar-backup backups\\<arquivo>.db
    .venv\\Scripts\\python -m app.ferramentas criar-atalho   # o mesmo, no desenvolvimento
"""

import subprocess
import sys
from pathlib import Path

from app import config

NOME_ATALHO = "Consultório Digital"


def _aspas(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def alvo_do_atalho(pasta: Path | None = None) -> tuple[Path, str, Path]:
    """(programa, argumentos, ícone) que o atalho abre. Com pasta: o Consultorio.exe instalado nela."""
    if pasta is not None or getattr(sys, "frozen", False):
        exe = (pasta or config.RAIZ) / "Consultorio.exe"
        return exe, "", exe
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return pythonw, "-m app.abrir", config.RAIZ / "empacotamento" / "icone.ico"


def comando_atalho(programa: Path, argumentos: str, icone: Path, pasta: Path) -> str:
    """PowerShell que cria o atalho na área de trabalho (também quando ela está no OneDrive)."""
    return "; ".join([
        "$destino = Join-Path ([Environment]::GetFolderPath('Desktop')) "
        f"{_aspas(NOME_ATALHO + '.lnk')}",
        "$atalho = (New-Object -ComObject WScript.Shell).CreateShortcut($destino)",
        f"$atalho.TargetPath = {_aspas(str(programa))}",
        f"$atalho.Arguments = {_aspas(argumentos)}",
        f"$atalho.WorkingDirectory = {_aspas(str(pasta))}",
        f"$atalho.IconLocation = {_aspas(str(icone) + ',0')}",
        "$atalho.Description = 'Abre o Consultório Digital no navegador'",
        "$atalho.Save()",
    ])


def criar_atalho(pasta: Path | None = None) -> int:
    resultado = subprocess.run(
        ["powershell", "-NoProfile", "-Command", comando_atalho(*alvo_do_atalho(pasta), pasta or config.RAIZ)],
        capture_output=True, text=True)
    if resultado.returncode != 0:
        print("Não consegui criar o atalho:", resultado.stderr.strip())
        return 1
    print(f"Atalho \"{NOME_ATALHO}\" criado na área de trabalho.")
    return 0


def _redefinir_senha(_: list[str]) -> int:
    from scripts import redefinir_senha

    return redefinir_senha.main()


def _fazer_backup(_: list[str]) -> int:
    from scripts import backup

    return backup.main()


def _verificar_backup(argv: list[str]) -> int:
    from scripts import verificar_backup

    return verificar_backup.main(argv)


def _agendar_backup(argv: list[str]) -> int:
    from scripts import agendar_backup

    return agendar_backup.main(argv)


def _baixar_modelo(_: list[str]) -> int:
    from scripts import baixar_modelo_ditado

    return baixar_modelo_ditado.main()


COMANDOS = {
    "criar-atalho": ("Criar o atalho na área de trabalho", lambda _: criar_atalho()),
    "fazer-backup": ("Fazer um backup agora", _fazer_backup),
    "agendar-backup": ("Agendar o backup diário (12:30)", _agendar_backup),
    "verificar-backup": ("Conferir uma cópia de backup", _verificar_backup),
    "redefinir-senha": ("Redefinir a senha (pede a chave do banco)", _redefinir_senha),
    "baixar-modelo": ("Baixar o modelo do ditado (~480 MB)", _baixar_modelo),
}


def _menu(entrada=input) -> int:
    nomes = list(COMANDOS)
    print("Consultório Digital — ferramentas\n")
    for numero, nome in enumerate(nomes, 1):
        print(f"  {numero}. {COMANDOS[nome][0]}")
    escolha = entrada("\nNúmero da opção (Enter para sair): ").strip()
    if not escolha.isdigit() or not 1 <= int(escolha) <= len(nomes):
        return 0
    nome = nomes[int(escolha) - 1]
    argv = [entrada("Caminho do arquivo .db: ").strip().strip('"')] if nome == "verificar-backup" else []
    codigo = COMANDOS[nome][1](argv)
    entrada("\nPressione Enter para fechar.")
    return codigo


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return _menu()
    if argv[0] == "instalar":  # fica fora do menu: só faz sentido a partir do pendrive (ADR 0016)
        from app import instalador

        return instalador.main(argv[1:])
    if argv[0] not in COMANDOS:
        print(f"Comando desconhecido: {argv[0]}. Opções: {', '.join(COMANDOS)}")
        return 2
    return COMANDOS[argv[0]][1](argv[1:])


if __name__ == "__main__":
    sys.exit(main())
