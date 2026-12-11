"""Instala ou atualiza o sistema a partir do pendrive (ADR 0016).

    E:\\ConsultorioDigital-Instalacao\\INSTALAR.bat   (chama: Ferramentas.exe instalar)

- Instalação nova: copia tudo para C:\\ConsultorioDigital, cria o .env com uma chave nova (conferida
  pelo papel) e cria o atalho.
- Atualização: troca só o programa. O .env, o banco, os backups e os modelos ficam como estão.
"""

import os
import secrets
import shutil
import stat
from pathlib import Path

from app import abrir, config, ferramentas

DESTINO_PADRAO = Path(r"C:\ConsultorioDigital")
PROGRAMA = {"Consultorio.exe", "Ferramentas.exe", "_internal"}
NUNCA_DO_PENDRIVE = {".env", "dados", "backups", "logs"}  # dados de verdade nunca vêm de fora

MODELO_ENV = """# Criado pelo instalador em {pasta}. NUNCA copie este arquivo para o pendrive ou para a nuvem.
# A chave está anotada no kit de emergência (docs/instalacao.md).
CONSULTORIO_CHAVE_DB={chave}
CONSULTORIO_AMBIENTE=producao
CONSULTORIO_MINUTOS_INATIVIDADE=15
"""


def _liberar_e_repetir(funcao, caminho, _erro) -> None:
    os.chmod(caminho, stat.S_IWRITE)  # tira o "somente leitura" (o OneDrive marca pastas assim)
    funcao(caminho)


def apagar_pasta(pasta: Path) -> None:
    shutil.rmtree(pasta, onexc=_liberar_e_repetir)


def copiar_pasta(origem: Path, alvo: Path, ignore=None) -> None:
    """Copia sem levar a marca de "somente leitura", para a próxima atualização conseguir apagar."""
    shutil.copytree(origem, alvo, ignore=ignore)
    for raiz, pastas, arquivos in os.walk(alvo):
        for nome in pastas + arquivos:
            os.chmod(Path(raiz) / nome, stat.S_IWRITE | stat.S_IREAD)
    os.chmod(alvo, stat.S_IWRITE | stat.S_IREAD)


def gerar_chave() -> str:
    """32 caracteres (0-9 e a-f): forte e fácil de copiar no papel, sem O/0 ou l/1 para confundir."""
    return secrets.token_hex(16)


def em_grupos(chave: str) -> str:
    return " ".join(chave[i:i + 4] for i in range(0, len(chave), 4))


def ja_instalado(destino: Path) -> bool:
    return (destino / ".env").exists()


def banco_sem_chave(destino: Path) -> bool:
    """Há prontuários, mas sumiu o .env: uma chave nova não abriria esse banco."""
    return not ja_instalado(destino) and (destino / "dados").exists() and any((destino / "dados").glob("*.db"))


def copiar(origem: Path, destino: Path, atualizar: bool, avisar=print) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    for item in sorted(origem.iterdir()):
        if item.name in NUNCA_DO_PENDRIVE or (atualizar and item.name not in PROGRAMA):
            continue
        alvo = destino / item.name
        avisar(f"  copiando {item.name}...")
        if item.is_dir():
            if alvo.exists():
                apagar_pasta(alvo)  # versão antiga do programa: troca inteira, sem sobrar arquivo velho
            copiar_pasta(item, alvo)
        else:
            shutil.copy2(item, alvo)


def conferir_chave_no_papel(chave: str, entrada=input, avisar=print) -> None:
    while True:
        avisar("\n" + "=" * 60)
        avisar(f"   CHAVE DO BANCO:   {em_grupos(chave)}")
        avisar("=" * 60)
        avisar("Anote essa chave no papel do kit de emergência, com calma.")
        avisar("Sem ela, nem você nem ninguém abre os prontuários nem os backups.")
        digitada = entrada("\nAgora digite a chave LENDO DO PAPEL (os espaços não importam): ")
        if digitada.replace(" ", "").strip().lower() == chave:
            avisar("Confere. O papel está certo.")
            return
        avisar("\nNão confere com a chave. Corrija o papel e tente de novo.")


def instalar(origem: Path, destino: Path = DESTINO_PADRAO, entrada=input, avisar=print,
             criar_atalho=None) -> int:
    criar_atalho = criar_atalho or ferramentas.criar_atalho
    if origem.resolve() == destino.resolve():
        avisar("Este instalador roda a partir do pendrive, não da pasta já instalada.")
        return 1
    if abrir.esta_no_ar(abrir.endereco(config.porta())):
        avisar("O sistema está aberto. Feche pelo botão \"Fechar o sistema\" e rode o instalador de novo.")
        return 1
    if banco_sem_chave(destino):
        avisar(f"Em {destino} há um banco de dados, mas não o .env com a chave.")
        avisar("Não vou criar uma chave nova: ela não abriria esse banco.")
        avisar("Crie o .env com a chave do kit de emergência (docs/instalacao.md) e rode de novo.")
        return 1

    atualizar = ja_instalado(destino)
    if atualizar:
        avisar(f"O sistema já está instalado em {destino}. Vou ATUALIZAR só o programa.")
        avisar("Os prontuários, o .env, os backups e os modelos não são tocados.")
    else:
        avisar(f"Vou instalar o Consultório Digital em {destino}.")
    if entrada("Continuar? (s/n): ").strip().lower() not in ("s", "sim"):
        avisar("Nada foi feito.")
        return 0

    copiar(origem, destino, atualizar, avisar)
    if not atualizar:
        chave = gerar_chave()
        conferir_chave_no_papel(chave, entrada, avisar)
        (destino / ".env").write_text(MODELO_ENV.format(pasta=destino, chave=chave), encoding="utf-8")
    criar_atalho(destino)

    avisar("\nPronto. Abra pelo atalho \"Consultório Digital\" na área de trabalho.")
    if not atualizar:
        avisar("Próximos passos (docs/instalacao.md): primeiro acesso feito POR ELA, Ollama, backup e kit.")
    return 0


def main(argv: list[str] | None = None, entrada=input) -> int:
    destino = Path(argv[0]) if argv else DESTINO_PADRAO
    codigo = instalar(config.RAIZ, destino, entrada)
    entrada("\nPressione Enter para fechar.")
    return codigo
