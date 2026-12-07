"""Ditado (requisito 3, ADR 0006): o navegador grava, o servidor local transcreve."""

import io

import pytest

from app import config, ditado
from app.main import app


def _audio_webm(segundos=1.0, tom=False):
    """Gera um áudio webm/opus na memória, igual ao que o navegador grava."""
    import av
    import numpy as np

    taxa = 48000
    t = np.arange(int(taxa * segundos)) / taxa
    onda = (np.sin(2 * np.pi * 220 * t) * 8000 if tom else np.zeros_like(t)).astype(np.int16)
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="webm") as saida:
        trilha = saida.add_stream("libopus", rate=taxa, layout="mono")
        quadro = av.AudioFrame.from_ndarray(onda.reshape(1, -1), format="s16", layout="mono")
        quadro.sample_rate = taxa
        for pacote in trilha.encode(quadro):
            saida.mux(pacote)
        for pacote in trilha.encode(None):
            saida.mux(pacote)
    return buffer.getvalue()


# ---------- rota /ditado ----------

def test_ditado_devolve_o_texto_e_recebe_o_audio_inteiro(cliente):
    audio = b"audio-de-teste" * 1000
    resposta = cliente.post("/ditado", content=audio, headers={"Content-Type": "audio/webm"})
    assert resposta.status_code == 200
    assert resposta.json() == {"texto": "Texto ditado de teste."}
    assert app.state.transcritor.recebido == [audio]


def test_ditado_exige_login(cliente_anonimo):
    resposta = cliente_anonimo.post("/ditado", content=b"x", follow_redirects=False)
    assert resposta.status_code == 303
    assert app.state.transcritor.recebido == []  # nem chegou a transcrever


def test_ditado_sem_audio(cliente):
    resposta = cliente.post("/ditado", content=b"")
    assert resposta.status_code == 400
    assert "Nenhum áudio" in resposta.json()["erro"]


def test_ditado_longo_demais(cliente, monkeypatch):
    monkeypatch.setattr(ditado, "LIMITE_BYTES", 100)
    resposta = cliente.post("/ditado", content=b"x" * 101)
    assert resposta.status_code == 413
    assert app.state.transcritor.recebido == []


def test_ditado_sem_modelo_instalado(cliente):
    from tests.conftest import TranscritorFalso

    app.state.transcritor = TranscritorFalso(erro=ditado.ModeloAusente("modelos/x"))
    resposta = cliente.post("/ditado", content=b"x")
    assert resposta.status_code == 503
    assert "não foi instalado" in resposta.json()["erro"]


def test_audio_ilegivel_da_mensagem_generica(cliente):
    from tests.conftest import TranscritorFalso

    app.state.transcritor = TranscritorFalso(erro=ValueError("detalhe interno"))
    resposta = cliente.post("/ditado", content=b"x")
    assert resposta.status_code == 422
    assert "detalhe interno" not in resposta.text


# ---------- tela ----------

def test_tela_de_sessao_mostra_o_botao_ditar(cliente):
    html = cliente.get("/sessoes/nova").text
    assert "data-ditado" in html
    assert "/static/js/ditado.js" in html
    assert cliente.get("/static/js/ditado.js").status_code == 200


def test_sem_modelo_a_tela_avisa_e_nao_mostra_o_botao(cliente):
    from tests.conftest import TranscritorFalso

    app.state.transcritor = TranscritorFalso(instalado=False)
    html = cliente.get("/sessoes/nova").text
    assert "Ditado não instalado" in html
    assert "data-ditado " not in html and "data-ditado>" not in html


# ---------- transcritor de verdade ----------

def test_transcritor_sem_modelo(tmp_path):
    transcritor = ditado.TranscritorWhisper(tmp_path / "nao-existe")
    assert not transcritor.disponivel()
    transcritor.preaquecer_em_segundo_plano()  # não quebra
    with pytest.raises(ditado.ModeloAusente):
        transcritor(b"x")


def test_motor_sem_visual_c_da_aviso_claro(cliente):
    from tests.conftest import TranscritorFalso

    app.state.transcritor = TranscritorFalso(erro=ditado.MotorAusente("dll"))
    resposta = cliente.post("/ditado", content=b"x")
    assert resposta.status_code == 503
    assert "Visual C++" in resposta.json()["erro"]


def test_juntar_trechos():
    assert ditado.juntar([" Paciente chegou.", "  ", " Falou da semana. "]) == "Paciente chegou. Falou da semana."


MODELO = config.caminho_modelo_ditado()


def _motor_carrega() -> bool:
    try:
        import ctranslate2  # noqa: F401
        return True
    except OSError:  # falta o Visual C++ Redistributable
        return False


@pytest.mark.skipif(not (MODELO / "model.bin").exists() or not _motor_carrega(),
                    reason="modelo Whisper não baixado ou motor sem o Visual C++ Redistributable")
def test_whisper_de_verdade_le_o_audio_do_navegador_sem_inventar_texto():
    """Com o modelo instalado: lê webm/opus direto da memória; silêncio e tom puro não viram texto."""
    transcritor = ditado.TranscritorWhisper(MODELO)
    assert transcritor(_audio_webm(1.5)) == ""
    assert transcritor(_audio_webm(1.5, tom=True)) == ""
