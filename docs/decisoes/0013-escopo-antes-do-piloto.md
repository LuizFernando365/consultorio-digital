# 0013 — Escopo antes do piloto e licença

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
O plano do projeto foi comparado com o que já existe. Alguns itens dependiam de decisão do autor
antes da instalação no notebook da terapeuta.

## Decisões
- **Busca por data:** fica no calendário do painel. Clicar num dia mostra as sessões daquele dia.
  A busca do topo continua sendo pelo nome do paciente.
- **Área restrita para testes psicológicos:** não entra. A terapeuta não é psicóloga, então a regra do
  CFP sobre esses documentos não se aplica. Os anexos continuam como estão (ADR 0007).
  - Continua valendo confirmar com o conselho da profissão dela as regras de guarda e de descarte do
    papel. Isso está na seção 2 do plano.
- **Agenda para marcar horários:** fica para depois do piloto, como já dizia o CLAUDE.md. Ela começa a
  usar o sistema antes, e a agenda vem se ela pedir.
- **Licença:** todos os direitos reservados (arquivo `LICENSE`). O repositório é público para servir
  de portfólio, mas o código não pode ser reutilizado sem autorização.

## Consequências
- O que falta para o piloto é o atalho que abre o sistema com um clique (empacotamento).
- Ficam para a fase de portfólio, porque precisam da participação do autor ou da terapeuta:
  - medir a taxa de erro do ditado, lendo páginas inventadas em voz alta;
  - registrar as respostas da Fase 0 e a comparação "construir ou comprar".
