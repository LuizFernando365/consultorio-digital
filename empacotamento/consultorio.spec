# Receita do PyInstaller (ADR 0015). Gerar com:
#     .venv\Scripts\python -m PyInstaller empacotamento\consultorio.spec --noconfirm
# Resultado: dist\ConsultorioDigital\ com Consultorio.exe e Ferramentas.exe.

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

RAIZ = Path(SPECPATH).parent
ICONE = str(RAIZ / "empacotamento" / "icone.ico")

arquivos = [
    (str(RAIZ / "app" / "templates"), "app/templates"),
    (str(RAIZ / "app" / "static"), "app/static"),
    (str(RAIZ / "app" / "dados"), "app/dados"),  # lista de municípios por estado (IBGE)
    (str(RAIZ / "migracoes"), "migracoes"),  # o Alembic lê os .py das migrações do disco
    (str(RAIZ / "alembic.ini"), "."),
    (str(RAIZ / "LICENSE"), "."),
    *collect_data_files("faster_whisper"),  # modelo do VAD (assets/)
]
bibliotecas = collect_dynamic_libs("ctranslate2")
ocultos = [
    *collect_submodules("uvicorn"),  # o uvicorn escolhe partes por nome, na hora de rodar
    *collect_submodules("alembic"),  # usado pelas migrações, que não estão no código analisado
    "sqlmodel",
]
fora = ["tkinter", "pytest", "faker", "IPython", "matplotlib"]


def analisar(script):
    return Analysis(
        [str(RAIZ / "empacotamento" / script)],
        pathex=[str(RAIZ)],
        binaries=bibliotecas,
        datas=arquivos,
        hiddenimports=ocultos,
        excludes=fora,
    )


sistema = analisar("iniciar.py")
ferramentas = analisar("ferramentas.py")


def executavel(analise, nome, janela):
    return EXE(
        PYZ(analise.pure),
        analise.scripts,
        [],
        exclude_binaries=True,
        name=nome,
        icon=ICONE,
        console=janela,
        upx=False,
    )


COLLECT(
    executavel(sistema, "Consultorio", janela=False),
    sistema.binaries,
    sistema.datas,
    executavel(ferramentas, "Ferramentas", janela=True),
    ferramentas.binaries,
    ferramentas.datas,
    name="ConsultorioDigital",
    upx=False,
)
