# 0002 — Data da sessão sem hora e sem fuso

**Data:** 2026-12-06 · **Status:** aceita

## Contexto
Cada sessão tem duas datas: quando aconteceu (`data_sessao`) e quando foi digitada (`data_registro`).
Fichas migradas do papel só têm o dia, sem hora. Se a data da sessão fosse guardada com hora e fuso,
a conversão para UTC poderia mudar o dia. Exemplo: 15/03 às 23:30 em Brasília é 16/03 às 02:30 em UTC.

## Decisão
- `data_sessao` é do tipo `date`: só dia, mês e ano, gravado como texto `AAAA-MM-DD`, sem hora e sem fuso.
- `data_registro` é do tipo `datetime` com fuso, gravado em UTC e convertido para o horário local na tela.

## Consequências
- A data da sessão é sempre exatamente a que a usuária digitou, qualquer que seja o fuso do computador.
- Não é possível ordenar duas sessões do mesmo dia pela hora em que aconteceram; o desempate usa `data_registro`.
- O teste `tests/test_sessao_datas.py` garante que a data da sessão não muda de dia.
- O modelo e a migração inicial já usavam esse formato, então não foi preciso criar uma migração nova.
