"""Backup (Fase 2, ADR 0008).

1. Cópia consistente do banco com `sqlcipher_export`: continua criptografada com a mesma chave.
2. Confere a cópia (abre com a chave e roda `integrity_check`) antes de enviar.
3. Envia com rclone para um remoto `crypt` sobre o Google Drive: criptografado de novo,
   inclusive o nome do arquivo, antes de sair do computador.
4. Guarda as últimas cópias locais e apaga do remoto as que passaram de 30 dias.
5. Registra o resultado no banco: o aviso na tela olha o último backup que deu certo.
"""

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import sqlcipher3
from sqlmodel import Session, col, select

from app.models import RegistroBackup, agora

PREFIXO = "consultorio-"
MANTER_LOCAL = 7  # cópias no próprio computador
DIAS_NO_REMOTO = 30  # cópias no Google Drive
DIAS_ALERTA = 2  # aviso na tela se o último backup tiver mais que isso
TEMPO_LIMITE = 30 * 60  # segundos para cada comando do rclone

Rodar = Callable[[list[str]], subprocess.CompletedProcess]


class FalhaBackup(Exception):
    """Algo impediu o backup. A mensagem vai para o registro (nunca contém dado de paciente)."""


# ---------- cópia ----------

def _abrir(caminho: Path, chave: str) -> sqlcipher3.Connection:
    conexao = sqlcipher3.connect(str(caminho), isolation_level=None)  # transações manuais
    conexao.execute("PRAGMA key = '" + chave.replace("'", "''") + "'")  # PRAGMA não aceita parâmetro
    return conexao


def nome_da_copia(momento: datetime) -> str:
    return f"{PREFIXO}{momento.astimezone():%Y-%m-%d_%H%M%S}.db"


def fazer_copia(origem: Path, chave: str, pasta: Path, momento: datetime) -> Path:
    """Copia o banco para `pasta`, ainda criptografado com a mesma chave. Devolve o arquivo novo."""
    if not origem.exists():
        raise FalhaBackup(f"banco não encontrado em {origem}")
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / nome_da_copia(momento)
    parcial = destino.with_suffix(".parcial")  # só vira .db depois de conferida
    parcial.unlink(missing_ok=True)

    conexao = _abrir(origem, chave)
    try:
        conexao.execute("ATTACH DATABASE ? AS copia KEY ?", (str(parcial), chave))
        conexao.execute("BEGIN")  # leitura consistente, mesmo com o sistema aberto
        conexao.execute("SELECT sqlcipher_export('copia')")
        conexao.execute("COMMIT")
        conexao.execute("DETACH DATABASE copia")
    except sqlcipher3.DatabaseError as erro:
        raise FalhaBackup(f"não foi possível copiar o banco ({erro})") from erro
    finally:
        conexao.close()

    conferir_copia(parcial, chave)
    parcial.replace(destino)
    return destino


def conferir_copia(caminho: Path, chave: str) -> None:
    """Abre a cópia com a chave e confere a integridade. Backup que não abre não é backup."""
    conexao = _abrir(caminho, chave)
    try:
        resultado = conexao.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlcipher3.DatabaseError as erro:
        raise FalhaBackup("a cópia não abre com a chave do banco") from erro
    finally:
        conexao.close()
    if resultado != "ok":
        raise FalhaBackup(f"a cópia falhou na verificação de integridade ({resultado})")


def limpar_locais(pasta: Path, manter: int = MANTER_LOCAL) -> list[Path]:
    """Apaga as cópias locais mais antigas, deixando as `manter` mais recentes."""
    copias = sorted(pasta.glob(f"{PREFIXO}*.db"))  # o nome tem a data: ordem alfabética = cronológica
    antigas = copias[:-manter] if manter > 0 else copias
    for arquivo in antigas:
        arquivo.unlink()
    for sobra in pasta.glob(f"{PREFIXO}*.parcial"):  # cópia interrompida
        sobra.unlink()
    return antigas


