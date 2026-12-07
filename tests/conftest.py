"""Preparação compartilhada dos testes: um banco temporário e criptografado."""

import pytest
from sqlmodel import Session

from app import acesso, migracao, preparo
from app.db import criar_engine
from app.models import Usuaria

CHAVE_TESTE = "chave-so-para-teste"
SENHA_TESTE = "senha-so-para-teste"


@pytest.fixture
def caminho_db(tmp_path):
    return tmp_path / "teste.db"


@pytest.fixture
def engine(caminho_db):
    """Cria um banco novo em pasta temporária e aplica as migrações do Alembic."""
    eng = criar_engine(caminho_db, CHAVE_TESTE)
    migracao.atualizar_banco(eng, pasta_copias=None)
    yield eng
    eng.dispose()


@pytest.fixture
def sessao_db(engine):
    with Session(engine) as s:
        yield s


class TranscritorFalso:
    """Faz o papel do Whisper nos testes: devolve um texto fixo e guarda o áudio recebido."""

    def __init__(self, texto="Texto ditado de teste.", instalado=True, erro=None):
        self.texto, self.instalado, self.erro = texto, instalado, erro
        self.recebido: list[bytes] = []

    def disponivel(self):
        return self.instalado

    def preaquecer_em_segundo_plano(self):
        pass

    def __call__(self, audio):
        self.recebido.append(audio)
        if self.erro:
            raise self.erro
        return self.texto


class IAFalsa:
    """Faz o papel do Ollama nos testes: responde um texto fixo e guarda os pedidos recebidos."""

    modelo = "ia-falsa"

    def __init__(self, instalada=True, erro=None):
        self.instalada = instalada
        self.erro = erro
        self.pedidos: list[list[dict]] = []

    def disponivel(self):
        return self.instalada

    def gerar(self, mensagens, esquema):
        self.pedidos.append(mensagens)
        if self.erro:
            raise self.erro
        return {
            "resumo": f"Resumo fictício número {len(self.pedidos)}.",
            "retomar": ["- Tema em aberto da última sessão"],
            "sugestoes": ["Retomar o combinado", "  "],
        }


@pytest.fixture
def cliente_anonimo(engine):
    """Navegador de teste sem login. As telas usam o banco temporário, nunca o banco real."""
    from fastapi.testclient import TestClient

    from app.db import obter_sessao
    from app.main import app

    def sessao_de_teste():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[obter_sessao] = sessao_de_teste
    app.state.sessoes = acesso.Sessoes(15)  # cada teste começa sem ninguém logado
    app.state.transcritor = TranscritorFalso()  # nunca carrega o Whisper de verdade nos testes
    app.state.preparador = preparo.Preparador(IAFalsa(), lambda: engine)  # nunca chama o Ollama de verdade
    preparar_original = app.state.preparar_banco
    app.state.preparar_banco = lambda: None  # o banco temporário já foi preparado acima
    with TestClient(app) as c:
        yield c
    app.state.preparar_banco = preparar_original
    app.dependency_overrides.clear()


@pytest.fixture
def cliente(cliente_anonimo, sessao_db):
    """Navegador de teste já logado (usuária fictícia "Ana Teste")."""
    sessao_db.add(Usuaria(nome="Ana Teste", senha_hash=acesso.gerar_hash(SENHA_TESTE)))
    sessao_db.commit()
    resposta = cliente_anonimo.post("/entrar", data={"senha": SENHA_TESTE}, follow_redirects=False)
    assert resposta.status_code == 303
    return cliente_anonimo
