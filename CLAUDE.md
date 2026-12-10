# Consultório Digital

Sistema local de prontuário para uma terapeuta. Roda no notebook dela, acessado pelo navegador em `localhost`. Projeto real e também portfólio de carreira em IA.

Documento completo do projeto: https://claude.ai/artifact/KPET63p6skxDnYumRkCvTR

## Regras inegociáveis

- **Nunca usar dados reais de pacientes** neste repositório. Desenvolvimento e testes só com dados fictícios gerados por `scripts/seed.py` (Faker pt_BR).
- **Nunca commitar** banco de dados (`*.db`, `*.sqlite`), pasta `anexos/`, `backups/`, áudios ou `.env`. Respeitar o `.gitignore`.
- **Nenhum dado de paciente vai para API de IA na nuvem.** Transcrição (Whisper) e resumo (LLM) rodam localmente.
- Áudio do ditado é apagado assim que o texto da sessão é salvo.
- Texto de sessão nunca é apagado nem sobrescrito: correção vira nova entrada com data.
- Paciente inativo não é apagado, só muda de status.

## Stack

- Python 3.12, ambiente virtual em `.venv`
- FastAPI + Jinja2 + HTMX + Pico CSS (sem framework pesado de frontend)
- SQLite criptografado (SQLCipher), SQLModel + Alembic para migrações
- faster-whisper (modelo `small`, português) para ditado
- pytest para testes
- Empacotamento final com PyInstaller para Windows 10 (notebook da usuária, 12 GB RAM)
- Ambiente de desenvolvimento: Windows 11 Home

## Requisitos v1

1. Cadastro de pacientes: nome, nascimento, contato, responsável (se menor), data de início, status (ativo / alta / arquivo).
2. Nova sessão: paciente, data (aceita datas passadas, meses ou anos atrás), observação (texto longo).
3. Ditado: botão gravar no navegador → servidor local transcreve com Whisper → texto aparece no campo Observação → usuária revisa e salva.
4. Cada sessão guarda **data da sessão** e **data do registro** separadas, e a origem ("atendimento" ou "migrado do papel").
5. Anexos opcionais (PDF, JPG, PNG) por sessão ou por paciente.
6. Lista de sessões do paciente em ordem de data.
7. Login com senha (Argon2 ou bcrypt), bloqueio por inatividade.
8. Log de acesso simples.

Fora do v1: resumo do perfil com LLM local (Ollama), busca por tema, agenda.

## Backup (Fase 2)

Backup diário automático no Google Drive da usuária com rclone (camada `crypt`), criptografado antes de sair do computador. Tarefa agendada do Windows. Aviso na tela se o último backup tiver mais de 2 dias.

**Na instalação no notebook dela é obrigatório:** conectar o Google Drive e deixar o kit de emergência funcionando (os três segredos anotados em papel **e testados**: abrir o backup usando só o papel). A instalação não está concluída sem isso. Checklist: `docs/instalacao.md`.

## Forma de trabalhar

- Usuário é iniciante e quer aprender: explicar em português, de forma curta, o que cada passo faz e por quê.
- Commits pequenos com mensagem clara em português.
- Desenvolvimento na branch `dev`; a `main` só recebe versões fechadas, com tag `vX.Y.Z` e registro no `CHANGELOG.md` (ADR 0017).
- Escrever teste para cada funcionalidade.
- Registrar decisões importantes em `docs/decisoes/` (formato ADR) e um diário curto por sessão de trabalho em `docs/diario/AAAA-MM-DD.md`.
- Antes de instalar biblioteca nova, explicar para que serve.
