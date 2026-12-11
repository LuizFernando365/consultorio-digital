"""O sistema cria e atualiza o próprio banco ao abrir (ADR 0009)."""

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app import backup, migracao
from app.db import criar_engine
from app.main import app
from tests.conftest import CHAVE_TESTE

PRIMEIRA_VERSAO = "8d3b0e416b50"  # só paciente e sessao


def _tabelas(engine):
    return set(inspect(engine).get_table_names())


def test_banco_novo_ganha_todas_as_tabelas(tmp_path):
    eng = criar_engine(tmp_path / "novo.db", CHAVE_TESTE)
    copia = migracao.atualizar_banco(eng, tmp_path / "copias")
    assert copia is None  # banco vazio: nada para guardar
    assert {"paciente", "sessao", "usuaria", "anexo", "registrobackup"} <= _tabelas(eng)
    assert migracao.versao_do_banco(eng) == migracao.versao_mais_nova()
    eng.dispose()


def test_banco_ja_atualizado_nao_faz_nada(engine, tmp_path):
    assert migracao.atualizar_banco(engine, tmp_path / "copias") is None
    assert not (tmp_path / "copias").exists()


def test_banco_antigo_com_dados_ganha_copia_antes_de_atualizar(tmp_path):
    from alembic import command

    caminho = tmp_path / "antigo.db"
    eng = criar_engine(caminho, CHAVE_TESTE)
    cfg = migracao._config_alembic()
    with eng.begin() as conexao:  # simula um banco de uma versão anterior do sistema
        cfg.attributes["connection"] = conexao
        command.upgrade(cfg, PRIMEIRA_VERSAO)
    with eng.begin() as conexao:
        conexao.exec_driver_sql(
            "INSERT INTO paciente (nome, nascimento, contato, data_inicio, status, criado_em) "
            "VALUES ('Paciente Fictício', '1990-01-01', 'x', '2024-01-01', 'ATIVO', '2024-01-01 00:00:00.000000')")

    copia = migracao.atualizar_banco(eng, tmp_path / "copias")

    assert copia is not None and copia.exists()
    backup.conferir_copia(copia, CHAVE_TESTE)  # a cópia abre e está íntegra
    assert "usuaria" not in _tabelas(criar_engine(copia, CHAVE_TESTE))  # é o banco de antes
    assert migracao.versao_do_banco(eng) == migracao.versao_mais_nova()
    with eng.connect() as conexao:  # os dados continuam lá
        assert conexao.exec_driver_sql("SELECT nome FROM paciente").scalar() == "Paciente Fictício"
    eng.dispose()


def test_ao_abrir_o_sistema_prepara_o_banco():
    chamadas = []
    original = app.state.preparar_banco
    app.state.preparar_banco = lambda: chamadas.append("preparou")
    try:
        with TestClient(app):
            assert chamadas == ["preparou"]  # antes de atender qualquer tela
    finally:
        app.state.preparar_banco = original


def test_endereco_antigo_vai_para_a_rua_e_a_migracao_pode_ser_repetida(tmp_path):
    from alembic import command
    from sqlalchemy import text

    eng = criar_engine(tmp_path / "antigo.db", CHAVE_TESTE)
    cfg = migracao._config_alembic()
    with eng.begin() as conexao:
        cfg.attributes["connection"] = conexao
        command.upgrade(cfg, "f7c2d84e6a13")  # a versão anterior à separação do endereço
    with eng.begin() as conexao:
        conexao.exec_driver_sql(
            "INSERT INTO paciente (nome, nascimento, contato, data_inicio, status, criado_em, endereco) "
            "VALUES ('Paciente Fictício', '1990-01-01', 'x', '2024-01-01', 'ATIVO', '2024-01-01 00:00:00.000000', "
            "'Rua Antiga, 10')")
        # Simula uma execução anterior que parou no meio: as colunas novas já existem, a versão não mudou.
        conexao.exec_driver_sql("ALTER TABLE paciente ADD COLUMN cpf VARCHAR")

    migracao.atualizar_banco(eng, pasta_copias=None)

    with eng.connect() as conexao:
        assert migracao.versao_do_banco(eng) == migracao.versao_mais_nova()
        assert conexao.execute(text("SELECT logradouro FROM paciente")).scalar() == "Rua Antiga, 10"
        colunas = {c["name"] for c in inspect(eng).get_columns("paciente")}
        assert "endereco" not in colunas and {"cpf", "cep", "uf"} <= colunas
        assert "lancamento" in _tabelas(eng) and "despesa" not in _tabelas(eng)
    eng.dispose()
