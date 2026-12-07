"""Editar o cadastro e mudar o status do paciente (requisito 1)."""

from datetime import date

import pytest
from sqlmodel import select

from app import servicos
from app.models import Paciente, Sessao, StatusPaciente


def _paciente(sessao_db, **campos):
    dados = dict(nome="Paciente Fictício", nascimento=date(1990, 1, 1), contato="(11) 90000-0000",
                 data_inicio=date(2024, 1, 1))
    p = Paciente(**(dados | campos))
    sessao_db.add(p)
    sessao_db.commit()
    return p


def _formulario(**mudancas):
    dados = dict(nome="Paciente Fictício", nascimento="1990-01-01", contato="(11) 90000-0000",
                 responsavel="", data_inicio="2024-01-01", status="ativo")
    return dados | mudancas


def test_tela_de_edicao_vem_preenchida(cliente, sessao_db):
    p = _paciente(sessao_db, responsavel="Responsável Fictício")
    html = cliente.get(f"/pacientes/{p.id}/editar").text
    assert "Editar paciente" in html
    assert 'value="Paciente Fictício"' in html and 'value="1990-01-01"' in html
    assert 'value="Responsável Fictício"' in html
    assert 'value="ativo" checked' in html
    assert f'action="/pacientes/{p.id}"' in html
    assert "O que cada status significa" in html
    assert "Histórico de Paciente" in html


def test_ficha_tem_o_botao_de_editar(cliente, sessao_db):
    p = _paciente(sessao_db)
    assert f'href="/pacientes/{p.id}/editar"' in cliente.get(f"/pacientes/{p.id}").text


@pytest.mark.parametrize("status", [StatusPaciente.ALTA, StatusPaciente.ARQUIVO, StatusPaciente.ATIVO])
def test_mudar_status(cliente, sessao_db, status):
    p = _paciente(sessao_db, status=StatusPaciente.ALTA if status == StatusPaciente.ATIVO else StatusPaciente.ATIVO)
    resposta = cliente.post(f"/pacientes/{p.id}", data=_formulario(status=status.value), follow_redirects=False)
    assert resposta.headers["location"] == f"/pacientes/{p.id}?aviso=paciente_editado"
    sessao_db.refresh(p)
    assert p.status == status
    assert "Cadastro atualizado." in cliente.get(resposta.headers["location"]).text


def test_corrigir_dados_do_cadastro(cliente, sessao_db):
    p = _paciente(sessao_db)
    cliente.post(f"/pacientes/{p.id}", data=_formulario(nome="  Paciente   Corrigido ", contato="(21) 98888-7777",
                                                        data_inicio="2023-05-10"))
    sessao_db.refresh(p)
    assert (p.nome, p.contato, p.data_inicio) == ("Paciente Corrigido", "(21) 98888-7777", date(2023, 5, 10))


def test_dar_alta_tira_dos_numeros_e_do_alerta_mas_guarda_as_sessoes(cliente, sessao_db):
    p = _paciente(sessao_db)
    sessao_db.add(Sessao(paciente_id=p.id, data_sessao=date(2025, 1, 10), observacao="Sessão fictícia."))
    sessao_db.commit()
    hoje = date.today()
    assert servicos.resumo(sessao_db, hoje).pacientes_ativos == 1
    assert [i.paciente.id for i in servicos.ativos_sem_sessao(sessao_db, hoje)] == [p.id]

    cliente.post(f"/pacientes/{p.id}", data=_formulario(status="alta"))
    sessao_db.expire_all()
    assert servicos.resumo(sessao_db, hoje).pacientes_ativos == 0
    assert servicos.ativos_sem_sessao(sessao_db, hoje) == []
    assert len(sessao_db.exec(select(Sessao)).all()) == 1  # nada foi apagado
    assert "Sessão fictícia." in cliente.get(f"/pacientes/{p.id}").text


def test_edicao_invalida_nao_salva_e_mostra_o_erro(cliente, sessao_db):
    p = _paciente(sessao_db)
    resposta = cliente.post(f"/pacientes/{p.id}", data=_formulario(nome="", status="alta"))
    assert resposta.status_code == 422
    assert "Informe o nome." in resposta.text
    assert 'value="alta" checked' in resposta.text  # mantém o que ela escolheu
    sessao_db.refresh(p)
    assert (p.nome, p.status) == ("Paciente Fictício", StatusPaciente.ATIVO)


def test_menor_de_idade_continua_exigindo_responsavel(cliente, sessao_db):
    p = _paciente(sessao_db, nascimento=date(2015, 1, 1), responsavel="Responsável Fictício")
    resposta = cliente.post(f"/pacientes/{p.id}", data=_formulario(nascimento="2015-01-01", responsavel=""))
    assert resposta.status_code == 422
    sessao_db.refresh(p)
    assert p.responsavel == "Responsável Fictício"


def test_status_inventado_e_recusado(cliente, sessao_db):
    p = _paciente(sessao_db)
    resposta = cliente.post(f"/pacientes/{p.id}", data=_formulario(status="apagado"))
    assert resposta.status_code == 422
    sessao_db.refresh(p)
    assert p.status == StatusPaciente.ATIVO


def test_editar_paciente_inexistente(cliente):
    assert cliente.get("/pacientes/999/editar").status_code == 404
    assert cliente.post("/pacientes/999", data=_formulario()).status_code == 404


def test_editar_exige_login(cliente_anonimo, sessao_db):
    p = _paciente(sessao_db)
    assert cliente_anonimo.get(f"/pacientes/{p.id}/editar", follow_redirects=False).status_code == 303
    cliente_anonimo.post(f"/pacientes/{p.id}", data=_formulario(status="arquivo"), follow_redirects=False)
    sessao_db.refresh(p)
    assert p.status == StatusPaciente.ATIVO
