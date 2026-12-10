"""Endereço do paciente: campo opcional no cadastro, na edição e na ficha."""

from datetime import date

from sqlmodel import select

from app.models import Paciente

ENDERECO = "Rua Fictícia, 123, Bairro Inventado, Cidade Teste"


def _formulario(**mudancas):
    dados = dict(nome="Paciente Fictício", nascimento="1990-01-01", contato="(11) 90000-0000",
                 responsavel="", data_inicio="2024-01-01")
    return dados | mudancas


def test_cadastro_tem_o_campo_de_endereco(cliente):
    assert 'name="endereco"' in cliente.get("/pacientes/novo").text


def test_cadastrar_com_endereco(cliente, sessao_db):
    resposta = cliente.post("/pacientes", data=_formulario(endereco=f"  {ENDERECO}  "), follow_redirects=False)
    assert resposta.status_code == 303
    p = sessao_db.exec(select(Paciente)).one()
    assert p.endereco == ENDERECO
    assert ENDERECO in cliente.get(resposta.headers["location"]).text


def test_endereco_e_opcional(cliente, sessao_db):
    resposta = cliente.post("/pacientes", data=_formulario(endereco="   "), follow_redirects=False)
    assert resposta.status_code == 303
    p = sessao_db.exec(select(Paciente)).one()
    assert p.endereco is None
    assert "Endereço" not in cliente.get(f"/pacientes/{p.id}").text.split("<dl")[1].split("</dl>")[0]


def test_endereco_volta_preenchido_quando_ha_erro(cliente):
    resposta = cliente.post("/pacientes", data=_formulario(nome="", endereco=ENDERECO))
    assert resposta.status_code == 422
    assert f'value="{ENDERECO}"' in resposta.text


def test_editar_endereco(cliente, sessao_db):
    p = Paciente(nome="Paciente Fictício", nascimento=date(1990, 1, 1), contato="(11) 90000-0000",
                 data_inicio=date(2024, 1, 1), endereco="Endereço Antigo, 1")
    sessao_db.add(p)
    sessao_db.commit()
    assert 'value="Endereço Antigo, 1"' in cliente.get(f"/pacientes/{p.id}/editar").text

    cliente.post(f"/pacientes/{p.id}", data=_formulario(status="ativo", endereco=ENDERECO))
    sessao_db.refresh(p)
    assert p.endereco == ENDERECO

    cliente.post(f"/pacientes/{p.id}", data=_formulario(status="ativo", endereco=""))
    sessao_db.refresh(p)
    assert p.endereco is None
