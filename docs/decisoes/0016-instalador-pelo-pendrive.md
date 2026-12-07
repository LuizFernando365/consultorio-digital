# ADR 0016 — Instalador pelo pendrive

Data: 2026-12-07
Status: aceita

## Contexto

O executável (ADR 0015) ainda exigia uns 6 passos manuais no notebook dela: copiar a pasta e o modelo,
gerar uma chave, escrever o `.env` (trocando `desenvolvimento` por `producao`) e criar o atalho.
Cada passo manual é uma chance de erro. O pior erro possível é a chave anotada errado no papel, porque
só aparece no dia em que o backup for necessário.

## Decisão

- **`scripts/montar_pendrive.py`** monta `E:\ConsultorioDigital-Instalacao\` com:
  - o executável, já com o modelo do ditado dentro;
  - os `.bat` e o `LEIA-ME.txt`;
  - os guias;
  - opcionalmente, os instaladores do Visual C++ e do Ollama e o modelo da IA.

  O script só mexe nessa pasta: o resto do pendrive fica como está. Ele **nunca** copia `.env`,
  `dados\`, `backups\`, `logs\`, `anexos\` nem `*.db`.
- **`INSTALAR.bat`** chama `Ferramentas.exe instalar`. O comando fica fora do menu, porque só faz sentido
  a partir do pendrive.
- **Instalação nova:** copia tudo para `C:\ConsultorioDigital`, gera uma chave nova e cria o `.env`
  (`producao`) e o atalho.
  - A chave tem 32 caracteres de 0-9 e a-f (128 bits), sem letras que se confundem no papel, e aparece
    em grupos de 4.
  - **A chave precisa ser digitada de volta lendo do papel.** Se não conferir, aparece de novo. O `.env`
    só é gravado depois que confere.
- **Atualização** (já existe `.env`): troca só `Consultorio.exe`, `Ferramentas.exe` e `_internal\`.
  Não mexe no `.env`, no banco, nos backups nem nos modelos.
- **O instalador recusa:**
  - com o sistema aberto: pede para fechar pelo botão;
  - um banco sem `.env`: uma chave nova não abriria esse banco, então pede o `.env` com a chave do kit;
  - rodar dentro da própria pasta instalada.
- **`COPIAR-MODELO-IA.bat`** copia o modelo do Ollama do pendrive com o `robocopy`, sem baixar 3,2 GB.

## Consequências

- No notebook dela, a etapa "Sistema" vira: Visual C++, `INSTALAR.bat` e o atalho.
- O instalador ainda não tem assinatura digital. O Windows pode avisar "aplicativo não reconhecido".
- A conferência pelo papel testa só a anotação da chave. O teste completo do kit de emergência
  (abrir um backup usando só o papel) continua obrigatório.
- O pendrive leva o modelo do ditado e o da IA, mas nenhum dado de paciente.
