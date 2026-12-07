"""Abre o sistema com um clique (ADR 0015): liga o servidor, se preciso, e abre o navegador.

    .venv\\Scripts\\python -m app.abrir   # o mesmo que o Consultorio.exe faz
"""

import json
import logging
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from app import config

TITULO = "Consultório Digital"
TAMANHO_MAXIMO_LOG = 1_000_000


def endereco(porta: int) -> str:
    return f"http://127.0.0.1:{porta}"


def esta_no_ar(url: str, espera: float = 1.0) -> bool:
    """O Consultório Digital já responde nesse endereço?"""
    try:
        with urllib.request.urlopen(f"{url}/saude", timeout=espera) as resposta:
            return json.load(resposta).get("status") == "ok"
    except (OSError, ValueError):
        return False


def porta_ocupada(porta: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", porta)) == 0


def aviso(texto: str) -> None:
    """Caixa de mensagem do Windows: o executável não tem janela de texto para mostrar erros."""
    logging.error(texto)
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x10)
    except (AttributeError, OSError):
        print(texto, file=sys.stderr)


def _abrir_quando_pronto(url: str, prazo: float, abrir=webbrowser.open) -> bool:
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if esta_no_ar(url):
            abrir(url + "/")
            return True
        time.sleep(0.3)
    return False


def _log_em_arquivo(pasta: Path) -> None:
    """Sem janela, os avisos do servidor iriam para lugar nenhum: vão para logs/sistema.log."""
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "sistema.log"
    modo = "w" if arquivo.exists() and arquivo.stat().st_size > TAMANHO_MAXIMO_LOG else "a"
    saida = open(arquivo, modo, encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = saida


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if sys.stderr is None:
        _log_em_arquivo(config.RAIZ / "logs")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)

    if "--backup" in argv:  # a tarefa agendada chama o executável assim (ADR 0008)
        from scripts import backup

        return backup.main()

    porta = config.porta()
    url = endereco(porta)
    if esta_no_ar(url):
        webbrowser.open(url + "/")
        return 0
    if porta_ocupada(porta):
        aviso(f"Outro programa está usando a porta {porta}. Feche-o e tente de novo.")
        return 1

    import uvicorn

    from app.main import app

    # access_log desligado: uma busca põe o nome do paciente no endereço, e ele iria para o log.
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_config=None, access_log=False))
    app.state.encerrar = lambda: setattr(servidor, "should_exit", True)  # botão "Fechar o sistema"
    threading.Thread(target=_abrir_quando_pronto, args=(url, 120), daemon=True).start()
    try:
        servidor.run()
    except SystemExit:  # o uvicorn sai assim quando não consegue usar a porta
        pass
    if not servidor.started:
        aviso(f"O sistema não conseguiu abrir. Detalhes em {config.RAIZ / 'logs' / 'sistema.log'}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