# ---------- envio ----------

def _rodar(comando: list[str]) -> subprocess.CompletedProcess:
    sem_janela = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run(comando, capture_output=True, text=True, timeout=TEMPO_LIMITE, creationflags=sem_janela)


def _ultima_linha(texto: str) -> str:
    linhas = [linha.strip() for linha in (texto or "").splitlines() if linha.strip()]
    return linhas[-1][:200] if linhas else "sem detalhes"


def enviar(arquivo: Path, remoto: str, rclone: str, rodar: Rodar = _rodar) -> str | None:
    """Envia a cópia e limpa o remoto. Devolve um aviso se só a limpeza falhou."""
    try:
        resposta = rodar([rclone, "copy", str(arquivo), remoto])
    except FileNotFoundError as erro:
        raise FalhaBackup("rclone não está instalado neste computador") from erro
    except subprocess.TimeoutExpired as erro:
        raise FalhaBackup("o envio demorou demais (internet lenta ou fora do ar?)") from erro
    if resposta.returncode != 0:
        raise FalhaBackup(f"o envio falhou: {_ultima_linha(resposta.stderr)}")

    try:
        limpeza = rodar([rclone, "delete", remoto, "--min-age", f"{DIAS_NO_REMOTO}d",
                         "--include", f"{PREFIXO}*.db"])
    except (OSError, subprocess.TimeoutExpired):
        return "enviado, mas a limpeza das cópias antigas no Drive não rodou"
    if limpeza.returncode != 0:
        return f"enviado, mas a limpeza das cópias antigas falhou: {_ultima_linha(limpeza.stderr)}"
    return None


# ---------- execução completa ----------

def executar(s: Session, origem: Path, chave: str, pasta: Path, remoto: str, rclone: str,
             rodar: Rodar = _rodar, momento: datetime | None = None) -> RegistroBackup:
    momento = momento or agora()
    nome = nome_da_copia(momento)
    try:
        copia = fazer_copia(origem, chave, pasta, momento)
        if not remoto:
            # Cópia no mesmo computador não protege de roubo ou defeito: não silencia o aviso.
            raise FalhaBackup("nenhum destino na nuvem configurado; ficou só a cópia local")
        detalhe = enviar(copia, remoto, rclone, rodar)
        registro = RegistroBackup(quando=momento, ok=True, arquivo=nome, tamanho=copia.stat().st_size, detalhe=detalhe)
    except (FalhaBackup, OSError) as erro:
        registro = RegistroBackup(quando=momento, ok=False, arquivo=nome, detalhe=str(erro)[:300])
    finally:
        limpar_locais(pasta)
    s.add(registro)
    s.commit()
    s.refresh(registro)
    return registro


# ---------- aviso na tela ----------

def ultimo_ok(s: Session) -> RegistroBackup | None:
    consulta = select(RegistroBackup).where(RegistroBackup.ok == True)  # noqa: E712 (SQL)
    return s.exec(consulta.order_by(col(RegistroBackup.quando).desc()).limit(1)).first()


@dataclass
class Aviso:
    curto: str  # etiqueta no cabeçalho
    completo: str  # explicação (ao passar o mouse e para leitores de tela)


def aviso(s: Session, momento: datetime | None = None) -> Aviso | None:
    """Aviso de backup atrasado, ou None se o último backup tem no máximo 2 dias."""
    momento = momento or agora()
    ultimo = ultimo_ok(s)
    if ultimo is None:
        return Aviso("Sem backup", "Nenhum backup foi feito ainda: os prontuários só existem neste computador.")
    passado = momento - ultimo.quando
    if passado <= timedelta(days=DIAS_ALERTA):
        return None
    quando = ultimo.quando.astimezone().strftime("%d/%m/%Y")
    return Aviso(f"Backup atrasado · {passado.days} dias",
                 f"O último backup foi há {passado.days} dias ({quando}). "
                 "Deixe o computador ligado e conectado à internet para o backup rodar.")
