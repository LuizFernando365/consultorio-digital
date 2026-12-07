"""Script de redefinição de senha esquecida (ADR 0005)."""

from sqlmodel import select

from app import acesso
from app.models import EventoAcesso, Paciente, RegistroAcesso, Usuaria
from scripts import redefinir_senha
from tests.test_login import _criar_usuaria


def _respostas(*textos):
    """Simula a pessoa digitando no terminal, na ordem."""
    fila = list(textos)
    return lambda _pergunta: fila.pop(0)


def test_redefine_a_senha_e_registra_no_log(engine, sessao_db):
    _criar_usuaria(sessao_db, senha="senha-esquecida")
    assert redefinir_senha.main(engine, _respostas("senha-nova-123", "senha-nova-123")) == 0

    sessao_db.expire_all()
    usuaria = sessao_db.exec(select(Usuaria)).one()
    assert acesso.senha_confere(usuaria.senha_hash, "senha-nova-123")
    assert not acesso.senha_confere(usuaria.senha_hash, "senha-esquecida")
    registro = sessao_db.exec(select(RegistroAcesso)).one()
    assert registro.evento == EventoAcesso.SENHA_REDEFINIDA
    assert registro.detalhe == "pelo script de redefinição"


def test_nova_senha_funciona_na_tela_de_entrar(engine, sessao_db, cliente_anonimo):
    _criar_usuaria(sessao_db, senha="senha-esquecida")
    redefinir_senha.main(engine, _respostas("senha-nova-123", "senha-nova-123"))
    assert cliente_anonimo.post("/entrar", data={"senha": "senha-esquecida"}).status_code == 401
    assert cliente_anonimo.post("/entrar", data={"senha": "senha-nova-123"}).status_code == 200


def test_errar_a_repeticao_permite_tentar_de_novo(engine, sessao_db, capsys):
    _criar_usuaria(sessao_db, senha="senha-esquecida")
    resultado = redefinir_senha.main(engine, _respostas("senha-nova-123", "senha-nova-321",
                                                        "senha-nova-123", "senha-nova-123"))
    assert resultado == 0
    assert "não são iguais" in capsys.readouterr().out


def test_tres_erros_nao_alteram_nada(engine, sessao_db, capsys):
    usuaria = _criar_usuaria(sessao_db, senha="senha-esquecida")
    hash_original = usuaria.senha_hash
    assert redefinir_senha.main(engine, _respostas(*["curta", "curta"] * 3)) == 1
    assert "Nada foi alterado" in capsys.readouterr().out
    sessao_db.expire_all()
    assert sessao_db.exec(select(Usuaria)).one().senha_hash == hash_original
    assert sessao_db.exec(select(RegistroAcesso)).all() == []


def test_sem_usuaria_manda_fazer_primeiro_acesso(engine, capsys):
    assert redefinir_senha.main(engine, _respostas()) == 1
    assert "primeiro acesso" in capsys.readouterr().out


def test_redefinir_nao_mexe_nos_prontuarios(engine, sessao_db):
    from datetime import date
    _criar_usuaria(sessao_db)
    sessao_db.add(Paciente(nome="Paciente Fictício", nascimento=date(1990, 1, 1), contato="x",
                           data_inicio=date(2024, 1, 1)))
    sessao_db.commit()
    redefinir_senha.main(engine, _respostas("senha-nova-123", "senha-nova-123"))
    sessao_db.expire_all()
    assert sessao_db.exec(select(Paciente)).one().nome == "Paciente Fictício"
