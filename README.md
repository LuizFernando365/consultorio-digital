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
