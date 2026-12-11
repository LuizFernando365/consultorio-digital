# Consultório Digital

**Versão 1.0.0** · [O que mudou em cada versão](CHANGELOG.md)

Prontuário local para uma terapeuta. Roda no notebook dela e é usado pelo navegador, em `localhost`.
Nenhum dado de paciente sai do computador: o banco é criptografado, e o ditado e a IA rodam localmente.
Regras e escopo em [CLAUDE.md](CLAUDE.md).

## O que o sistema faz

- Cadastro de pacientes, com CPF, endereço e status ativo, alta ou arquivo. Ninguém é apagado.
- Registro de sessões, inclusive de datas antigas, para migrar as fichas do papel.
- Ditado: a terapeuta fala e o texto aparece no campo da sessão.
- Correção de sessão como nova entrada. O texto original nunca muda.
- Anexos (PDF, JPG, PNG) por paciente ou por sessão.
- Valor e pagamento por sessão, ganhos do mês e relatório mensal.
- Financeiro: contas, salário, despesas fixas e variáveis, e saldo do mês.
- Preparação da sessão com IA local: resumo, pontos para retomar e sugestões.
- Login com senha, bloqueio por inatividade e log de acesso.
- Backup diário criptografado no Google Drive.
- Executável para Windows e instalador pelo pendrive.

## Tecnologias

| Parte | Tecnologia |
| --- | --- |
| Linguagem | Python 3.12 |
| Servidor web | FastAPI + Uvicorn |
| Telas | Jinja2 + HTMX + Pico CSS |
| Banco | SQLite criptografado (SQLCipher), SQLModel e migrações com Alembic |
| Ditado | faster-whisper (modelo `small`, português) |
| IA local | Ollama + `gemma3:4b` |
| Senha | Argon2id (`argon2-cffi`) |
| Backup | rclone com a camada `crypt` |
| Testes | pytest + Faker pt_BR |
| Empacotamento | PyInstaller |

## Pré-requisitos

- Windows 10 ou 11.
- Python 3.12, para desenvolvimento. O executável não precisa de Python.
- Microsoft Visual C++ Redistributable 2015–2022 (x64), para o ditado.
- Opcional: [Ollama](https://ollama.com) com o modelo `gemma3:4b`, para a preparação da sessão.
- Opcional: [rclone](https://rclone.org), para o backup no Google Drive.

## Como rodar (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.exemplo .env          # e troque a chave
.venv\Scripts\python -m scripts.seed   # cria o banco com dados FICTÍCIOS
.venv\Scripts\python -m pytest         # roda os testes
.venv\Scripts\uvicorn app.main:app   # abre em http://localhost:8000
```

Para abrir como a terapeuta vai abrir, sem terminal: `.venv\Scripts\python -m app.ferramentas criar-atalho`
cria o atalho "Consultório Digital" na área de trabalho.

## Executável (para o notebook da terapeuta)

```powershell
.venv\Scripts\python -m PyInstaller empacotamento\consultorio.spec --noconfirm
```

Gera `dist\ConsultorioDigital\` (cerca de 300 MB), que funciona sem Python instalado (ADR 0015):

- `Consultorio.exe` abre o sistema sem janela e abre o navegador. Se já estiver aberto, só abre o navegador.
  Para fechar sem desligar o computador: botão "Fechar o sistema", no pé do menu.
- `Ferramentas.exe` tem um menu: criar o atalho, fazer, agendar e conferir backup, redefinir a senha
  e baixar o modelo do ditado.
- `.env`, `dados\`, `modelos\`, `backups\` e `logs\` ficam ao lado dos dois `.exe`.

Para levar ao notebook dela, monte um pendrive (ADR 0016):

```powershell
.venv\Scripts\python -m scripts.montar_pendrive E:\ --instaladores <pasta com vc_redist e OllamaSetup> --modelo-ia
```

Lá, o `INSTALAR.bat` instala (ou atualiza) em `C:\ConsultorioDigital`, cria a chave conferindo o papel e
cria o atalho. Passo a passo da instalação em [docs/instalacao.md](docs/instalacao.md).

## Senha

No primeiro acesso o sistema pede um nome e uma senha (mínimo 8 caracteres).
Depois disso, toda tela exige essa senha, e o sistema fecha sozinho após
15 minutos sem uso (ajustável em `CONSULTORIO_MINUTOS_INATIVIDADE`).

**Esqueceu a senha?** Com o sistema fechado, rode no computador do consultório:

```powershell
.venv\Scripts\python -m scripts.redefinir_senha
```

No executável, é a opção "Redefinir a senha" do `Ferramentas.exe`.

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
Também dá para anexar fotos ou PDF da ficha do papel direto na tela "Nova sessão".

## Valor, pagamento e relatório mensal

Cada sessão pode ter valor e nasce "pendente". Ela só entra nos ganhos do painel quando é marcada
como paga. O relatório mensal mostra, por paciente, as sessões do mês e quanto foi pago, e pode ser
impresso ou salvo em PDF (ADR 0010).

## Financeiro

Em "Minhas contas" cada conta bancária recebe uma entrada automática:
- o faturamento do sistema;
- uma transferência fixa de outra conta, como salário ou pró-labore;
- nenhuma.

Em qualquer conta também se lançam, à mão, despesas e entradas avulsas. A tela "Financeiro" mostra,
conta por conta, as entradas, as transferências, as despesas e o saldo, que muda enquanto ela digita.
Cada mês começa com os lançamentos fixos do mês anterior. A tela também imprime ou salva em PDF (ADR 0018).
Serve para qualquer profissional ou empresa, não só para o consultório.

## Correção de sessão

O texto de uma sessão nunca muda. Na ficha, "Fazer correção" cria uma nova entrada, com a data em que
foi feita, que aparece logo abaixo da original. A correção não conta como sessão nem soma valor (ADR 0012).

## Preparação da sessão com IA local

Em "Nova sessão", acima da observação, aparece um resumo das últimas sessões, os pontos para retomar
e sugestões de foco. Quem gera é um modelo de IA que roda no próprio computador (Ollama + `gemma3:4b`):
nenhum texto de paciente sai dele. Depois de cada sessão salva, uma nova preparação é gerada. É um apoio:
a terapeuta sempre confere. Instalação em [docs/preparo.md](docs/preparo.md) (ADR 0011).

## Backup (Fase 2)

Backup diário criptografado no Google Drive com rclone `crypt`. A configuração inicial
(conta Google, senhas e kit de emergência) está em [docs/backup.md](docs/backup.md).

```powershell
.venv\Scripts\python -m scripts.backup            # faz um backup agora
.venv\Scripts\python -m scripts.agendar_backup    # agenda todo dia às 12:30
.venv\Scripts\python -m scripts.verificar_backup backups\<arquivo>.db   # confere uma cópia
```

A tela mostra "Backup atrasado" se o último backup tiver mais de 2 dias.

## Instalação no notebook da terapeuta

Checklist completo, com a segurança do notebook e o kit de emergência:
[docs/instalacao.md](docs/instalacao.md). A instalação só está concluída com todos os itens marcados.

## Licença

Todos os direitos reservados. O código está público só para consulta (veja [LICENSE](LICENSE)).
