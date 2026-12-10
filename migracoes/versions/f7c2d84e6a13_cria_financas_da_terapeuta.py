"""cria as finanças da terapeuta

Revision ID: f7c2d84e6a13
Revises: e5b9c3a71f20
Create Date: 2026-12-10 11:00:00

Contas, despesas do mês e o valor fixo entre contas (ADR 0018). Começa vazio.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'f7c2d84e6a13'
down_revision: Union[str, Sequence[str], None] = 'e5b9c3a71f20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('contafinanceira',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('entrada', sa.Enum('FATURAMENTO', 'TRANSFERENCIA', 'NENHUMA', name='entradaconta'), nullable=False),
    sa.Column('origem_id', sa.Integer(), nullable=True),
    sa.Column('valor_fixo_centavos', sa.Integer(), nullable=True),
    sa.Column('rotulo_fixo', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    sa.Column('ativa', sa.Boolean(), nullable=False),
    sa.Column('criado_em', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['origem_id'], ['contafinanceira.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('mesfinanceiro',
    sa.Column('mes', sa.Date(), nullable=False),
    sa.Column('criado_em', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('mes')
    )
    op.create_table('despesa',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('conta_id', sa.Integer(), nullable=False),
    sa.Column('mes', sa.Date(), nullable=False),
    sa.Column('nome', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('valor_centavos', sa.Integer(), nullable=False),
    sa.Column('fixa', sa.Boolean(), nullable=False),
    sa.Column('descricao', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    sa.Column('criado_em', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['conta_id'], ['contafinanceira.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_despesa_conta_id'), 'despesa', ['conta_id'], unique=False)
    op.create_index(op.f('ix_despesa_mes'), 'despesa', ['mes'], unique=False)
    op.create_table('transferencia',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('mes', sa.Date(), nullable=False),
    sa.Column('origem_id', sa.Integer(), nullable=False),
    sa.Column('destino_id', sa.Integer(), nullable=False),
    sa.Column('rotulo', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('valor_centavos', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['destino_id'], ['contafinanceira.id'], ),
    sa.ForeignKeyConstraint(['origem_id'], ['contafinanceira.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_transferencia_mes'), 'transferencia', ['mes'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_transferencia_mes'), table_name='transferencia')
    op.drop_table('transferencia')
    op.drop_index(op.f('ix_despesa_mes'), table_name='despesa')
    op.drop_index(op.f('ix_despesa_conta_id'), table_name='despesa')
    op.drop_table('despesa')
    op.drop_table('mesfinanceiro')
    op.drop_table('contafinanceira')
