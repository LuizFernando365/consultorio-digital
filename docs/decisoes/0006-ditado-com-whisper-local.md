# 0006 — Ditado com Whisper local

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
Requisito 3 do v1: botão gravar no navegador → servidor local transcreve com Whisper → texto
aparece no campo Observação → a usuária revisa e salva. Regras do CLAUDE.md: nenhum dado de
paciente vai para a nuvem; o áudio é apagado assim que o texto é salvo.

## Decisões
- **faster-whisper, modelo `small`, em português**, rodando na CPU com `int8`. Usa cerca de 1 GB de
  RAM (o notebook da usuária tem 12 GB). O `vad_filter` ignora os silêncios.
- **O áudio nunca toca o disco** (mais rígido que "apagar depois de salvar"):
  - o navegador grava com `MediaRecorder` (webm/opus) e guarda os pedaços só na memória da página;
  - o envio vai no **corpo do pedido**, não como upload de formulário, porque o upload de
    formulário pode criar um arquivo temporário;
  - o servidor lê o corpo, transcreve direto da memória (`io.BytesIO`), limpa o buffer e devolve só o texto;
  - nada do áudio vai para log ou mensagem de erro.
- **O texto entra no fim da Observação**, separado por uma linha em branco. Assim dá para ditar em
  várias partes e misturar com digitação. A usuária sempre revisa antes de salvar.
- **O modelo fica em `modelos/whisper-small`** (fora do git), baixado uma vez por
  `python -m scripts.baixar_modelo_ditado` direto do Hugging Face (só download; nada é enviado).
  Depois disso o ditado funciona sem internet.
- **O modelo carrega em segundo plano** quando a tela "Nova sessão" abre, para o primeiro ditado não esperar.
- **Uma transcrição por vez**, para não disputar memória e CPU.
- **Ditar conta como uso:** durante a gravação e a transcrição a página avisa o relógio de
  inatividade (ADR 0004), então o sistema não bloqueia no meio de um ditado longo.
- **Sem o modelo ou sem o motor,** a tela mostra "Ditado não instalado" ou uma mensagem clara.
  Digitar continua funcionando normalmente.
- Limite de 25 MB por gravação (cerca de 1 hora de fala).

## Dependência do Windows
O motor do faster-whisper (`ctranslate2`) precisa do **Microsoft Visual C++ Redistributable 2015–2022 (x64)**.
Sem ele, a DLL não carrega. O sistema trata esse caso e mostra uma mensagem clara.
**No empacotamento (PyInstaller)** essas DLLs precisam ir junto, ou o instalador precisa instalar o
Redistributable no notebook da usuária.

## Versão do `av`
O faster-whisper 1.2.1 chama `av.open(..., metadata_errors=...)`, uma opção que o `av` 19 removeu.
O `av` fica fixo em **18.1.1** no `requirements.txt` até sair uma versão do faster-whisper que aceite o 19.

## Verificação real (2026-12-07)
- Visual C++ Redistributable instalado nesta máquina com `winget install Microsoft.VCRedist.2015+.x64`.
- Uma frase fictícia, falada pela voz pt-BR do Windows e convertida para webm/opus, foi transcrita
  **palavra por palavra, com pontuação**. O modelo carregou em 2,4 s e cerca de 12 s de fala
  viraram texto em 5,9 s, na CPU.

## Testes
- Os testes usam um transcritor falso: rodam rápido e nunca carregam o modelo.
- Um teste com o Whisper de verdade roda quando o modelo e o motor estão instalados. Ele lê um
  webm/opus gerado na memória, como o do navegador, e confere que silêncio e tom puro não viram texto inventado.
