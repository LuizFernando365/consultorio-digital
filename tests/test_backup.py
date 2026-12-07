"""Backup (Fase 2, ADR 0008): cópia criptografada, envio com rclone crypt e aviso de 2 dias."""

import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlmodel import select

from app import backup, config
from app.models import Paciente, RegistroBackup, agora
from scripts import agendar_backup, verificar_backup
from tests.conftest import CHAVE_TESTE

NOME_FICTICIO = "Paciente Fictício do Backup"


@pytest.fixture
def banco_com_dados(engine, sessao_db, caminho_db):
    sessao_db.add(Paciente(nome=NOME_FICTICIO, nascimento=date(1990, 1, 1), contato="x", data_inicio=date(2024, 1, 1)))
    sessao_db.commit()
    return caminho_db


class RcloneFalso:
    """Faz o papel do rclone: guarda os comandos e devolve o código escolhido."""

    def __init__(self, codigo_copy=0, codigo_delete=0, erro=None):
        self.codigos = {"copy": codigo_copy, "delete": codigo_delete}
        self.erro = erro
        self.comandos: list[list[str]] = []

    def __call__(self, comando):
        self.comandos.append(comando)
        if self.erro:
            raise self.erro
        return subprocess.CompletedProcess(comando, self.codigos[comando[1]], "", "ERROR: algo deu errado\n")


# ---------- cópia ----------

def test_copia_continua_criptografada_e_tem_os_dados(banco_com_dados, tmp_path):
    copia = backup.fazer_copia(banco_com_dados, CHAVE_TESTE, tmp_path / "backups", agora())
    assert copia.name.startswith("consultorio-") and copia.suffix == ".db"
    assert NOME_FICTICIO.encode() not in copia.read_bytes()  # ilegível sem a chave
    assert verificar_backup.resumo(copia, CHAVE_TESTE)["paciente"] == 1


def test_copia_nao_abre_com_outra_chave(banco_com_dados, tmp_path):
    copia = backup.fazer_copia(banco_com_dados, CHAVE_TESTE, tmp_path, agora())
    with pytest.raises(backup.FalhaBackup, match="não abre"):
        backup.conferir_copia(copia, "chave-errada")


def test_chave_com_aspas_funciona(tmp_path):
    from app.db import criar_engine

    chave = "chave com 'aspas' e espaço"
    origem = tmp_path / "origem.db"
    eng = criar_engine(origem, chave)
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE t (x)")
    eng.dispose()
    copia = backup.fazer_copia(origem, chave, tmp_path / "b", agora())
    backup.conferir_copia(copia, chave)


def test_banco_inexistente_e_falha_clara(tmp_path):
    with pytest.raises(backup.FalhaBackup, match="não encontrado"):
        backup.fazer_copia(tmp_path / "nao-existe.db", CHAVE_TESTE, tmp_path, agora())


def test_guarda_so_as_7_copias_mais_recentes(tmp_path):
    for dia in range(1, 11):
        (tmp_path / f"consultorio-2026-12-{dia:02d}_120000.db").write_bytes(b"x")
    (tmp_path / "consultorio-2026-12-11_120000.parcial").write_bytes(b"x")
    (tmp_path / "outro-arquivo.txt").write_bytes(b"x")
    apagadas = backup.limpar_locais(tmp_path)
    assert [a.name[12:22] for a in apagadas] == ["2026-12-01", "2026-12-02", "2026-12-03"]
    assert sorted(f.name for f in tmp_path.iterdir())[0] == "consultorio-2026-12-04_120000.db"
    assert not list(tmp_path.glob("*.parcial"))
    assert (tmp_path / "outro-arquivo.txt").exists()  # só mexe nas cópias


# ---------- envio ----------

