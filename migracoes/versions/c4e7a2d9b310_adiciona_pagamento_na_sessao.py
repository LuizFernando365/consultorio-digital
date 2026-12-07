"""adiciona valor e pagamento na sessão

Revision ID: c4e7a2d9b310
Revises: ffc14aa075a3
Create Date: 2026-12-07 10:30:00

Sessões que já existem ficam sem valor e com pagamento PENDENTE (ADR 0010).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'c4e7a2d9b310'
down_revision: Union[str, Sequence[str], None] = 'ffc14aa075a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('sessao') as tabela:
        tabela.add_column(sa.Column('valor_centavos', sa.Integer(), nullable=True))
        tabela.add_column(sa.Column(
            'pagamento', sa.Enum('PENDENTE', 'PAGO', name='statuspagamento'),
            nullable=False, server_default='PENDENTE',
        ))
        tabela.add_column(sa.Column('pago_em', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('sessao') as tabela:
        tabela.drop_column('pago_em')
        tabela.drop_column('pagamento')
        tabela.drop_column('valor_centavos')
