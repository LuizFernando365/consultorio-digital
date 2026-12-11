# ADR 0018 — Financeiro da terapeuta: contas, despesas e virada do mês

Data: 2026-12-10
Status: aceita

## Contexto

A terapeuta separa o dinheiro em três bancos:
- no C6 cai o faturamento do consultório;
- do C6 ela tira R$ 1.800 fixos por mês como salário, que vão para o Inter;
- no Bradesco ela paga as outras despesas pessoais.

Ela quer ver, mês a mês e conta por conta, quanto entrou, quanto saiu e onde, e imprimir isso como
relatório. O código também deve servir para outra pessoa, com outros bancos e outras despesas.

## Decisão

- **Começa vazio.** Cada pessoa cadastra as próprias contas em "Minhas contas". Cada conta tem um jeito de
  receber dinheiro:
  - **faturamento do consultório**: as sessões pagas no mês, o mesmo número de "Ganhos" do painel.
    Só uma conta pode ter, e ele não é editado na tela;
  - **valor fixo de outra conta**, com nome (ex.: "Salário"), valor e conta de origem. Na conta que recebe
    ele aparece travado. Na conta de onde sai, ele aparece como uma linha editável;
  - **nenhum**: a conta só paga despesas.
- **Saldo** = entradas − transferências que saem − despesas. Conta sem entrada mostra "Total das despesas".
  O saldo pode ficar negativo e aparece em vermelho.
- **Despesa**: nome, valor, fixa ou variável e descrição. Nome e valor se editam na própria linha:
  - os totais mudam enquanto ela digita;
  - o valor é salvo ao sair do campo.

  Adicionar e editar tudo é pelo pop-up. Excluir pede confirmação.
- **Cada mês é separado**, como o faturamento. O mês é aberto na primeira visita depois que ele chega
  (tabela `mesfinanceiro`). Nesse momento ele recebe:
  - cópias das despesas **fixas** do último mês aberto (as variáveis não passam);
  - os valores fixos entre contas, com o valor configurado.
- Mudar o salário no mês atual também muda o padrão dos meses seguintes. Mudar num mês passado só muda aquele mês.
- Os meses passados ficam guardados e podem ser corrigidos. Mês futuro não existe: a tela volta para o mês atual.
- **Remover conta:**
  - conta com histórico só sai dos meses seguintes; a conta de onde sai um valor fixo só sai depois que
    a outra conta for mudada;
  - conta sem histórico é apagada.
- **Relatório** = a própria tela, com "Imprimir ou salvar PDF". Na impressão os botões somem e os campos viram texto.
- Valores em centavos inteiros, como no ADR 0010.

### Revisão de 2026-12-11: serve para qualquer pessoa ou empresa

- As opções de "Minhas contas" deixaram de falar de consultório. Agora são: "Faturamento do sistema",
  "Transferência fixa de outra conta" (salário, pró-labore, retirada dos sócios, reserva) e "Sem entrada
  automática". Cada opção tem uma explicação embaixo.
- **Entradas avulsas:** em qualquer conta se lança uma entrada à mão, como aluguel recebido, venda ou
  rendimento. Ela pode ser fixa ou variável, como as despesas. A tabela `despesa` virou `lancamento`,
  com o campo `receita`.
- **Hierarquia visual** de cada conta, do maior para o menor:
  1. **Conta:** nome em destaque e, embaixo, o que entra nela sozinho.
  2. **Grupos:** Entradas, Transferências que saem e Despesas. Cada um tem título pequeno, o subtotal à
     direita e espaço entre os grupos.
  3. **Linhas:** nome e detalhe à esquerda, valor à direita, lápis e lixeira discretos.
  4. **Fechamento:** o botão de adicionar fecha o próprio grupo, e o saldo fica numa faixa colorida no pé
     do cartão, longe dos botões.

## Consequências

- Os dados financeiros ficam no mesmo banco criptografado e entram no backup sem mudança.
- Não há "saldo inicial" de cada conta: o mês zera, como o faturamento. Se ela quiser registrar o que já
  tinha no banco, isso vira uma entrada nova.
- Uma despesa fixa excluída num mês não volta nos seguintes. Corrigir um mês passado não muda os meses que
  já foram abertos depois dele.