def test_envia_e_limpa_o_remoto(tmp_path):
    rclone = RcloneFalso()
    arquivo = tmp_path / "consultorio-x.db"
    assert backup.enviar(arquivo, "consultorio-crypt:", "rclone", rclone) is None
    assert rclone.comandos == [
        ["rclone", "copy", str(arquivo), "consultorio-crypt:"],
        ["rclone", "delete", "consultorio-crypt:", "--min-age", "30d", "--include", "consultorio-*.db"],
    ]


def test_falha_no_envio(tmp_path):
    with pytest.raises(backup.FalhaBackup, match="algo deu errado"):
        backup.enviar(tmp_path / "x.db", "r:", "rclone", RcloneFalso(codigo_copy=1))


def test_falha_so_na_limpeza_ainda_conta_como_enviado(tmp_path):
    aviso = backup.enviar(tmp_path / "x.db", "r:", "rclone", RcloneFalso(codigo_delete=1))
    assert "limpeza" in aviso


def test_rclone_nao_instalado(tmp_path):
    with pytest.raises(backup.FalhaBackup, match="não está instalado"):
        backup.enviar(tmp_path / "x.db", "r:", "rclone", RcloneFalso(erro=FileNotFoundError()))


# ---------- execução completa e registro ----------

def test_executar_registra_sucesso(banco_com_dados, sessao_db, tmp_path):
    registro = backup.executar(sessao_db, banco_com_dados, CHAVE_TESTE, tmp_path, "r:", "rclone", RcloneFalso())
    assert registro.ok and registro.detalhe is None and registro.tamanho > 0
    assert (tmp_path / registro.arquivo).exists()


def test_executar_registra_falha_e_guarda_a_copia_local(banco_com_dados, sessao_db, tmp_path):
    registro = backup.executar(sessao_db, banco_com_dados, CHAVE_TESTE, tmp_path, "r:", "rclone",
                               RcloneFalso(erro=FileNotFoundError()))
    assert not registro.ok and "não está instalado" in registro.detalhe
    assert (tmp_path / registro.arquivo).exists()  # a cópia local continua valendo
    assert NOME_FICTICIO not in registro.detalhe


def test_so_copia_local_nao_conta_como_backup(banco_com_dados, sessao_db, tmp_path):
    rclone = RcloneFalso()
    registro = backup.executar(sessao_db, banco_com_dados, CHAVE_TESTE, tmp_path, "", "rclone", rclone)
    assert not registro.ok and "só a cópia local" in registro.detalhe
    assert (tmp_path / registro.arquivo).exists()
    assert rclone.comandos == []
    assert backup.aviso(sessao_db).curto == "Sem backup"  # o aviso continua na tela


# ---------- aviso de 2 dias ----------

def _registro(sessao_db, dias_atras, ok=True):
    sessao_db.add(RegistroBackup(quando=agora() - timedelta(days=dias_atras), ok=ok, arquivo="x.db"))
    sessao_db.commit()


def test_aviso_sem_nenhum_backup(sessao_db):
    aviso = backup.aviso(sessao_db)
    assert aviso.curto == "Sem backup" and "Nenhum backup" in aviso.completo


def test_sem_aviso_com_backup_recente(sessao_db):
    _registro(sessao_db, 1.9)
    assert backup.aviso(sessao_db) is None


def test_aviso_com_backup_de_mais_de_2_dias(sessao_db):
    _registro(sessao_db, 3.2)
    _registro(sessao_db, 0.5, ok=False)  # tentativa recente que falhou não conta
    aviso = backup.aviso(sessao_db)
    assert aviso.curto == "Backup atrasado · 3 dias"
    assert "há 3 dias" in aviso.completo
    assert (agora() - timedelta(days=3.2)).astimezone().strftime("%d/%m/%Y") in aviso.completo


def test_faixa_de_aviso_na_tela(cliente, sessao_db):
    assert 'hx-get="/backup/aviso"' in cliente.get("/").text
    assert "Nenhum backup" in cliente.get("/backup/aviso").text
    _registro(sessao_db, 0.1)
    assert cliente.get("/backup/aviso").text.strip() == ""


