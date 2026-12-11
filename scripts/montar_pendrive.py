"""Monta a pasta de instalação no pendrive (ADR 0016).

    .venv\\Scripts\\python -m scripts.montar_pendrive E:\\ --instaladores <pasta> --modelo-ia

Cria E:\\ConsultorioDigital-Instalacao com o executável (dist\\), o modelo do ditado, os .bat,
o LEIA-ME e os guias. Antes, gere o executável (README, seção "Executável").
- --instaladores: pasta com vc_redist.x64.exe e OllamaSetup.exe, copiados para instaladores\\.
- --modelo-ia: copia também o modelo do Ollama deste computador (~3,2 GB).
Só mexe na pasta ConsultorioDigital-Instalacao: o resto do pendrive fica como está.
"""

import argparse
import shutil
import sys
from pathlib import Path

from app import config
from app.instalador import apagar_pasta, copiar_pasta

NOME_PASTA = "ConsultorioDigital-Instalacao"
NUNCA_NO_PENDRIVE = {".env", "dados", "backups", "logs", "anexos"}  # dados de verdade não saem do notebook
GUIAS = ["instalacao.md", "backup.md", "preparo.md"]


def _ignorador(raiz: Path):
    """Pula .env, dados, backups... só ao lado dos .exe. Dentro do programa há uma pasta app/dados
    com a lista de cidades, que precisa ir. Banco (.db) não vai de lugar nenhum."""
    def ignorar(pasta, nomes):
        no_topo = Path(pasta) == raiz
        return [n for n in nomes if (no_topo and n in NUNCA_NO_PENDRIVE) or n.endswith(".db")]
    return ignorar


def montar(raiz_pendrive: Path, projeto: Path = config.RAIZ, instaladores: Path | None = None,
           modelos_ia: Path | None = None, avisar=print) -> Path:
    dist = projeto / "dist" / "ConsultorioDigital"
    modelo_ditado = projeto / "modelos" / "whisper-small"
    for necessario, dica in [(dist, "gere o executável antes (README)"),
                             (modelo_ditado, "baixe o modelo antes (scripts.baixar_modelo_ditado)")]:
        if not necessario.exists():
            raise FileNotFoundError(f"Falta {necessario}: {dica}.")

    destino = raiz_pendrive / NOME_PASTA
    sistema = destino / "ConsultorioDigital"
    if sistema.exists():
        apagar_pasta(sistema)  # versão anterior do pendrive: troca inteira
    avisar("Copiando o sistema...")
    copiar_pasta(dist, sistema, ignore=_ignorador(dist))
    avisar("Copiando o modelo do ditado...")
    copiar_pasta(modelo_ditado, sistema / "modelos" / "whisper-small")

    for arquivo in (projeto / "empacotamento" / "pendrive").iterdir():
        shutil.copy2(arquivo, destino / arquivo.name)
    (destino / "guias").mkdir(exist_ok=True)
    for guia in GUIAS:
        shutil.copy2(projeto / "docs" / guia, destino / "guias" / guia)

    if instaladores is not None:
        (destino / "instaladores").mkdir(exist_ok=True)
        for arquivo in instaladores.glob("*.exe"):
            avisar(f"Copiando {arquivo.name}...")
            shutil.copy2(arquivo, destino / "instaladores" / arquivo.name)
    if modelos_ia is not None:
        avisar("Copiando o modelo da IA (demora)...")
        shutil.copytree(modelos_ia, destino / "ollama-models", dirs_exist_ok=True)
    return destino


def main(argv: list[str] | None = None) -> int:
    argumentos = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argumentos.add_argument("pendrive", type=Path, help=r"raiz do pendrive, ex.: E:\ ")
    argumentos.add_argument("--instaladores", type=Path, help="pasta com vc_redist.x64.exe e OllamaSetup.exe")
    argumentos.add_argument("--modelo-ia", action="store_true", help="copiar o modelo do Ollama (~3,2 GB)")
    opcoes = argumentos.parse_args(argv)
    modelos_ia = Path.home() / ".ollama" / "models" if opcoes.modelo_ia else None
    try:
        destino = montar(opcoes.pendrive, instaladores=opcoes.instaladores, modelos_ia=modelos_ia)
    except FileNotFoundError as erro:
        print(erro)
        return 1
    print(f"Pronto: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
