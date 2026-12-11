"""Instalador pelo pendrive (ADR 0016). Tudo em pastas temporárias."""

import pytest

from app import abrir, ferramentas, instalador
from scripts import montar_pendrive


@pytest.fixture(autouse=True)
def sistema_fechado(monkeypatch):
    monkeypatch.setattr(abrir, "esta_no_ar", lambda url: False)


@pytest.fixture
def pendrive(tmp_path):
    """A pasta ConsultorioDigital como fica no pendrive."""
    origem = tmp_path / "pendrive" / "ConsultorioDigital"
    (origem / "_internal" / "app").mkdir(parents=True)
    (origem / "_internal" / "app" / "versao.txt").write_text("nova", encoding="utf-8")
    (origem / "Consultorio.exe").write_text("exe novo", encoding="utf-8")
    (origem / "Ferramentas.exe").write_text("ferramentas", encoding="utf-8")
    (origem / "modelos" / "whisper-small").mkdir(parents=True)
    (origem / "modelos" / "whisper-small" / "model.bin").write_text("modelo", encoding="utf-8")
    # Coisas que nunca podem ir do pendrive para o notebook:
    (origem / ".env").write_text("CONSULTORIO_CHAVE_DB=chave-do-desenvolvimento", encoding="utf-8")
    (origem / "dados").mkdir()
    (origem / "dados" / "consultorio.db").write_text("banco ficticio", encoding="utf-8")
    return origem


