"""Baixa o modelo Whisper "small" para a pasta modelos/ (uma vez só, ~480 MB).

    .venv\\Scripts\\python -m scripts.baixar_modelo_ditado

O download vem do Hugging Face (Systran/faster-whisper-small) e não envia nenhum
dado. Depois disso o ditado funciona sem internet. A pasta modelos/ não vai para o git.
"""

import sys

from app import config

REPOSITORIO = "Systran/faster-whisper-small"
ARQUIVOS = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]


def main() -> int:
    destino = config.caminho_modelo_ditado()
    if (destino / "model.bin").exists():
        print(f"O modelo já está em {destino}.")
        return 0
    from huggingface_hub import snapshot_download  # veio junto com o faster-whisper

    print(f"Baixando o modelo para {destino} (~480 MB)…")
    snapshot_download(REPOSITORIO, local_dir=str(destino), allow_patterns=ARQUIVOS)
    print("Pronto. Abra (ou reinicie) o sistema e use o botão Ditar na Nova sessão.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
