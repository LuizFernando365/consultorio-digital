"""Regras do painel e das telas, testadas sem navegador."""

from datetime import date, timedelta

from app import servicos
from app.models import Paciente, Sessao, StatusPaciente

HOJE = date(2026, 12, 6)  # domingo


def _paciente(s, nome="Ana Teste", status=StatusPaciente.ATIVO, nascimento=date(1990, 1, 1)):
    p = Paciente(nome=nome, nascimento=nascimento, contato="(11) 90000-0000",
                 data_inicio=date(2020, 1, 1), status=status)
    s.add(p)
    s.commit()
    return p


def _sessao(s, paciente, dia):
    s.add(Sessao(paciente_id=paciente.id, data_sessao=dia, observacao="Texto fictício."))
    s.commit()


def test_calendario_comeca_no_domingo():
    primeira_semana = servicos.semanas_do_mes(2026, 12)[0]
    # 1º de dezembro de 2026 é terça: domingo e segunda ficam vazios.
    assert primeira_semana[:3] == [None, None, date(2026, 12, 1)]


def test_resumo_compara_com_o_mesmo_periodo_do_mes_anterior(sessao_db):
    ana, bia = _paciente(sessao_db, "Ana"), _paciente(sessao_db, "Bia")
    _sessao(sessao_db, ana, date(2026, 12, 2))
    _sessao(sessao_db, ana, date(2026, 12, 4))
    _sessao(sessao_db, bia, date(2026, 11, 5))   # entra: até dia 6 de novembro
    _sessao(sessao_db, bia, date(2026, 11, 20))  # não entra na comparação
    r = servicos.resumo(sessao_db, HOJE)
    assert (r.sessoes_mes, r.atendidos_mes) == (2, 1)
    assert (r.sessoes_mes_anterior, r.atendidos_mes_anterior) == (1, 1)
    assert r.dia_comparado == 6
    assert (r.pacientes_ativos, r.pacientes_total) == (2, 2)


def test_ativos_sem_sessao_ha_mais_de_30_dias(sessao_db):
    atrasado = _paciente(sessao_db, "Atrasado")
    _sessao(sessao_db, atrasado, HOJE - timedelta(days=40))
    em_dia = _paciente(sessao_db, "Em Dia")
    _sessao(sessao_db, em_dia, HOJE - timedelta(days=10))
    nunca = _paciente(sessao_db, "Nunca Veio")
    alta = _paciente(sessao_db, "Teve Alta", status=StatusPaciente.ALTA)
    _sessao(sessao_db, alta, HOJE - timedelta(days=200))

    lista = servicos.ativos_sem_sessao(sessao_db, HOJE)
    assert [x.paciente.nome for x in lista] == ["Nunca Veio", "Atrasado"]  # quem nunca veio primeiro
    assert lista[1].dias == 40


def test_sessoes_por_semana(sessao_db):
    ana = _paciente(sessao_db)
    _sessao(sessao_db, ana, HOJE)                       # semana atual (domingo 06/12)
    _sessao(sessao_db, ana, date(2026, 12, 5))          # sábado: semana anterior
    _sessao(sessao_db, ana, date(2026, 11, 30))         # segunda: semana anterior
    semanas = servicos.sessoes_por_semana(sessao_db, HOJE)
    assert len(semanas) == 8
    assert semanas[-1].inicio == HOJE and semanas[-1].atual and semanas[-1].total == 1
    assert semanas[-2].inicio == date(2026, 11, 29) and semanas[-2].total == 2


def test_nome_parecido_ignora_acento_e_maiusculas(sessao_db):
    _paciente(sessao_db, "José da Silva")
    _paciente(sessao_db, "Maria Souza")
    assert [p.nome for p in servicos.pacientes_semelhantes(sessao_db, "jose silva")] == ["José da Silva"]
    assert servicos.pacientes_semelhantes(sessao_db, "  ") == []


def test_validacao_do_paciente():
    menor = date(2015, 5, 1)
    erros = servicos.validar_paciente("Lia", menor, "(11) 9", "", date(2026, 1, 1), HOJE)
    assert "responsavel" in erros
    assert servicos.validar_paciente("Lia", menor, "(11) 9", "Mãe", date(2026, 1, 1), HOJE) == {}
    futuro = servicos.validar_paciente("", HOJE + timedelta(days=1), "", "", None, HOJE)
    assert set(futuro) == {"nome", "nascimento", "contato", "data_inicio"}


def test_validacao_da_sessao(sessao_db):
    ana = _paciente(sessao_db)
    assert "data_sessao" in servicos.validar_sessao(ana, HOJE + timedelta(days=1), "Texto", HOJE)
    assert servicos.validar_sessao(ana, date(2012, 3, 4), "Ficha antiga", HOJE) == {}
    assert set(servicos.validar_sessao(None, None, " ", HOJE)) == {"paciente_id", "data_sessao", "observacao"}
