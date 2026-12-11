"""adiciona endereço do paciente

Revision ID: e5b9c3a71f20
Revises: d81f5b6e2a47
Create Date: 2026-12-10 10:00:00

Campo opcional: pacientes que já existem ficam sem endereço.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'e5b9c3a71f20'
down_revision: Union[str, Sequence[str], None] = 'd81f5b6e2a47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('paciente') as tabela:
        tabela.add_column(sa.Column('endereco', sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('paciente') as tabela:
        tabela.drop_column('endereco')
