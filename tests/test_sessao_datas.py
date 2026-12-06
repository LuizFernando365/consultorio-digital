"""A data da sessão é só uma data: nunca pode mudar de dia por causa de fuso horário."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlmodel import Session, select

from app.models import Paciente, Sessao

BRASILIA = timezone(timedelta(hours=-3))


def _criar_paciente(sessao_db: Session) -> Paciente:
    paciente = Paciente(
        nome="Paciente Fictício",
        nascimento=date(1990, 1, 1),
        contato="(11) 90000-0000",
        data_inicio=date(2020, 1, 1),
    )
    sessao_db.add(paciente)
    sessao_db.commit()
    return paciente


def test_data_da_sessao_nao_muda_de_dia(engine, sessao_db):
    # Sessão registrada às 23:30 em Brasília = 02:30 do dia SEGUINTE em UTC.
    # A data do registro "vira" o dia em UTC; a data da sessão não pode virar.
    paciente = _criar_paciente(sessao_db)
    sessao_db.add(
        Sessao(
            paciente_id=paciente.id,
            data_sessao=date(2020, 3, 15),
            data_registro=datetime(2020, 3, 15, 23, 30, tzinfo=BRASILIA),
            observacao="Texto fictício.",
        )
    )
    sessao_db.commit()

    # Lê de novo numa conexão nova, sem nada guardado em memória.
    with Session(engine) as nova:
        lida = nova.exec(select(Sessao)).one()
        assert lida.data_sessao == date(2020, 3, 15)
        assert type(lida.data_sessao) is date  # só data, não datetime
        assert lida.data_registro.astimezone(timezone.utc) == datetime(2020, 3, 16, 2, 30, tzinfo=timezone.utc)

        # No arquivo, a data da sessão é gravada só como "AAAA-MM-DD", sem hora.
        bruto = nova.exec(text("SELECT data_sessao FROM sessao")).scalar_one()
        assert bruto == "2020-03-15"


def test_sessao_migrada_do_papel_aceita_data_antiga_sem_hora(sessao_db):
    paciente = _criar_paciente(sessao_db)
    sessao_db.add(Sessao(paciente_id=paciente.id, data_sessao=date(2015, 12, 31), observacao="Ficha antiga."))
    sessao_db.commit()
    assert sessao_db.exec(select(Sessao)).one().data_sessao == date(2015, 12, 31)
