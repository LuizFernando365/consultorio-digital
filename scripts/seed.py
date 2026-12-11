"""Popula o banco com pacientes e sessões FICTÍCIOS (Faker pt_BR).

Uso:  .venv\\Scripts\\python -m scripts.seed
Só roda com CONSULTORIO_AMBIENTE=desenvolvimento.
"""

import random
import sys
from datetime import date, datetime, time, timedelta

from faker import Faker
from sqlmodel import Session, func, select

from app import cadastro, config, migracao
from app.db import criar_engine
from app.models import OrigemSessao, Paciente, Sessao, StatusPaciente, StatusPagamento
from app.servicos import idade


def _registro(dia: date, hora: int) -> datetime:
    return datetime.combine(dia, time(hora)).astimezone()


def popular(sessao_db: Session, n_pacientes: int = 50, semente: int = 42) -> None:
    """Cria n_pacientes fictícios com histórico parecido com o real:
    fichas antigas migradas do papel e, para a maioria dos ativos, sessões semanais recentes."""
    fake = Faker("pt_BR")
    Faker.seed(semente)
    aleatorio = random.Random(semente)
    hoje = date.today()
    recente = hoje - timedelta(days=60)

    for _ in range(n_pacientes):
        nascimento = fake.date_of_birth(minimum_age=6, maximum_age=70)
        inicio = fake.date_between(start_date="-5y", end_date="-1m")
        status = aleatorio.choices(list(StatusPaciente), weights=[7, 2, 1])[0]
        paciente = Paciente(
            nome=f"{fake.first_name()} {fake.last_name()}",
            nascimento=nascimento,
            contato=f"({aleatorio.randint(11, 99)}) 9{aleatorio.randint(1000, 9999)}-{aleatorio.randint(1000, 9999)}",
            responsavel=f"{fake.first_name()} {fake.last_name()}" if idade(nascimento, hoje) < 18 else None,
            data_inicio=inicio,
            status=status,
            cpf=cadastro.so_digitos(fake.cpf()),
            cep=cadastro.so_digitos(fake.postcode()),
            logradouro=fake.street_name(),
            numero=fake.building_number(),
            bairro=fake.bairro(),
            cidade=aleatorio.choice(cadastro.cidades_da_uf(uf := fake.estado_sigla())),
            uf=uf,
        )
        sessao_db.add(paciente)
        sessao_db.flush()  # gera o id do paciente

        # Histórico antigo: com mais de 1 ano vira "migrado do papel".
        if inicio < recente:
            for _ in range(aleatorio.randint(1, 5)):
                dia = fake.date_between(start_date=inicio, end_date=recente)
                migrado = dia < hoje - timedelta(days=365)
                sessao_db.add(
                    Sessao(
                        paciente_id=paciente.id,
                        data_sessao=dia,
                        data_registro=_registro(hoje, 9) if migrado else _registro(dia, aleatorio.randint(8, 19)),
                        origem=OrigemSessao.MIGRADO_PAPEL if migrado else OrigemSessao.ATENDIMENTO,
                        observacao=fake.paragraph(nb_sentences=5),
                    )
                )

        # Rotina semanal nos últimos 2 meses para a maioria dos ativos, sempre no mesmo dia útil.
        if status == StatusPaciente.ATIVO and aleatorio.random() < 0.75:
            comeco = max(recente, inicio)
            dia_util = aleatorio.randint(0, 4)  # segunda (0) a sexta (4)
            dia = comeco + timedelta(days=(dia_util - comeco.weekday()) % 7)
            valor = aleatorio.choice([12000, 15000, 18000, 20000])  # cada paciente tem seu preço
            while dia <= hoje:
                if aleatorio.random() < 0.85:  # às vezes o paciente falta
                    # Sessões antigas quase sempre já foram pagas; as das últimas 2 semanas, nem sempre.
                    pago = aleatorio.random() < (0.95 if (hoje - dia).days > 14 else 0.55)
                    registro = _registro(dia, aleatorio.randint(8, 19))
                    sessao_db.add(
                        Sessao(
                            paciente_id=paciente.id,
                            data_sessao=dia,
                            data_registro=registro,
                            observacao=fake.paragraph(nb_sentences=5),
                            valor_centavos=valor,
                            pagamento=StatusPagamento.PAGO if pago else StatusPagamento.PENDENTE,
                            pago_em=registro if pago else None,
                        )
                    )
                dia += timedelta(days=7)
    sessao_db.commit()


def main() -> None:
    if config.ambiente() != "desenvolvimento":
        sys.exit("Seed bloqueado: defina CONSULTORIO_AMBIENTE=desenvolvimento no .env.")

    engine = criar_engine()
    migracao.atualizar_banco(engine, config.pasta_backups())  # garante as tabelas
    with Session(engine) as s:
        if s.exec(select(func.count()).select_from(Paciente)).one() > 0:
            sys.exit("O banco já tem pacientes. Apague dados/consultorio.db para recriar.")
        popular(s)
        total_p = s.exec(select(func.count()).select_from(Paciente)).one()
        total_s = s.exec(select(func.count()).select_from(Sessao)).one()
    print(f"Seed concluído: {total_p} pacientes e {total_s} sessões fictícios.")


if __name__ == "__main__":
    main()
