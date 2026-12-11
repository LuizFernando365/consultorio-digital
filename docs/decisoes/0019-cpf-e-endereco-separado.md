# ADR 0019 — CPF e endereço em campos separados

Data: 2026-12-11
Status: aceita

## Contexto

O endereço era um campo de texto só. Ficava difícil de ler e de conferir, e cada cadastro saía de um jeito.
Faltava também o CPF.

## Decisão

- **Campos novos, todos opcionais:** CPF, CEP, rua, número, complemento, bairro, cidade e estado.
  Pacientes cadastrados antes continuam válidos. O texto do endereço antigo foi para o campo "rua", para
  ninguém perder o que digitou.
- **CPF:**
  - os dígitos verificadores são conferidos;
  - um CPF que já está em outro cadastro é recusado, mostrando o nome de quem já o tem;
  - o banco guarda só os números, e a tela mostra com pontos e traço.
- **CEP:** 8 números. O número da casa é texto, para aceitar "s/n".
- **Estado:** lista de seleção com os 27 estados.
- **Bairro e cidade:** campo com sugestões, não uma lista fechada. Ao clicar, aparecem os bairros e as
  cidades já usados em outros cadastros. A usuária escolhe ou digita um novo, que passa a aparecer nas
  próximas vezes.
  - Uma lista fechada de bairros não existe sem um banco de dados enorme, e muda de cidade para cidade.
  - Buscar o endereço pelo CEP na internet foi descartado: mandaria o endereço do paciente para fora do
    computador, contra as regras do projeto.

## Consequências

- O primeiro cadastro de cada bairro precisa ser digitado; os seguintes vêm da lista.
- O CPF passa a identificar o paciente sem dúvida, o que ajuda a evitar cadastro em dobro.
