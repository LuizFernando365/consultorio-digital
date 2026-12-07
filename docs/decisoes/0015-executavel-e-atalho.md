# ADR 0015 — Executável com PyInstaller e atalho de um clique

Data: 2026-12-07
Status: aceita

## Contexto

O último item antes do piloto (ADR 0013) é abrir o sistema sem terminal. A terapeuta não vai digitar
`uvicorn` nem instalar Python. O CLAUDE.md já indicava o PyInstaller, e os ADRs 0005, 0006, 0008 e 0009
anotaram o que precisaria ir junto: os scripts de manutenção, as DLLs do motor do ditado, a tarefa
agendada do backup, o `alembic.ini` e as migrações.

## Decisão

- **PyInstaller em modo pasta (onedir)**, não arquivo único. O arquivo único se descompacta numa pasta
  temporária a cada abertura (centenas de MB por causa do Whisper), o que deixaria a abertura lenta.
- **Dois executáveis na mesma pasta `ConsultorioDigital\`**, que dividem as bibliotecas:
  - `Consultorio.exe`, **sem janela**: se o sistema já está no ar, só abre o navegador. Se não está, liga o
    servidor em `127.0.0.1:8000` e abre o navegador quando ele responder. Com `--backup`, faz o backup
    (é o que a tarefa agendada chama).
  - `Ferramentas.exe`, **com janela de texto** e menu: criar o atalho, fazer, agendar e conferir backup,
    redefinir a senha, baixar o modelo do ditado. A redefinição de senha pede a chave digitada, e isso
    precisa de uma janela de texto.
- **Pastas:** dados (`.env`, `dados\`, `modelos\`, `backups\`, `logs\`) ficam **ao lado do .exe**; telas,
  estilos e migrações ficam dentro do pacote (`_internal\`). `config.RAIZ` e `config.RECURSOS` separam os
  dois. No desenvolvimento, as duas são a pasta do projeto.
- **Atalho** criado pelo próprio Windows (PowerShell e `WScript.Shell`), na área de trabalho, mesmo se ela
  estiver no OneDrive. Nenhuma biblioteca nova. O ícone é o símbolo da marca em fundo petróleo
  (`empacotamento\icone.ico`).
- **Sem janela, os avisos vão para `logs\sistema.log`** (recomeça ao passar de 1 MB). O registro de
  cada endereço visitado (access log) fica **desligado**: uma busca põe o nome do paciente no endereço.
- **Erros que ela precisa ver** (porta ocupada por outro programa, sistema que não abriu) aparecem numa
  caixa de mensagem do Windows.
- O servidor só escuta em `127.0.0.1`: outro computador da rede não consegue abrir.

## Consequências

- Para fechar o sistema, por enquanto, basta desligar ou reiniciar o notebook. Atualizar a versão exige
  que ele esteja fechado: na atualização, reiniciar antes de trocar a pasta.
- O Visual C++ Redistributable continua necessário no notebook dela (ADR 0006).
- O executável é gerado no Windows 11 de desenvolvimento e precisa ser testado **no notebook dela**
  (Windows 10) antes do piloto.
- O antivírus pode estranhar um `.exe` novo, sem assinatura digital. Se bloquear, liberar a pasta na
  Segurança do Windows.
