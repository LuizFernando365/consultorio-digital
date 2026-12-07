"""Abrir com um clique e ferramentas do executável (ADR 0015)."""

import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app import abrir, config, ferramentas


@pytest.fixture
def servidor_falso():
    """Um servidor que responde /saude como o Consultório Digital."""

    class Atende(BaseHTTPRequestHandler):
        def do_GET(self):
            corpo = json.dumps({"status": "ok"} if self.path == "/saude" else {}).encode()
            self.send_response(200 if self.path == "/saude" else 404)
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Atende)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http.server_address[1]
    http.shutdown()


@pytest.fixture(autouse=True)
def _botao_de_fechar_volta_ao_normal():
    """O abrir.main liga o botão "Fechar o sistema" no app; cada teste começa e termina sem ele.

    (O monkeypatch não serve aqui: ao desfazer, ele apaga o atributo do app.state.)
    """
    from app.main import app

    app.state.encerrar = None
    yield
    app.state.encerrar = None


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------- pastas ----------

def test_no_desenvolvimento_dados_e_programa_ficam_no_projeto():
    assert config.RAIZ == config.RECURSOS == Path(config.__file__).resolve().parent.parent


def test_no_executavel_os_dados_ficam_ao_lado_do_exe(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ConsultorioDigital" / "Consultorio.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "ConsultorioDigital" / "_internal"), raising=False)
    dados, programa = config._pastas()
    assert dados == tmp_path / "ConsultorioDigital"
    assert programa == tmp_path / "ConsultorioDigital" / "_internal"


def test_porta_padrao_e_porta_invalida(monkeypatch):
    monkeypatch.delenv("CONSULTORIO_PORTA", raising=False)
    assert config.porta() == 8000
    monkeypatch.setenv("CONSULTORIO_PORTA", "8123")
    assert config.porta() == 8123
    monkeypatch.setenv("CONSULTORIO_PORTA", "abc")
    assert config.porta() == 8000


# ---------- abrir ----------

def test_reconhece_o_sistema_no_ar(servidor_falso):
    assert abrir.esta_no_ar(abrir.endereco(servidor_falso))


def test_porta_fechada_nao_esta_no_ar():
    porta = _porta_livre()
    assert not abrir.esta_no_ar(abrir.endereco(porta), espera=0.3)
    assert not abrir.porta_ocupada(porta)


def test_porta_usada_por_outro_programa_conta_como_ocupada():
    with socket.socket() as outro:
        outro.bind(("127.0.0.1", 0))
        outro.listen()
        porta = outro.getsockname()[1]
        assert abrir.porta_ocupada(porta)


def test_abre_o_navegador_quando_o_servidor_responde(servidor_falso):
    abertos = []
    assert abrir._abrir_quando_pronto(abrir.endereco(servidor_falso), 5, abertos.append)
    assert abertos == [f"http://127.0.0.1:{servidor_falso}/"]


def test_desiste_de_abrir_se_o_servidor_nao_sobe():
    abertos = []
    assert not abrir._abrir_quando_pronto(abrir.endereco(_porta_livre()), 0.5, abertos.append)
    assert abertos == []


def test_segundo_clique_so_abre_o_navegador(monkeypatch, servidor_falso):
    monkeypatch.setenv("CONSULTORIO_PORTA", str(servidor_falso))
    abertos = []
    monkeypatch.setattr(abrir.webbrowser, "open", abertos.append)
    assert abrir.main([]) == 0
    assert abertos == [f"http://127.0.0.1:{servidor_falso}/"]


def test_porta_ocupada_por_outro_programa_mostra_aviso(monkeypatch):
    with socket.socket() as outro:
        outro.bind(("127.0.0.1", 0))
        outro.listen()
        porta = outro.getsockname()[1]
        monkeypatch.setenv("CONSULTORIO_PORTA", str(porta))
        monkeypatch.setattr(abrir, "esta_no_ar", lambda url: False)
        avisos = []
        monkeypatch.setattr(abrir, "aviso", avisos.append)
        assert abrir.main([]) == 1
    assert str(porta) in avisos[0]


def test_sistema_que_nao_abre_mostra_aviso(monkeypatch):
    import uvicorn

    class ServidorQueFalha:
        started = False

        def __init__(self, _config):
            pass

        def run(self):
            raise SystemExit(1)

    monkeypatch.setenv("CONSULTORIO_PORTA", str(_porta_livre()))
    monkeypatch.setattr(uvicorn, "Server", ServidorQueFalha)
    monkeypatch.setattr(abrir, "_abrir_quando_pronto", lambda *a: None)
    avisos = []
    monkeypatch.setattr(abrir, "aviso", avisos.append)
    assert abrir.main([]) == 1
    assert "não conseguiu abrir" in avisos[0]
    assert "sistema.log" in avisos[0]


def test_servidor_so_escuta_no_proprio_computador_e_sem_log_de_enderecos(monkeypatch):
    import uvicorn

    configs = []

    class ServidorAnotado:
        started = True

        def __init__(self, config):
            configs.append(config)

        def run(self):
            pass

    monkeypatch.setenv("CONSULTORIO_PORTA", str(_porta_livre()))
    monkeypatch.setattr(uvicorn, "Server", ServidorAnotado)
    monkeypatch.setattr(abrir, "_abrir_quando_pronto", lambda *a: None)
    assert abrir.main([]) == 0
    assert configs[0].host == "127.0.0.1"
    assert configs[0].access_log is False  # a busca põe o nome do paciente no endereço


