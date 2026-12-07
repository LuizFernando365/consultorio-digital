# Checklist de instalação no notebook da terapeuta

A instalação **só está concluída** quando todos os itens estiverem marcados.
Os itens ⚠️ são obrigatórios: sem eles, um defeito ou roubo do notebook perde todos os prontuários.

## ⚠️ Segurança do notebook (antes de qualquer dado real)
Prontuário é dado sensível de saúde (LGPD). Se o notebook for roubado ou usado por outra pessoa,
estes itens impedem que alguém leia os arquivos. Faça tudo **antes** de cadastrar o primeiro paciente real.

- [ ] ⚠️ **Windows recebendo atualizações de segurança.** Aperte `Windows + R`, digite `winver` e Enter.
  - Windows 11: basta deixar o Windows Update ligado.
  - Windows 10: precisa ser a versão **22H2** e estar **inscrito no ESU**, o suporte estendido gratuito.
    Para inscrever: Configurações → Atualização e segurança → Windows Update → "Inscrever-se agora".
    O ESU cobre até **12/10/2027**. Antes dessa data, é preciso passar para o Windows 11 (o app
    "Verificação de Integridade do PC" diz se o notebook aceita) ou trocar de computador.
- [ ] ⚠️ **Disco criptografado.** Sem isso, quem tirar o disco do notebook lê tudo o que está nele.
  - Windows **Home**: Configurações → Privacidade e segurança (no Windows 10: Atualização e segurança)
    → **Criptografia do dispositivo** → Ativar.
  - Windows **Pro**: Painel de Controle → **Criptografia de Unidade de Disco BitLocker** → Ativar.
  - Se nenhuma das duas aparecer, o notebook não tem o chip necessário. A alternativa é o VeraCrypt,
    que é mais trabalhoso: decidir junto antes de seguir.
  - Para conferir, abra o PowerShell **como administrador** e rode `manage-bde -status C:`. O esperado
    é "Proteção Ativada" (ou "Protection On").
