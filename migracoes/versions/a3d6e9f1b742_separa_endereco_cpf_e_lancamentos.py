"""separa o endereço, adiciona o CPF e troca despesa por lançamento

Revision ID: a3d6e9f1b742
Revises: f7c2d84e6a13
Create Date: 2026-12-11 09:00:00

- Paciente: o endereço de um campo só vira CEP, rua, número, complemento, bairro, cidade e estado.
  O texto antigo vai para a rua, para ninguém perder o que digitou. Novo campo: CPF.
- Finanças (ADR 0018): a tabela "despesa" vira "lancamento" e passa a guardar também entradas.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'a3d6e9f1b742'
down_revision: Union[str, Sequence[str], None] = 'f7c2d84e6a13'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOVOS = ('cpf', 'cep', 'logradouro', 'numero', 'complemento', 'bairro', 'cidade', 'uf')


def _colunas(tabela: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(tabela)}


def _tabelas() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    # No SQLite o DDL não volta atrás se o passo seguinte falhar: uma execução interrompida deixa
    # colunas prontas sem marcar a versão. Por isso cada passo confere antes se já foi feito.
    faltam = [nome for nome in NOVOS if nome not in _colunas('paciente')]
    if faltam:
        with op.batch_alter_table('paciente') as tabela:
            for nome in faltam:
                tabela.add_column(sa.Column(nome, sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    if 'endereco' in _colunas('paciente'):
        op.execute("UPDATE paciente SET logradouro = endereco "
                   "WHERE endereco IS NOT NULL AND logradouro IS NULL")
        # Nativo, e não o batch: o batch recria a tabela e o SQLite recusa por causa das sessões ligadas a ela.
        op.execute("ALTER TABLE paciente DROP COLUMN endereco")

    if 'despesa' in _tabelas():
        op.drop_index('ix_despesa_mes', table_name='despesa')
        op.drop_index('ix_despesa_conta_id', table_name='despesa')
        op.rename_table('despesa', 'lancamento')
    if 'receita' not in _colunas('lancamento'):
        with op.batch_alter_table('lancamento') as tabela:
            tabela.add_column(sa.Column('receita', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index(op.f('ix_lancamento_conta_id'), 'lancamento', ['conta_id'], unique=False)
    op.create_index(op.f('ix_lancamento_mes'), 'lancamento', ['mes'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_lancamento_mes'), table_name='lancamento')
    op.drop_index(op.f('ix_lancamento_conta_id'), table_name='lancamento')
    op.execute("DELETE FROM lancamento WHERE receita")
    with op.batch_alter_table('lancamento') as tabela:
        tabela.drop_column('receita')
    op.rename_table('lancamento', 'despesa')
    op.create_index('ix_despesa_conta_id', 'despesa', ['conta_id'], unique=False)
    op.create_index('ix_despesa_mes', 'despesa', ['mes'], unique=False)

    with op.batch_alter_table('paciente') as tabela:
        tabela.add_column(sa.Column('endereco', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.execute("UPDATE paciente SET endereco = logradouro")
    with op.batch_alter_table('paciente') as tabela:
        for nome in reversed(NOVOS):
            tabela.drop_column(nome)
