# Changelog

Todas as mudanças importantes deste projeto ficam registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e as versões seguem o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [1.1.1] - 2026-12-11

### Corrigido

- O pendrive de instalação não levava a lista de cidades (pasta `app/dados`): o sistema não abriria.
- A atualização pelo `INSTALAR.bat` travava em pastas marcadas como somente leitura (o OneDrive marca assim).

## [1.1.0] - 2026-12-11

Endereço completo com CPF e a nova seção Financeiro.

### Adicionado

- CPF e endereço do paciente em campos separados (CEP, rua, número, complemento, bairro, cidade e estado),
  todos opcionais. Estado e cidade são listas (municípios do IBGE, filtrados pelo estado); o bairro sugere os já usados (ADR 0019).
- Financeiro (ADR 0018): contas cadastradas pela usuária, faturamento do sistema, transferência fixa entre
  contas (ex.: salário, pró-labore), despesas e entradas fixas ou variáveis com pop-up, saldo calculado na hora,
  virada do mês que traz só os lançamentos fixos e relatório para imprimir ou salvar em PDF.

## [1.0.0] - 2026-12-10

Primeira versão estável, com todo o escopo do v1 pronto para o piloto.

### Adicionado

- Cadastro de pacientes com nome, nascimento, contato, responsável (se menor), data de início e status
  (ativo, alta ou arquivo). Paciente inativo muda de status e nunca é apagado.
- Nova sessão com data da sessão (aceita datas passadas) separada da data do registro, e origem
  "atendimento" ou "migrado do papel".
- Lista de sessões do paciente em ordem de data, na ficha.
- Correção de sessão como nova entrada com data; o texto original nunca muda (ADR 0012).
- Ditado com Whisper local (`faster-whisper`, modelo `small`, português). O áudio fica só na memória
  e não sai do computador (ADR 0006).
- Anexos PDF, JPG e PNG de até 15 MB, por paciente ou por sessão, guardados dentro do banco
  criptografado (ADR 0007).
- Valor e pagamento por sessão, ganhos do mês no painel e relatório mensal para imprimir ou salvar em
  PDF (ADR 0010).
- Preparação da sessão com IA local (Ollama + `gemma3:4b`): resumo das últimas sessões, pontos para
  retomar e sugestões de foco. Nenhum texto sai do computador (ADR 0011).
- Login com senha (Argon2id), bloqueio após 15 minutos sem uso e redefinição de senha pelo
  computador do consultório (ADR 0004 e 0005).
- Log de acesso: entradas, saídas, senhas erradas, bloqueios e redefinições.
- Banco SQLite criptografado com SQLCipher, criado e atualizado sozinho ao abrir, com cópia de segurança
  antes de cada atualização (ADR 0001 e 0009).
- Backup diário criptografado no Google Drive com rclone `crypt`, tarefa agendada do Windows e aviso
  "Backup atrasado" após 2 dias (ADR 0008).
- Executável para Windows com PyInstaller, atalho de um clique e botão "Fechar o sistema" (ADR 0015).
- Instalador pelo pendrive que instala ou atualiza com dois cliques e confere a chave anotada no papel
  (ADR 0016).
- Dados fictícios para desenvolvimento com `scripts/seed.py` (Faker pt_BR, 50 pacientes).

[Unreleased]: https://github.com/LuizFernando365/consultorio-digital/compare/v1.1.1...HEAD
[1.1.1]: https://github.com/LuizFernando365/consultorio-digital/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/LuizFernando365/consultorio-digital/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/LuizFernando365/consultorio-digital/releases/tag/v1.0.0
