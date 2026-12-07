# 0010 — Valor da sessão, pagamento e relatório mensal

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
A terapeuta quer ver no painel quanto ganhou no mês e tirar um relatório mensal por paciente
(nome, quantas sessões fez e quanto pagou). Um valor só pode contar como ganho depois que ela
confirmar o pagamento.

## Decisões
- **Cada sessão ganha três campos:** valor, situação do pagamento e data em que foi marcada como paga.
  - O valor é guardado em **centavos inteiros** (R$ 100,00 vira 10000). Número com vírgula
    (float) erra centavos nas somas.
  - O valor é opcional, porque fichas antigas do papel podem não ter. Pode ser informado depois na
    ficha, enquanto a sessão estiver pendente.
  - Ao registrar uma sessão, o valor já vem preenchido com o da última sessão do paciente.
- **Toda sessão nasce "pendente".** Ela só entra nos ganhos quando a terapeuta marca "pago". Isso
  pode ser feito no cadastro, com o interruptor "Já foi pago", na ficha do paciente ou no relatório.
  - Marcar "pago" sem valor não é aceito.
  - "Desfazer" volta a sessão para pendente, para quando ela marcar por engano. A tela pede confirmação.
  - O pagamento pode mudar, mas o texto da sessão continua sem nunca ser alterado.
- **O mês de uma sessão é o mês da data da sessão**, tanto nos "Ganhos" do painel quanto no relatório.
  Assim os dois números sempre batem. Exemplo: uma sessão de 28/11 paga em 03/12 conta em novembro.
- **No painel**, o cartão "Sessões no mês" foi trocado por "Ganhos no mês", que mostra só o que foi
  pago. Ao lado aparece quanto ainda está "a receber". O cartão "Atendidos" continua.
- **O relatório mensal** fica em `/relatorios/mensal?mes=AAAA-MM` e lista todos os pacientes com sessão
  no mês, em ordem alfabética. Cada linha mostra as sessões, o valor pago e quanto falta receber, com
  uma linha de total no fim. Um botão imprime ou salva em PDF, e a versão impressa mostra só a tabela.
- **Segurança:** o "voltar" depois de marcar um pagamento só aceita endereços do próprio sistema,
  nunca de outro site.

## Consequências
- As sessões que já existiam ficam pendentes e sem valor. Para entrarem nos ganhos, ela precisa
  informar o valor na ficha e marcar "pago".
- O regime é o da **data da sessão**, que não é o regime de caixa do carnê-leão. Se ela precisar
  somar pelo dia em que recebeu, a data `pago_em` já está gravada e dá para criar essa visão depois.
- O relatório tem dados de pacientes. Impresso ou em PDF, ele sai do banco criptografado e precisa
  ser guardado com o mesmo cuidado de uma ficha.