class Roteiro:
    """Respostas digitadas em ordem; a chave lida do papel pode ser calculada na hora."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.perguntas = []
        self.chave_mostrada = None

    def avisar(self, texto=""):
        if "CHAVE DO BANCO:" in texto:
            self.chave_mostrada = texto.split("CHAVE DO BANCO:")[1].strip()

    def entrada(self, pergunta):
        self.perguntas.append(pergunta)
        resposta = self.respostas.pop(0)
        return resposta(self) if callable(resposta) else resposta


def _papel_certo(roteiro):
    return roteiro.chave_mostrada  # com os espaços dos grupos, como ela vai copiar


def _instalar(origem, destino, roteiro, atalhos):
    return instalador.instalar(origem, destino, roteiro.entrada, roteiro.avisar, atalhos.append)


def test_instalacao_nova(pendrive, tmp_path):
    destino = tmp_path / "C" / "ConsultorioDigital"
    roteiro, atalhos = Roteiro("s", _papel_certo), []
    assert _instalar(pendrive, destino, roteiro, atalhos) == 0

    assert (destino / "Consultorio.exe").read_text(encoding="utf-8") == "exe novo"
    assert (destino / "_internal" / "app" / "versao.txt").exists()
    assert (destino / "modelos" / "whisper-small" / "model.bin").exists()
    assert not (destino / "dados").exists()  # o banco fictício do pendrive não vem junto

    env = (destino / ".env").read_text(encoding="utf-8")
    chave = roteiro.chave_mostrada.replace(" ", "")
    assert f"CONSULTORIO_CHAVE_DB={chave}\n" in env
    assert "chave-do-desenvolvimento" not in env
    assert "CONSULTORIO_AMBIENTE=producao" in env
    assert atalhos == [destino]


def test_chave_nova_e_forte_a_cada_instalacao():
    chaves = {instalador.gerar_chave() for _ in range(20)}
    assert len(chaves) == 20
    assert all(len(c) == 32 and set(c) <= set("0123456789abcdef") for c in chaves)
    assert instalador.em_grupos("0123456789abcdef") == "0123 4567 89ab cdef"


def test_papel_errado_mostra_a_chave_de_novo(pendrive, tmp_path):
    destino = tmp_path / "ConsultorioDigital"
    roteiro, atalhos = Roteiro("s", "1234 errado", lambda r: r.chave_mostrada.upper()), []
    assert _instalar(pendrive, destino, roteiro, atalhos) == 0
    assert sum("LENDO DO PAPEL" in p for p in roteiro.perguntas) == 2
    assert (destino / ".env").exists()


def test_atualizacao_troca_so_o_programa(pendrive, tmp_path):
    destino = tmp_path / "ConsultorioDigital"
    (destino / "_internal" / "app").mkdir(parents=True)
    (destino / "_internal" / "app" / "arquivo-velho.txt").write_text("velho", encoding="utf-8")
    (destino / "Consultorio.exe").write_text("exe velho", encoding="utf-8")
    (destino / ".env").write_text("CONSULTORIO_CHAVE_DB=chave-dela", encoding="utf-8")
    (destino / "dados").mkdir()
    (destino / "dados" / "consultorio.db").write_text("prontuarios dela", encoding="utf-8")
    (destino / "modelos").mkdir()

    roteiro, atalhos = Roteiro("s"), []
    assert _instalar(pendrive, destino, roteiro, atalhos) == 0

    assert (destino / "Consultorio.exe").read_text(encoding="utf-8") == "exe novo"
    assert (destino / "_internal" / "app" / "versao.txt").exists()
    assert not (destino / "_internal" / "app" / "arquivo-velho.txt").exists()
    assert (destino / ".env").read_text(encoding="utf-8") == "CONSULTORIO_CHAVE_DB=chave-dela"
    assert (destino / "dados" / "consultorio.db").read_text(encoding="utf-8") == "prontuarios dela"
    assert not (destino / "modelos" / "whisper-small").exists()  # modelos dela: não mexe
    assert roteiro.chave_mostrada is None  # não gera chave nova
    assert atalhos == [destino]


def test_banco_sem_env_nao_ganha_chave_nova(pendrive, tmp_path):
    destino = tmp_path / "ConsultorioDigital"
    (destino / "dados").mkdir(parents=True)
    (destino / "dados" / "consultorio.db").write_text("prontuarios dela", encoding="utf-8")
    roteiro, atalhos = Roteiro(), []
    assert _instalar(pendrive, destino, roteiro, atalhos) == 1
    assert not (destino / ".env").exists()
    assert not (destino / "Consultorio.exe").exists()
    assert roteiro.perguntas == []


def test_sistema_aberto_nao_instala(pendrive, tmp_path, monkeypatch):
    monkeypatch.setattr(abrir, "esta_no_ar", lambda url: True)
    destino = tmp_path / "ConsultorioDigital"
    assert _instalar(pendrive, destino, Roteiro(), []) == 1
    assert not destino.exists()


def test_responder_nao_nao_faz_nada(pendrive, tmp_path):
    destino = tmp_path / "ConsultorioDigital"
    roteiro, atalhos = Roteiro("n"), []
    assert _instalar(pendrive, destino, roteiro, atalhos) == 0
    assert not destino.exists()
    assert atalhos == []


def test_nao_instala_em_cima_de_si_mesmo(pendrive):
    assert _instalar(pendrive, pendrive, Roteiro(), []) == 1


def test_atalho_aponta_para_a_pasta_instalada(tmp_path):
    programa, argumentos, icone = ferramentas.alvo_do_atalho(tmp_path / "ConsultorioDigital")
    assert programa == icone == tmp_path / "ConsultorioDigital" / "Consultorio.exe"
    assert argumentos == ""


def test_ferramentas_instalar_chama_o_instalador(monkeypatch):
    recebidos = []
    monkeypatch.setattr(instalador, "main", lambda argv: recebidos.append(argv) or 0)
    assert ferramentas.main(["instalar", r"D:\Outro"]) == 0
    assert recebidos == [[r"D:\Outro"]]
    assert "instalar" not in ferramentas.COMANDOS  # fora do menu da pasta instalada


# ---------- montar o pendrive ----------

@pytest.fixture
def projeto(tmp_path):
    raiz = tmp_path / "projeto"
    dist = raiz / "dist" / "ConsultorioDigital"
    (dist / "_internal").mkdir(parents=True)
    (dist / "Consultorio.exe").write_text("exe", encoding="utf-8")
    (dist / "logs").mkdir()
    (dist / "logs" / "sistema.log").write_text("log de teste", encoding="utf-8")
    (dist / ".env").write_text("CONSULTORIO_CHAVE_DB=nao-pode-sair", encoding="utf-8")
    (dist / "teste.db").write_text("banco", encoding="utf-8")
    (dist / "dados").mkdir()
    (dist / "dados" / "consultorio.db").write_text("banco", encoding="utf-8")
    (dist / "_internal" / "app" / "dados").mkdir(parents=True)  # lista de cidades: faz parte do programa
    (dist / "_internal" / "app" / "dados" / "municipios.json").write_text("{}", encoding="utf-8")
    (raiz / "modelos" / "whisper-small").mkdir(parents=True)
    (raiz / "modelos" / "whisper-small" / "model.bin").write_text("m", encoding="utf-8")
    (raiz / "empacotamento" / "pendrive").mkdir(parents=True)
    (raiz / "empacotamento" / "pendrive" / "INSTALAR.bat").write_text("@echo off", encoding="utf-8")
    (raiz / "docs").mkdir()
    for guia in montar_pendrive.GUIAS:
        (raiz / "docs" / guia).write_text(guia, encoding="utf-8")
    return raiz



def test_montar_pendrive(projeto, tmp_path):
    pendrive = tmp_path / "E"
    (pendrive / "sources").mkdir(parents=True)  # o que já estava no pendrive fica
    instaladores = tmp_path / "baixados"
    instaladores.mkdir()
    (instaladores / "vc_redist.x64.exe").write_text("vc", encoding="utf-8")

    destino = montar_pendrive.montar(pendrive, projeto, instaladores, avisar=lambda *_: None)

    sistema = destino / "ConsultorioDigital"
    assert (sistema / "Consultorio.exe").exists()
    assert (sistema / "modelos" / "whisper-small" / "model.bin").exists()
    assert not (sistema / ".env").exists()
    assert not (sistema / "logs").exists()
    assert not (sistema / "teste.db").exists()
    assert not (sistema / "dados").exists()  # a pasta do banco não vai
    assert (sistema / "_internal" / "app" / "dados" / "municipios.json").exists()  # a lista de cidades vai
    assert (destino / "INSTALAR.bat").exists()
    assert (destino / "guias" / "instalacao.md").exists()
    assert (destino / "instaladores" / "vc_redist.x64.exe").exists()
    assert not (destino / "ollama-models").exists()
    assert (pendrive / "sources").exists()


def test_montar_de_novo_troca_a_versao_antiga(projeto, tmp_path):
    pendrive = tmp_path / "E"
    velho = pendrive / montar_pendrive.NOME_PASTA / "ConsultorioDigital" / "arquivo-velho.txt"
    velho.parent.mkdir(parents=True)
    velho.write_text("velho", encoding="utf-8")
    montar_pendrive.montar(pendrive, projeto, avisar=lambda *_: None)
    assert not velho.exists()


def test_sem_executavel_avisa(projeto, tmp_path):
    import shutil

    shutil.rmtree(projeto / "dist")
    with pytest.raises(FileNotFoundError, match="gere o executável"):
        montar_pendrive.montar(tmp_path / "E", projeto, avisar=lambda *_: None)


def test_atualiza_mesmo_com_pastas_somente_leitura(pendrive, tmp_path):
    """O OneDrive marca pastas como somente leitura; a marca não pode travar a próxima atualização."""
    import os
    import stat

    destino = tmp_path / "C" / "ConsultorioDigital"
    travada = destino / "_internal" / "app" / "static" / "css"
    travada.mkdir(parents=True)
    (destino / ".env").write_text("CONSULTORIO_CHAVE_DB=dela", encoding="utf-8")
    os.chmod(travada, stat.S_IREAD)
    (pendrive / "_internal" / "css").mkdir(parents=True, exist_ok=True)
    os.chmod(pendrive / "_internal" / "css", stat.S_IREAD)

    assert instalador.instalar(pendrive, destino, entrada=lambda _: "s", avisar=lambda *_: None,
                               criar_atalho=lambda _: None) == 0
    assert not travada.exists()
    assert os.access(destino / "_internal" / "css", os.W_OK)  # a cópia nova não leva a marca
