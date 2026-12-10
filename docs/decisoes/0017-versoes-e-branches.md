# ADR 0017 — Versões, tags e branches

Data: 2026-12-10
Status: aceita

## Contexto

Até a v1.0.0, todo o trabalho ia direto para a `main`. Com o sistema prestes a ir para o notebook da
terapeuta, a `main` precisa ser sempre uma versão que dá para instalar. Também é preciso saber qual versão
está instalada e o que mudou entre uma versão e outra.

## Decisão

- **`main`** só recebe versões fechadas. Cada versão fechada ganha uma tag anotada `vX.Y.Z`.
- **`dev`** é onde o desenvolvimento acontece, com os commits pequenos de sempre.
- **Versionamento semântico:**
  - X (maior) muda quando algo deixa de funcionar como antes;
  - Y (menor) muda quando entra funcionalidade nova, como o endereço ou a seção Financeiro;
  - Z (correção) muda quando só há conserto de erro.
- **`CHANGELOG.md`** no padrão Keep a Changelog. Cada mudança entra em `[Unreleased]` durante o trabalho
  na `dev`. Ao fechar a versão, essa seção ganha número e data.
- A versão fica em `pyproject.toml` e no topo do `README.md`.
- **Fechar uma versão:**
  1. testes passando na `dev`;
  2. CHANGELOG, `pyproject.toml` e README com o número novo;
  3. merge da `dev` na `main` com `--no-ff`, para o histórico mostrar a versão como um bloco;
  4. tag anotada na `main` e push da `main` e da tag.
- A v1.0.0 marca o escopo v1 completo, antes do piloto.

## Consequências

- A `main` no GitHub é sempre uma versão instalável. O pendrive deve ser montado a partir de uma tag.
- Uma correção urgente feita na `dev` só chega à terapeuta quando a versão for fechada. Se for preciso
  antes, fecha-se uma versão de correção (Z).
- O ramo local `medicao-ditado` continua fora do GitHub (diário de 2026-12-07).
