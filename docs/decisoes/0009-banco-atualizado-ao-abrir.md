# 0009 — O sistema cria e atualiza o próprio banco ao abrir

**Data:** 2026-12-07 · **Status:** aceita

## Contexto
Até aqui as tabelas só eram criadas pelo `scripts/seed.py`, que é bloqueado fora do ambiente de
desenvolvimento. Instalado no notebook da usuária, o sistema abriria sem tabelas e daria erro.
E cada versão nova do sistema que mude o banco (tabela ou coluna nova) precisa ajustar o banco
dela sem ninguém rodar comandos.

## Decisões
- **Ao abrir, antes de atender a primeira tela**, o sistema compara a versão do banco com a versão
  mais nova das migrações do Alembic (`app/migracao.py`, chamado no `lifespan` do FastAPI).
  - Banco novo: cria todas as tabelas. É a primeira vez, logo depois da instalação.
  - Banco na versão mais nova: não faz nada. É quase toda abertura, então não atrasa.
  - Banco antigo com dados: **primeiro faz uma cópia de segurança** em `backups/`, com a mesma
    cópia conferida do backup (ADR 0008), e depois aplica as migrações que faltam.
- Uma só função para todos: o sistema, os testes e o seed usam `migracao.atualizar_banco`.
- Nos testes, o app não mexe em nenhum banco ao abrir: cada teste prepara o seu banco temporário.

## Consequências
- Se uma migração falhar no notebook dela, a cópia de antes está em `backups/` e pode ser
  restaurada como em `docs/backup.md`.
- Essa cópia entra no rodízio das 7 cópias locais do backup.
- No empacotamento (PyInstaller), o `alembic.ini` e a pasta `migracoes/` precisam ir junto do executável.
