# 0007 — Anexos dentro do banco criptografado

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
Requisito 5 do v1: anexos opcionais (PDF, JPG, PNG) por sessão ou por paciente. São laudos,
encaminhamentos, desenhos e fichas digitalizadas, tão sensíveis quanto o texto das sessões.

## Decisões
- **O arquivo fica dentro do banco SQLCipher** (tabela `anexoconteudo`), e não numa pasta `anexos/`.
  - Uma pasta comum deixaria os documentos legíveis para qualquer pessoa com acesso ao disco.
    No banco, eles têm a mesma criptografia dos prontuários.
  - O backup (Fase 2) continua sendo um arquivo só.
  - Custo: o banco cresce. Com até 15 MB por arquivo e o volume de um consultório, fica em
    centenas de MB, sem problema para o SQLite.
- **Metadados e conteúdo em tabelas separadas** (`anexo` e `anexoconteudo`): listar os anexos não
  carrega os bytes.
- **O tipo é conferido pelo conteúdo** (os primeiros bytes de PDF, PNG ou JPEG), não pela extensão.
  Um `.exe` renomeado para `.pdf` é recusado.
- **O nome original serve só para exibir.** Ele é limpo (sem pasta e sem caracteres de controle)
  e nunca vira caminho de arquivo.
- **Por paciente ou por sessão:** no envio, "Ligar a" oferece "Paciente (geral)" ou uma das sessões
  dele. Uma sessão de outro paciente é recusada. O anexo de sessão aparece também como etiqueta
  no histórico, junto ao texto da sessão.
- **Abrir:** o documento abre numa aba nova, com `Cache-Control: no-store` (o navegador não guarda
  cópia) e `X-Content-Type-Options: nosniff`.
- O envio é feito na ficha do paciente, depois de salvar a sessão. O formulário de "Nova sessão"
  continua simples.
- **Remover apaga de vez** (decisão da usuária em 2026-12-07). Serve para o anexo enviado por engano,
  por exemplo no paciente errado. A remoção:
  - pede confirmação na tela ("Não dá para desfazer");
  - apaga o conteúdo e o registro;
  - roda com `PRAGMA secure_delete = ON`, ligado em toda conexão: o SQLite sobrescreve com zeros
    as páginas liberadas, em vez de só marcá-las como livres, e o documento não sobra dentro do arquivo do banco.
  - Diferente do texto das sessões, que nunca é apagado: o anexo é um documento de apoio,
    e o risco de manter um anexo no paciente errado é maior que o de perdê-lo.

## Fica para depois
- Backups antigos (Fase 2) ainda vão conter o anexo apagado até serem substituídos.
  Definir a retenção dos backups com isso em mente.
- Miniatura das imagens na lista.
- O upload de formulário pode passar por um arquivo temporário do servidor, apagado em seguida.
  O arquivo original já está no computador da usuária, então isso não cria exposição nova.
