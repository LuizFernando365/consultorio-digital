"""cria preparo de sessão

Revision ID: d81f5b6e2a47
Revises: c4e7a2d9b310
Create Date: 2026-12-07 11:30:00

Preparação gerada pela IA local antes de cada sessão (ADR 0011).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'd81f5b6e2a47'
down_revision: Union[str, Sequence[str], None] = 'c4e7a2d9b310'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('preparosessao',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('paciente_id', sa.Integer(), nullable=False),
    sa.Column('criado_em', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.Column('modelo', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('ultima_sessao_id', sa.Integer(), nullable=True),
    sa.Column('resumo', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('retomar', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('sugestoes', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('usada_na_sessao_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['paciente_id'], ['paciente.id'], ),
    sa.ForeignKeyConstraint(['ultima_sessao_id'], ['sessao.id'], ),
    sa.ForeignKeyConstraint(['usada_na_sessao_id'], ['sessao.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_preparosessao_paciente_id'), 'preparosessao', ['paciente_id'], unique=False)
    op.create_index(op.f('ix_preparosessao_usada_na_sessao_id'), 'preparosessao', ['usada_na_sessao_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_preparosessao_usada_na_sessao_id'), table_name='preparosessao')
    op.drop_index(op.f('ix_preparosessao_paciente_id'), table_name='preparosessao')
    op.drop_table('preparosessao')
