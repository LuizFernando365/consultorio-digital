"""Popula o banco com pacientes e sessões FICTÍCIOS (Faker pt_BR).

Uso:  .venv\\Scripts\\python -m scripts.seed
Só roda com CONSULTORIO_AMBIENTE=desenvolvimento.
"""

import random
import sys
from datetime import date, datetime, time, timedelta

from alembic import command
from alembic.config import Config
from faker import Faker
from sqlmodel import Session, func, select

from app import config
from app.db import criar_engine
from app.models import OrigemSessao, Paciente, Sessao, StatusPaciente


def popular(sessao_db: Session, n_pacientes: int = 10, semente: int = 42) -> None:
    """Cria n_pacientes fictícios, cada um com algumas sessões."""
    fake = Faker("pt_BR")
    Faker.seed(semente)
    aleatorio = random.Random(semente)
    hoje = date.today()

    for _ in range(n_pacientes):
        nascimento = fake.date_of_birth(minimum_age=6, maximum_age=70)
        menor = (hoje - nascimento).days < 18 * 365
        inicio = fake.date_between(start_date="-5y", end_date="-1m")
        paciente = Paciente(
            nome=fake.name(),
            nascimento=nascimento,
            contato=fake.cellphone_number(),
            responsavel=fake.name() if menor else None,
            data_inicio=inicio,
            status=aleatorio.choices(list(StatusPaciente), weights=[7, 2, 1])[0],
        )
        sessao_db.add(paciente)
        sessao_db.flush()  # gera o id do paciente

        # Sessões antigas simulam fichas migradas do papel.
        for _ in range(aleatorio.randint(1, 6)):
            data_sessao = fake.date_between(start_date=inicio, end_date=hoje)
            migrado = data_sessao < hoje - timedelta(days=365)
            sessao_db.add(
                Sessao(
                    paciente_id=paciente.id,
                    data_sessao=data_sessao,
                    data_registro=datetime.combine(hoje if migrado else data_sessao, time(9 if migrado else 18)).astimezone(),
                    origem=OrigemSessao.MIGRADO_PAPEL if migrado else OrigemSessao.ATENDIMENTO,
                    observacao=fake.paragraph(nb_sentences=5),
                )
            )
    sessao_db.commit()


def main() -> None:
    if config.ambiente() != "desenvolvimento":
        sys.exit("Seed bloqueado: defina CONSULTORIO_AMBIENTE=desenvolvimento no .env.")

    command.upgrade(Config(str(config.RAIZ / "alembic.ini")), "head")  # garante as tabelas
    engine = criar_engine()
    with Session(engine) as s:
        if s.exec(select(func.count()).select_from(Paciente)).one() > 0:
            sys.exit("O banco já tem pacientes. Apague dados/consultorio.db para recriar.")
        popular(s)
        total_p = s.exec(select(func.count()).select_from(Paciente)).one()
        total_s = s.exec(select(func.count()).select_from(Sessao)).one()
    print(f"Seed concluído: {total_p} pacientes e {total_s} sessões fictícios.")


if __name__ == "__main__":
    main()
