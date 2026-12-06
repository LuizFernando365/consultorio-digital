"""Testes da estrutura inicial: servidor, banco criptografado e seed."""

import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.main import app
from app.models import Paciente, Sessao
from scripts import seed


def test_servidor_responde():
    resposta = TestClient(app).get("/saude")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_seed_cria_pacientes_e_sessoes(sessao_db):
    seed.popular(sessao_db, n_pacientes=5)
    pacientes = sessao_db.exec(select(Paciente)).all()
    assert len(pacientes) == 5
    assert len(sessao_db.exec(select(Sessao)).all()) >= 5  # pelo menos 1 por paciente


def test_menor_de_idade_tem_responsavel(sessao_db):
    seed.popular(sessao_db, n_pacientes=30)
    hoje = date.today()
    for p in sessao_db.exec(select(Paciente)):
        if (hoje - p.nascimento).days < 18 * 365:
            assert p.responsavel, f"{p.nome} é menor e está sem responsável"


def test_banco_esta_criptografado(sessao_db, caminho_db):
    """Sem a chave, o arquivo do banco não pode ser lido."""
    seed.popular(sessao_db, n_pacientes=1)
    conexao_sem_chave = sqlite3.connect(caminho_db)
    with pytest.raises(sqlite3.DatabaseError):
        conexao_sem_chave.execute("SELECT * FROM paciente").fetchall()
    conexao_sem_chave.close()


def test_seed_bloqueado_fora_do_desenvolvimento(monkeypatch):
    monkeypatch.setenv("CONSULTORIO_AMBIENTE", "producao")
    with pytest.raises(SystemExit):
        seed.main()
