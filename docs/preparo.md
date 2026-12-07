# Preparação da sessão com IA local: instalação

A preparação da sessão (ADR 0011) usa o **Ollama**, um programa que roda a IA no próprio computador.
Nenhum texto de paciente sai do notebook.

## Instalar (uma vez)

1. Instale o Ollama:

   ```powershell
   winget install --id Ollama.Ollama -e
   ```

   Ele fica aberto em segundo plano (ícone perto do relógio) e volta sozinho quando o Windows liga.

2. Baixe o modelo (cerca de 3,3 GB; demora conforme a internet):

   ```powershell
   ollama pull gemma3:4b
   ```

3. Abra o sistema e entre em **Nova sessão** com um paciente que já tenha sessões. A área
   "Preparação da sessão" deve mostrar o botão **Preparar agora**.

## Se aparecer "Preparação com IA não instalada"

- O Ollama está aberto? Procure o ícone perto do relógio, ou rode `ollama list` no PowerShell.
- O modelo aparece em `ollama list`? Se não, repita o passo 2.
- Usa outro modelo? Ajuste `CONSULTORIO_MODELO_PREPARO` no `.env`, por exemplo `qwen2.5:3b`, que é
  mais leve.

## Privacidade

- O sistema só conversa com o Ollama em `127.0.0.1`, o próprio computador, e recusa qualquer outro endereço.
- O Ollama pode procurar atualizações dele mesmo na internet, mas não envia o que a IA lê nem o que ela escreve.
