# Checklist de instalação no notebook da terapeuta

A instalação **só está concluída** quando todos os itens estiverem marcados.
Os itens ⚠️ são obrigatórios: sem eles, um defeito ou roubo do notebook perde todos os prontuários.

## Sistema
- [ ] Microsoft Visual C++ Redistributable instalado (motor do ditado, ADR 0006)
- [ ] Sistema instalado e `.env` criado com uma `CONSULTORIO_CHAVE_DB` nova e forte (nunca a do desenvolvimento)
- [ ] Modelo do ditado em `modelos/whisper-small` e botão "Ditar" testado com o microfone dela
- [ ] Primeiro acesso feito **pela terapeuta**: ela mesma cria a senha

## ⚠️ Backup no Google Drive (passo a passo em [backup.md](backup.md))
- [ ] ⚠️ **Google Drive conectado** com a conta dela (remotos `gdrive` e `consultorio-crypt`)
- [ ] ⚠️ `python -m scripts.backup` respondeu "Backup feito", e a pasta `ConsultorioBackup` aparece no Drive
- [ ] ⚠️ Tarefa agendada criada (`python -m scripts.agendar_backup`) e visível no Agendador de Tarefas
- [ ] ⚠️ O aviso "Sem backup" sumiu do cabeçalho do sistema

## ⚠️ Kit de emergência funcionando
Não basta anotar: é preciso **provar que o que está no papel abre o backup**, usando só o papel.

- [ ] ⚠️ Os três segredos estão anotados em papel e guardados fora do notebook:
      chave do banco (`CONSULTORIO_CHAVE_DB`), senha do crypt e salt do crypt.
- [ ] ⚠️ **Teste do papel:** criar um remoto de teste digitando as senhas **lidas do papel**:
  ```powershell
  rclone config create teste-kit crypt remote=gdrive:ConsultorioBackup password=<SENHA DO PAPEL> password2=<SALT DO PAPEL> --obscure
  rclone ls teste-kit:
  ```
  O esperado é ver os nomes legíveis (`consultorio-AAAA-MM-DD_HHMMSS.db`). Nomes embaralhados ou
  erro querem dizer que o papel está errado: anote de novo.
- [ ] ⚠️ **Teste da chave do papel:** baixar uma cópia e abri-la com a chave **digitada do papel**:
  ```powershell
  rclone copy teste-kit:<arquivo>.db backups\teste-kit\
  $env:CONSULTORIO_CHAVE_DB = "<CHAVE DO PAPEL>"
  .venv\Scripts\python -m scripts.verificar_backup backups\teste-kit\<arquivo>.db
  ```
  O esperado é `Cópia OK: …`.
- [ ] Limpar o teste: `rclone config delete teste-kit`, apagar `backups\teste-kit\` e fechar o PowerShell
      (a chave digitada fica só naquela janela).
- [ ] A terapeuta sabe onde o kit está guardado e que, sem ele, o backup não abre.

## Depois da instalação
- [ ] Combinar um teste de restauração a cada poucos meses (seção "Restaurar um backup" em [backup.md](backup.md)).
