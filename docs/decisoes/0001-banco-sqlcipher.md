# 0001 — Banco SQLite criptografado com SQLCipher

**Data:** 2026-12-06 · **Status:** aceita

## Contexto
O banco guarda prontuários. Se o notebook for perdido ou roubado, o arquivo não pode ser legível.

## Decisão
- SQLite com criptografia SQLCipher, via pacote `sqlcipher3-wheels` (tem versão pronta para Windows).
- SQLAlchemy/SQLModel conectam pelo dialeto `sqlite+pysqlcipher`; a chave vem de `CONSULTORIO_CHAVE_DB` (`.env`).
- Estrutura das tabelas controlada só pelo Alembic (pasta `migracoes/`).
- Datas/horas gravadas com fuso horário (exigência do SQLModel); o banco armazena em UTC.

## Consequências
- Perder a chave = perder o acesso ao banco. A chave precisa ser guardada fora do notebook.
- Um teste automático garante que o arquivo não abre sem chave.
