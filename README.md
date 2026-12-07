# Consultório Digital

Prontuário local para terapeuta. Veja [CLAUDE.md](CLAUDE.md) para regras e escopo.

## Como rodar (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.exemplo .env          # e troque a chave
.venv\Scripts\python -m scripts.seed   # cria o banco com dados FICTÍCIOS
.venv\Scripts\python -m pytest         # roda os testes
.venv\Scripts\uvicorn app.main:app   # abre em http://localhost:8000
```

No primeiro acesso o sistema pede um nome e uma senha (mínimo 8 caracteres).
Depois disso, toda tela exige essa senha, e o sistema fecha sozinho após
15 minutos sem uso (ajustável em `CONSULTORIO_MINUTOS_INATIVIDADE`).

**Esqueceu a senha?** Com o sistema fechado, rode no computador do consultório:

```powershell
.venv\Scripts\python -m scripts.redefinir_senha
```

Os prontuários não são afetados, e a redefinição fica registrada no log de acesso
(ícone de escudo no menu).

## Ditado (Whisper local)

```powershell
.venv\Scripts\python -m scripts.baixar_modelo_ditado   # uma vez só, ~480 MB
```

No Windows, o motor do ditado precisa do **Microsoft Visual C++ Redistributable 2015–2022 (x64)**.
O áudio não é gravado em disco e não sai do computador (ADR 0006).

## Anexos

Na ficha do paciente: PDF, JPG ou PNG de até 15 MB, ligados ao paciente ou a uma sessão.
Os arquivos ficam dentro do banco criptografado (ADR 0007).

## Backup (Fase 2)

Backup diário criptografado no Google Drive com rclone `crypt`. A configuração inicial
(conta Google, senhas e kit de emergência) está em [docs/backup.md](docs/backup.md).

```powershell
.venv\Scripts\python -m scripts.backup            # faz um backup agora
.venv\Scripts\python -m scripts.agendar_backup    # agenda todo dia às 12:30
.venv\Scripts\python -m scripts.verificar_backup backups\<arquivo>.db   # confere uma cópia
```

A tela mostra "Backup atrasado" se o último backup tiver mais de 2 dias.
