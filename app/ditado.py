"""Ditado: transcrição local com faster-whisper (ADR 0006).

O áudio chega do navegador, fica só na memória, vira texto e é descartado.
Nunca é gravado em disco e nunca sai do computador.
"""

import io
import threading
from pathlib import Path

LIMITE_BYTES = 25 * 1024 * 1024  # ~1 hora de fala em opus; bem acima de uma sessão ditada

# Dica para o modelo: contexto e pontuação em português.
CONTEXTO = "Registro de sessão de terapia, em português do Brasil, com pontuação."


class ModeloAusente(Exception):
    """O modelo do Whisper não foi baixado (scripts/baixar_modelo_ditado.py)."""


class MotorAusente(ModeloAusente):
    """O modelo existe, mas o motor (ctranslate2) não carrega: falta o Visual C++ Redistributable."""


def juntar(trechos) -> str:
    return " ".join(t.strip() for t in trechos if t.strip())


class TranscritorWhisper:
    """Carrega o modelo uma vez (na primeira vez que a tela de sessão abre) e transcreve."""

    def __init__(self, caminho: Path):
        self.caminho = caminho
        self._modelo = None
        self._carregando = threading.Lock()
        self._usando = threading.Lock()  # uma transcrição por vez: poupa memória e CPU

    def disponivel(self) -> bool:
        return (self.caminho / "model.bin").exists()

    def _carregar(self):
        with self._carregando:
            if self._modelo is None:
                if not self.disponivel():
                    raise ModeloAusente(str(self.caminho))
                try:
                    from faster_whisper import WhisperModel  # importa só quando precisa (é pesado)
                except OSError as erro:  # ex.: falta o Visual C++ Redistributable no Windows
                    raise MotorAusente(str(erro)) from erro

                self._modelo = WhisperModel(str(self.caminho), device="cpu", compute_type="int8")
        return self._modelo

    def preaquecer_em_segundo_plano(self) -> None:
        """Carrega o modelo sem travar a tela, para o primeiro ditado não demorar."""
        if self._modelo is None and self.disponivel():
            threading.Thread(target=self._carregar_em_silencio, daemon=True).start()

    def _carregar_em_silencio(self) -> None:
        try:
            self._carregar()
        except ModeloAusente:
            pass  # o aviso aparece quando ela tentar ditar

    def __call__(self, audio: bytes) -> str:
        modelo = self._carregar()
        with self._usando:
            segmentos, _info = modelo.transcribe(
                io.BytesIO(audio),  # direto da memória, sem arquivo temporário
                language="pt",
                beam_size=5,
                vad_filter=True,  # ignora silêncios longos
                initial_prompt=CONTEXTO,
            )
            return juntar(s.text for s in segmentos)
