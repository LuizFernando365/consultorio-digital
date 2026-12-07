# 0012 — Correção de sessão como nova entrada

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
O texto de uma sessão nunca pode ser apagado nem trocado: o prontuário precisa mostrar o que
foi anotado na época. Mas a terapeuta às vezes erra uma anotação e precisa corrigir.

## Decisões
- **A correção é uma nova entrada**, guardada como uma `Sessao` com `corrige_sessao_id` apontando para
  a original. O campo já existia no banco desde a primeira versão, então não foi preciso migração.
  - A correção leva a **mesma data da sessão** que corrige, porque fala daquele atendimento.
  - Ela também guarda a **data do registro**, que é o dia em que a correção foi feita. Assim fica claro
    quando foi corrigida.
  - O texto original continua salvo exatamente como estava.
- **Uma correção não é uma sessão a mais.**
  - Ela não tem valor nem pagamento.
  - Ela fica fora de todas as contagens e listas de sessão: painel, agenda, lista de pacientes,
    ficha, ganhos e relatório mensal. A regra fica num só lugar (`SO_ORIGINAIS` em `app/servicos.py`).
  - Sem isso, uma sessão corrigida contaria duas vezes no mês.
- **Na ficha**, cada sessão tem o link "Fazer correção". As correções aparecem logo abaixo do texto
  original, com uma faixa dourada e a data em que foram feitas.
- **Corrigir uma correção não existe:** o sistema leva para a sessão original. Para mudar de novo,
  basta fazer outra correção nela. Todas ficam em ordem.
- **A preparação com IA (ADR 0011) lê as correções**, com a marcação "[Correção feita em … à sessão
  de …]", para não repetir uma informação errada. Salvar uma correção pede uma nova preparação.

## Consequências
- O histórico mostra o que foi escrito e o que foi corrigido, com datas. Isso protege a paciente e a
  terapeuta.
- Uma consulta nova que conte ou liste sessões precisa usar `SO_ORIGINAIS`. Um teste confere isso nos
  lugares que existem hoje.
- Ainda não dá para anexar arquivo nem usar o ditado na tela de correção. Se ela pedir, dá para
  acrescentar depois.