def test_botao_de_fechar_para_o_servidor(monkeypatch):
    import uvicorn

    from app.main import app

    servidores = []

    class ServidorAnotado:
        started = True
        should_exit = False

        def __init__(self, _config):
            servidores.append(self)

        def run(self):
            pass

    monkeypatch.setenv("CONSULTORIO_PORTA", str(_porta_livre()))
    monkeypatch.setattr(uvicorn, "Server", ServidorAnotado)
    monkeypatch.setattr(abrir, "_abrir_quando_pronto", lambda *a: None)
    abrir.main([])
    app.state.encerrar()
    assert servidores[0].should_exit is True


def test_backup_pela_tarefa_agendada(monkeypatch):
    from scripts import backup

    monkeypatch.setattr(backup, "main", lambda: 0)
    assert abrir.main(["--backup"]) == 0


def test_sem_janela_os_avisos_vao_para_o_log(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    abrir._log_em_arquivo(tmp_path / "logs")
    print("teste do log")
    sys.stdout.close()
    assert "teste do log" in (tmp_path / "logs" / "sistema.log").read_text(encoding="utf-8")


def test_log_grande_recomeca(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    (tmp_path / "sistema.log").write_text("x" * (abrir.TAMANHO_MAXIMO_LOG + 1), encoding="utf-8")
    abrir._log_em_arquivo(tmp_path)
    sys.stdout.close()
    assert (tmp_path / "sistema.log").stat().st_size == 0


# ---------- ferramentas ----------

def test_atalho_no_desenvolvimento_usa_pythonw_e_o_icone():
    programa, argumentos, icone = ferramentas.alvo_do_atalho()
    assert programa.name == "pythonw.exe"
    assert argumentos == "-m app.abrir"
    assert icone.exists()


def test_atalho_no_executavel_aponta_para_o_consultorio_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    programa, argumentos, icone = ferramentas.alvo_do_atalho()
    assert programa == icone == config.RAIZ / "Consultorio.exe"
    assert argumentos == ""


def test_comando_do_atalho():
    comando = ferramentas.comando_atalho(
        Path(r"C:\Users\d'Ana\ConsultorioDigital\Consultorio.exe"), "",
        Path(r"C:\Users\d'Ana\ConsultorioDigital\Consultorio.exe"), Path(r"C:\Users\d'Ana\ConsultorioDigital"))
    assert "GetFolderPath('Desktop')" in comando  # acha a área de trabalho mesmo se estiver no OneDrive
    assert "'Consultório Digital.lnk'" in comando
    assert r"$atalho.TargetPath = 'C:\Users\d''Ana\ConsultorioDigital\Consultorio.exe'" in comando
    assert r"$atalho.IconLocation = 'C:\Users\d''Ana\ConsultorioDigital\Consultorio.exe,0'" in comando
    assert comando.endswith("$atalho.Save()")


def test_ferramenta_desconhecida(capsys):
    assert ferramentas.main(["apagar-tudo"]) == 2
    assert "Comando desconhecido" in capsys.readouterr().out


def test_verificar_backup_recebe_o_arquivo(monkeypatch):
    from scripts import verificar_backup

    recebidos = []
    monkeypatch.setattr(verificar_backup, "main", lambda argv: recebidos.append(argv) or 0)
    assert ferramentas.main(["verificar-backup", r"backups\copia.db"]) == 0
    assert recebidos == [[r"backups\copia.db"]]


def test_menu_pergunta_o_arquivo_e_espera_antes_de_fechar(monkeypatch, capsys):
    from scripts import verificar_backup

    recebidos = []
    monkeypatch.setattr(verificar_backup, "main", lambda argv: recebidos.append(argv) or 0)
    numero = str(list(ferramentas.COMANDOS).index("verificar-backup") + 1)
    respostas = iter([numero, '"D:\\pendrive\\copia.db"', ""])
    perguntas = []

    def entrada(pergunta):
        perguntas.append(pergunta)
        return next(respostas)

    assert ferramentas._menu(entrada) == 0
    assert recebidos == [[r"D:\pendrive\copia.db"]]  # aspas de "copiar como caminho" saem
    assert "Enter para fechar" in perguntas[-1]


def test_menu_sem_escolha_so_fecha(capsys):
    assert ferramentas._menu(lambda _: "") == 0


# ---------- fechar o sistema sem desligar o computador ----------

@pytest.fixture
def desligar():
    """Faz o papel do servidor aberto pelo atalho: anota quando pedem para parar."""
    from app.main import app

    pedidos = []
    app.state.encerrar = lambda: pedidos.append("parar")
    return pedidos


def test_sem_atalho_nao_ha_botao_de_fechar(cliente):
    assert "/encerrar" not in cliente.get("/").text
    assert cliente.post("/encerrar").status_code == 404


def test_aberto_pelo_atalho_o_menu_tem_o_botao(cliente, desligar):
    html = cliente.get("/").text
    assert 'action="/encerrar"' in html
    assert "Fechar o sistema" in html
    assert desligar == []


def test_fechar_o_sistema(cliente, desligar, sessao_db):
    from sqlmodel import select

    from app.models import EventoAcesso, RegistroAcesso

    resposta = cliente.post("/encerrar")
    assert resposta.status_code == 200
    assert "O sistema foi fechado" in resposta.text
    assert "/static/" not in resposta.text  # o servidor já está parando: a página não pede mais nada
    assert desligar == ["parar"]
    eventos = sessao_db.exec(select(RegistroAcesso.evento)).all()
    assert eventos[-1] == EventoAcesso.SAIDA
    assert cliente.get("/", follow_redirects=False).headers["location"].startswith("/entrar")


def test_sem_login_nao_fecha(cliente_anonimo, desligar):
    resposta = cliente_anonimo.post("/encerrar", follow_redirects=False)
    assert resposta.status_code == 303
    assert desligar == []