- [ ] ⚠️ **Chave de recuperação do disco guardada.** Se o notebook der defeito, sem essa chave o disco
  não abre. Ela fica salva na conta Microsoft dela (https://account.microsoft.com/devices/recoverykey).
  Anote também em papel e guarde **junto do kit de emergência** (seção abaixo).
- [ ] ⚠️ **Usuário do Windows só dela, com senha ou PIN.** Ninguém mais usa esse usuário. Se outra
  pessoa da casa usa o notebook, crie uma conta separada para ela, **sem** permissão de administrador.
- [ ] ⚠️ **Tela bloqueia sozinha.** Configurações → Contas → Opções de entrada → exigir entrada ao voltar
  da suspensão. Em Sistema → Energia, deixe a tela desligar em até 10 minutos.
- [ ] **Segurança do Windows** (antivírus) ligada e sem alertas.
- [ ] **A pasta do sistema fica fora do OneDrive e do Google Drive.** As pastas Documentos e Área de
  Trabalho costumam estar sincronizadas com o OneDrive. O banco aberto numa pasta sincronizada pode
  corromper, e a cópia segura já é feita pelo backup (seção abaixo). Instale, por exemplo, em
  `C:\ConsultorioDigital`.

## Sistema
Tudo vem no pendrive montado por `scripts/montar_pendrive.py`, na pasta `ConsultorioDigital-Instalacao`
(ADR 0015 e 0016). Não precisa de Python nem de internet para esta parte. O `LEIA-ME.txt` do pendrive
tem a mesma ordem.

- [ ] `instaladores\vc_redist.x64.exe` instalado (motor do ditado, ADR 0006)
- [ ] ⚠️ Papel do kit de emergência **na mão** antes do próximo passo
- [ ] `INSTALAR.bat` → "s". Ele copia o sistema e o modelo do ditado para `C:\ConsultorioDigital` (fora
      do OneDrive) e mostra a **chave do banco**. Anote no papel e digite de volta **lendo do papel**:
      só assim o instalador grava o `.env` (com `producao`) e cria o atalho **Consultório Digital**
- [ ] Se o Windows avisar "aplicativo não reconhecido" (o `.exe` não tem assinatura digital):
      "Mais informações" → "Executar assim mesmo"
- [ ] Dois cliques no atalho abrem o navegador na tela de primeiro acesso. Se a Segurança do Windows
      bloquear o `.exe` (ele não tem assinatura digital), liberar a pasta `C:\ConsultorioDigital`
- [ ] Clicar no atalho de novo com o sistema aberto só abre outra aba (não dá erro)
- [ ] Mostrar a ela o botão **Fechar o sistema** (ícone de desligar, no pé do menu). Depois de fechar,
      o atalho abre de novo
- [ ] Fechar pelo botão e reabrir pelo atalho: tudo continua lá
- [ ] Para atualizar no futuro: fechar pelo botão e rodar o `INSTALAR.bat` de um pendrive novo. Ele troca só
      o programa (prontuários, chave, backups e modelos ficam)
- [ ] Reiniciar o notebook e abrir pelo atalho: tudo continua lá
- [ ] Botão "Ditar" testado com o microfone dela
- [ ] Ollama instalado (`instaladores\OllamaSetup.exe`) e o modelo copiado com `COPIAR-MODELO-IA.bat`.
      `ollama list` mostra `gemma3:4b`, e a área "Preparação da sessão" mostra o botão **Preparar agora**
      (detalhes em [preparo.md](preparo.md))
- [ ] Primeiro acesso feito **pela terapeuta**: ela mesma cria a senha

## ⚠️ Backup no Google Drive (passo a passo em [backup.md](backup.md))
- [ ] ⚠️ **Google Drive conectado** com a conta dela (remotos `gdrive` e `consultorio-crypt`)
- [ ] ⚠️ `Ferramentas.exe` → "Fazer um backup agora" respondeu "Backup feito", e a pasta
      `ConsultorioBackup` aparece no Drive
- [ ] ⚠️ `Ferramentas.exe` → "Agendar o backup diário" e a tarefa aparece no Agendador de Tarefas,
      chamando `Consultorio.exe --backup`
- [ ] ⚠️ O aviso "Sem backup" sumiu do cabeçalho do sistema

## ⚠️ Kit de emergência funcionando
Não basta anotar: é preciso **provar que o que está no papel abre o backup**, usando só o papel.

- [ ] ⚠️ Os três segredos estão anotados em papel e guardados fora do notebook:
      chave do banco (`CONSULTORIO_CHAVE_DB`), senha do crypt e salt do crypt.
      Junto deles, a chave de recuperação do disco (seção "Segurança do notebook").
- [ ] ⚠️ **Teste do papel:** criar um remoto de teste digitando as senhas **lidas do papel**:
  ```powershell
  rclone config create teste-kit crypt remote=gdrive:ConsultorioBackup password=<SENHA DO PAPEL> password2=<SALT DO PAPEL> --obscure
  rclone ls teste-kit:
  ```
  O esperado é ver os nomes legíveis (`consultorio-AAAA-MM-DD_HHMMSS.db`). Nomes embaralhados ou
  erro querem dizer que o papel está errado: anote de novo.
- [ ] ⚠️ **Teste da chave do papel:** baixar uma cópia e abri-la com a chave **digitada do papel**:
  ```powershell
  cd C:\ConsultorioDigital
  rclone copy teste-kit:<arquivo>.db backups\teste-kit\
  $env:CONSULTORIO_CHAVE_DB = "<CHAVE DO PAPEL>"
  .\Ferramentas.exe verificar-backup backups\teste-kit\<arquivo>.db
  ```
  A chave digitada nessa janela vale mais que a do `.env`: o teste usa mesmo a do papel.
  O esperado é `Cópia OK: …`.
- [ ] Limpar o teste: `rclone config delete teste-kit`, apagar `backups\teste-kit\` e fechar o PowerShell
      (a chave digitada fica só naquela janela).
- [ ] A terapeuta sabe onde o kit está guardado e que, sem ele, o backup não abre.

## Depois da instalação
- [ ] Combinar um teste de restauração a cada poucos meses (seção "Restaurar um backup" em [backup.md](backup.md)).
