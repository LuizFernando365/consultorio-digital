# Backup — como configurar no notebook do consultório

Faça isto **uma vez**, no notebook onde o sistema vai rodar, com a terapeuta presente: o passo 2
pede o login na conta Google dela. Leva uns 15 minutos.

Decisões e motivos: [ADR 0008](decisoes/0008-backup-rclone-crypt.md).

**Faz parte da instalação obrigatória:** marque os itens em [instalacao.md](instalacao.md), incluindo o teste do kit de emergência.

---

## 1. Instalar o rclone

Num PowerShell:

```powershell
winget install --id Rclone.Rclone --exact
```

Feche e abra o PowerShell de novo, e confira com `rclone version`.

## 2. Ligar o rclone ao Google Drive

```powershell
rclone config
```

Responda assim:

| Pergunta | Resposta |
|---|---|
| `n/s/q>` | `n` (novo remoto) |
| `name>` | `gdrive` |
| `Storage>` | `drive` (Google Drive) |
| `client_id>` / `client_secret>` | Enter (em branco) |
| `scope>` | `drive.file`: o rclone só enxerga os arquivos que ele mesmo criou |
| `service_account_file>` | Enter |
| `Edit advanced config?` | `n` |
| `Use web browser to automatically authenticate?` | `y`: abre o navegador. **A terapeuta entra na conta Google dela** e autoriza |
| `Configure this as a Shared Drive?` | `n` |
| `Keep this remote?` | `y` |

## 3. Criar a camada de criptografia (crypt)

Ainda no `rclone config`:

| Pergunta | Resposta |
|---|---|
| `n/s/q>` | `n` |
| `name>` | `consultorio-crypt` (o sistema procura este nome) |
| `Storage>` | `crypt` |
| `remote>` | `gdrive:ConsultorioBackup` |
| `filename_encryption>` | `standard` (embaralha os nomes) |
| `directory_name_encryption>` | `true` |
| `Password or pass phrase for encryption` | `g` (gerar), tamanho `1024`, e **anote a senha mostrada** |
| `Password or pass phrase for salt` | `g`, `1024`, e **anote também** |
| `Edit advanced config?` | `n` |
| `Keep this remote?` | `y`, depois `q` para sair |

## 4. Montar o kit de emergência (obrigatório)

Para restaurar o backup em outro computador, são necessários os **três segredos abaixo**.
Sem qualquer um deles, os arquivos no Drive **não abrem nunca mais**.

1. A chave do banco: linha `CONSULTORIO_CHAVE_DB` do arquivo `.env`
2. A senha do crypt (passo 3)
3. O salt do crypt (passo 3)

Anote os três **em papel** e guarde num lugar seguro, fora do notebook (um envelope lacrado,
um cofre). Não guarde em foto do celular nem em e-mail. Também é preciso saber entrar na conta Google.

## 5. Testar o backup

**No computador de desenvolvimento** (pasta do projeto):

```powershell
.venv\Scripts\python -m scripts.backup
```

**No notebook dela, com o executável** (ADR 0015):

```powershell
.\Ferramentas.exe fazer-backup
```

O esperado é `Backup feito: consultorio-AAAA-MM-DD_HHMMSS.db`. No Google Drive vai aparecer a pasta
`ConsultorioBackup` com um arquivo de nome embaralhado. Isso é o certo.
Na tela do sistema, o aviso "Sem backup" some.

## 6. Agendar o backup diário

```powershell
.venv\Scripts\python -m scripts.agendar_backup
```

No executável: `Ferramentas.exe` → "Agendar o backup diário". A tarefa chama `Consultorio.exe --backup`.

Isso cria a tarefa "Consultorio Digital - Backup", que roda todo dia às 12:30. Se o notebook
estiver desligado nesse horário, ela roda quando ligar. Para outro horário, use `--hora 18:00`.
A tarefa aparece no "Agendador de Tarefas" do Windows.

Se o backup falhar por mais de 2 dias, o sistema mostra "Backup atrasado" no alto da tela.

---

## Restaurar um backup

Faça um **teste de restauração a cada poucos meses**: é a única forma de ter certeza de que o backup serve.

1. Ver as cópias no Drive (o rclone mostra os nomes já decifrados):
   ```powershell
   rclone ls consultorio-crypt:
   ```
2. Baixar uma cópia:
   ```powershell
   rclone copy consultorio-crypt:consultorio-2026-12-07_123000.db backups\restaurar\
   ```
3. Conferir se ela abre:
   ```powershell
   .venv\Scripts\python -m scripts.verificar_backup backups\restaurar\consultorio-2026-12-07_123000.db
   ```
   No executável: `.\Ferramentas.exe verificar-backup backups\restaurar\<arquivo>.db`.
   O esperado é `Cópia OK: N pacientes, N sessões, N anexos.`
4. **Só se for restaurar de verdade:** feche o sistema, renomeie `dados\consultorio.db` para
   `dados\consultorio-antigo.db`, copie o arquivo baixado para `dados\consultorio.db` e abra o
   sistema de novo.

### Num computador novo (notebook perdido ou quebrado)
1. Instale o sistema e crie o `.env` com a **mesma** `CONSULTORIO_CHAVE_DB` do kit de emergência.
2. Instale o rclone e refaça os passos 2 e 3, digitando as senhas do kit em vez de gerar novas
   (responda `y` em "type in my own password").
3. Siga "Restaurar um backup" acima.