def test_aviso_exige_login(cliente_anonimo):
    assert cliente_anonimo.get("/backup/aviso", follow_redirects=False).status_code == 303


# ---------- tarefa agendada ----------

def test_comando_da_tarefa_agendada():
    comando = agendar_backup.comando_powershell(
        Path(r"C:\app\.venv\Scripts\pythonw.exe"), "-m scripts.backup", Path(r"C:\app"), "13:00")
    assert r"-Execute 'C:\app\.venv\Scripts\pythonw.exe'" in comando
    assert "-Argument '-m scripts.backup'" in comando
    assert r"-WorkingDirectory 'C:\app'" in comando
    assert "-Daily -At '13:00'" in comando
    assert "-StartWhenAvailable" in comando  # computador desligado no horário: roda quando ligar
    assert "Register-ScheduledTask -TaskName 'Consultorio Digital - Backup'" in comando


def test_caminho_com_apostrofo_nao_quebra_o_comando():
    comando = agendar_backup.comando_powershell(
        Path(r"C:\Users\d'Ana\app\pythonw.exe"), "-m scripts.backup", Path(r"C:\Users\d'Ana\app"))
    assert r"'C:\Users\d''Ana\app\pythonw.exe'" in comando


def test_no_executavel_a_tarefa_chama_o_consultorio_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    programa, argumento = agendar_backup.programa_da_tarefa()
    assert programa == config.RAIZ / "Consultorio.exe"
    assert argumento == "--backup"
    comando = agendar_backup.comando_powershell(programa, argumento, config.RAIZ)
    assert "-Argument '--backup'" in comando


# ---------- rclone de verdade, com um remoto crypt numa pasta local ----------

RCLONE = config.programa_rclone()


def _rclone_instalado() -> bool:
    try:
        return subprocess.run([RCLONE, "version"], capture_output=True).returncode == 0
    except OSError:
        return False


@pytest.mark.skipif(not _rclone_instalado(), reason="rclone não instalado")
def test_rclone_crypt_de_verdade(banco_com_dados, sessao_db, tmp_path, monkeypatch):
    """A pasta "nuvem" faz o papel do Google Drive: o que chega lá está criptografado, até o nome."""
    nuvem = tmp_path / "nuvem"
    nuvem.mkdir()
    senha = subprocess.run([RCLONE, "obscure", "senha-ficticia-do-crypt"], capture_output=True, text=True).stdout.strip()
    monkeypatch.setenv("RCLONE_CONFIG", str(tmp_path / "rclone-vazio.conf"))  # não lê a configuração real
    monkeypatch.setenv("RCLONE_CONFIG_TESTECRYPT_TYPE", "crypt")
    monkeypatch.setenv("RCLONE_CONFIG_TESTECRYPT_REMOTE", str(nuvem))
    monkeypatch.setenv("RCLONE_CONFIG_TESTECRYPT_PASSWORD", senha)

    registro = backup.executar(sessao_db, banco_com_dados, CHAVE_TESTE, tmp_path / "locais", "testecrypt:", RCLONE)
    assert registro.ok, registro.detalhe

    na_nuvem = list(nuvem.iterdir())
    assert len(na_nuvem) == 1
    assert "consultorio" not in na_nuvem[0].name  # o nome também é criptografado
    original = (tmp_path / "locais" / registro.arquivo).read_bytes()
    assert na_nuvem[0].read_bytes() != original  # criptografado de novo pelo rclone

    # Restaurar: baixar pelo crypt devolve a cópia idêntica, que abre com a chave do banco.
    restaurado = tmp_path / "restaurado"
    subprocess.run([RCLONE, "copy", f"testecrypt:{registro.arquivo}", str(restaurado)], check=True)
    assert (restaurado / registro.arquivo).read_bytes() == original
    assert verificar_backup.resumo(restaurado / registro.arquivo, CHAVE_TESTE)["paciente"] == 1
