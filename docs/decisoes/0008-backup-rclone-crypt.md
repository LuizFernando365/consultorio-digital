# 0008 — Backup diário criptografado no Google Drive (rclone crypt)

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
Fase 2 do CLAUDE.md: backup diário automático no Google Drive da usuária com rclone (camada `crypt`),
criptografado antes de sair do computador, por tarefa agendada do Windows, com aviso na tela se
o último backup tiver mais de 2 dias. Até aqui os prontuários só existiam no notebook: roubo, defeito
ou disco corrompido perderiam tudo.

## Decisões
- **Cópia consistente com `sqlcipher_export`** (dentro de uma transação), em vez de copiar o arquivo,
  que pode estar sendo gravado. A cópia continua criptografada com a mesma chave do banco.
- **Toda cópia é conferida antes de sair:** abre com a chave e passa no `PRAGMA integrity_check`.
  A cópia só ganha o nome final `.db` depois disso. Antes, é `.parcial`.
- **Dupla criptografia no Drive:** o arquivo já é SQLCipher, e o rclone `crypt` criptografa de novo,
  **inclusive o nome**. O Google só vê nomes embaralhados e conteúdo ilegível.
- **Retenção:**
  - 7 cópias locais em `backups/` (fora do git): servem mesmo sem internet.
  - 30 dias no Drive: o rclone apaga as mais antigas a cada execução.
- **Resultado registrado no banco** (tabela `registrobackup`). A falha guarda só o motivo técnico
  (ex.: "o envio falhou: …"), nunca dado de paciente.
- **"Só cópia local" não conta como backup:** sem destino na nuvem, a execução fica como falha e
  o aviso continua. Cópia no mesmo computador não protege de roubo ou defeito.
- **Aviso compacto no cabeçalho** ("Backup atrasado · N dias" ou "Sem backup"), carregado pelo HTMX
  em todas as telas. O texto completo aparece ao passar o mouse e para leitores de tela.
  Uma faixa maior roubava altura do painel e espremia o gráfico.
- **Tarefa agendada** (`scripts/agendar_backup.py`, sem administrador):
  - roda todo dia às 12:30;
  - `StartWhenAvailable`: se o notebook estava desligado no horário, roda quando ligar;
  - usa `pythonw.exe`, sem janela preta;
  - funciona na bateria, com limite de 1 hora.
- **Restauração tem script de conferência** (`scripts/verificar_backup.py`) e passo a passo em
  `docs/backup.md`. Backup que nunca foi restaurado não é backup confiável.

## Segredos (o "kit de emergência")
Restaurar exige **três segredos**: a chave do banco (`CONSULTORIO_CHAVE_DB`), a senha do crypt e o
salt do crypt. Mais o acesso à conta Google. Sem qualquer um deles, o backup é inútil.
Devem ficar anotados **fora do computador** (papel em local seguro). Ver `docs/backup.md`.

O `rclone.conf` guarda a senha do crypt apenas "ofuscada" (não criptografada), protegida pela conta
do Windows. É o mesmo nível de proteção do `.env` com a chave do banco. Criptografar o `rclone.conf`
exigiria digitar uma senha a cada backup e impediria a execução automática.

## Testes
- O rclone falso cobre os comandos, as falhas e a limpeza.
- Um teste com o **rclone de verdade** usa um remoto `crypt` sobre uma pasta temporária, no papel
  do Drive. Ele confere que o nome e o conteúdo chegam embaralhados e que baixar pelo crypt devolve
  a cópia idêntica, que abre com a chave.

## Consequências
- Um anexo apagado (ADR 0007) ainda existe nos backups por até 30 dias no Drive e 7 cópias locais.
- No empacotamento (PyInstaller), a tarefa agendada vai apontar para o executável, e não para o
  `pythonw.exe`. O rclone precisa ir junto ou ser instalado pelo instalador.
