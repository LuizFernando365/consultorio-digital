"""CPF e endereço do paciente: campos separados e opcionais no cadastro, na edição e na ficha."""

from datetime import date

import pytest
from sqlmodel import select

from app import cadastro
from app.models import Paciente

CPF = "529.982.247-25"  # número fictício que passa na conta dos dígitos
ENDERECO = dict(cep="01310-100", logradouro="Rua Fictícia", numero="123", complemento="Apto 4",
                bairro="Bairro Inventado", cidade="Campinas", uf="SP")


def _formulario(**mudancas):
    dados = dict(nome="Paciente Fictício", nascimento="1990-01-01", contato="(11) 90000-0000",
                 responsavel="", data_inicio="2024-01-01")
    return dados | mudancas


def _paciente(sessao_db, **campos):
    p = Paciente(**(dict(nome="Paciente Fictício", nascimento=date(1990, 1, 1), contato="(11) 90000-0000",
                         data_inicio=date(2024, 1, 1)) | campos))
    sessao_db.add(p)
    sessao_db.commit()
    return p


# ---------- CPF ----------

@pytest.mark.parametrize("texto, valido", [
    ("52998224725", True), ("529.982.247-25", True), ("52998224724", False),
    ("11111111111", False), ("1234567890", False), ("", False),
])
def test_conferencia_do_cpf(texto, valido):
    assert cadastro.cpf_valido(cadastro.so_digitos(texto)) is valido


def test_formatar():
    assert cadastro.formatar_cpf("52998224725") == CPF
    assert cadastro.formatar_cep("01310100") == "01310-100"


def test_cadastrar_com_cpf_e_endereco(cliente, sessao_db):
    resposta = cliente.post("/pacientes", data=_formulario(cpf=CPF, **ENDERECO), follow_redirects=False)
    assert resposta.status_code == 303
    p = sessao_db.exec(select(Paciente)).one()
    assert (p.cpf, p.cep, p.logradouro, p.numero, p.complemento, p.bairro, p.cidade, p.uf) == (
        "52998224725", "01310100", "Rua Fictícia", "123", "Apto 4", "Bairro Inventado", "Campinas", "SP")
    html = cliente.get(resposta.headers["location"]).text
    assert CPF in html
    assert "Rua Fictícia, 123, Apto 4" in html and "Bairro Inventado — Campinas/SP" in html and "CEP 01310-100" in html


def test_tudo_opcional(cliente, sessao_db):
    resposta = cliente.post("/pacientes", data=_formulario(cpf=" ", cep="", uf=""), follow_redirects=False)
    assert resposta.status_code == 303
    p = sessao_db.exec(select(Paciente)).one()
    assert (p.cpf, p.cep, p.logradouro, p.uf) == (None, None, None, None)
    ficha = cliente.get(f"/pacientes/{p.id}").text.split("<dl")[1].split("</dl>")[0]
    assert "Endereço" not in ficha and "CPF" not in ficha


def test_cpf_invalido_volta_com_tudo_preenchido(cliente, sessao_db):
    resposta = cliente.post("/pacientes", data=_formulario(cpf="529.982.247-24", **ENDERECO))
    assert resposta.status_code == 422
    assert "CPF inválido" in resposta.text
    assert 'value="529.982.247-24"' in resposta.text and 'value="Rua Fictícia"' in resposta.text
    assert '<option value="SP" selected>' in resposta.text
    assert sessao_db.exec(select(Paciente)).all() == []


def test_cpf_repetido_mostra_quem_ja_tem(cliente, sessao_db):
    _paciente(sessao_db, nome="Outra Pessoa Fictícia", cpf="52998224725")
    resposta = cliente.post("/pacientes", data=_formulario(cpf=CPF))
    assert resposta.status_code == 422
    assert "Este CPF já está no cadastro de Outra Pessoa Fictícia." in resposta.text


@pytest.mark.parametrize("campo, valor, mensagem", [
    ("cep", "1234", "O CEP tem 8 números."),
    ("uf", "XX", "Escolha o estado na lista."),
    ("numero", "12345678901", "Use até 10 caracteres."),
    ("cidade", "Cidade Inventada", "Escolha o estado primeiro."),
])
def test_endereco_invalido(cliente, campo, valor, mensagem):
    resposta = cliente.post("/pacientes", data=_formulario(**{campo: valor}))
    assert resposta.status_code == 422 and mensagem in resposta.text


def test_estado_e_lista_e_bairro_sugere_os_ja_usados(cliente, sessao_db):
    _paciente(sessao_db, bairro="Bairro Inventado", cidade="Cidade Teste")
    html = cliente.get("/pacientes/novo").text
    assert '<select name="uf"' in html and '<option value="SP">São Paulo</option>' in html
    assert 'list="lista-bairros"' in html and '<option value="Bairro Inventado">' in html
    assert '<select name="cidade" id="cidade"' in html


def test_editar_cpf_e_endereco(cliente, sessao_db):
    p = _paciente(sessao_db, cpf="52998224725", logradouro="Rua Antiga", uf="RJ")
    html = cliente.get(f"/pacientes/{p.id}/editar").text
    assert f'value="{CPF}"' in html and 'value="Rua Antiga"' in html and '<option value="RJ" selected>' in html

    cliente.post(f"/pacientes/{p.id}", data=_formulario(status="ativo", cpf=CPF, **ENDERECO))
    sessao_db.refresh(p)
    assert (p.cpf, p.logradouro, p.uf) == ("52998224725", "Rua Fictícia", "SP")  # o próprio CPF não conta como repetido

    cliente.post(f"/pacientes/{p.id}", data=_formulario(status="ativo"))
    sessao_db.refresh(p)
    assert (p.cpf, p.logradouro, p.uf) == (None, None, None)


def test_cidade_so_da_lista_do_estado(cliente):
    resposta = cliente.post("/pacientes", data=_formulario(uf="SP", cidade="Cidade Inventada"))
    assert resposta.status_code == 422 and "Escolha a cidade na lista." in resposta.text
    resposta = cliente.post("/pacientes", data=_formulario(uf="RJ", cidade="Campinas"))
    assert resposta.status_code == 422 and "Escolha a cidade na lista." in resposta.text


def test_cidades_mudam_com_o_estado(cliente):
    html = cliente.get("/pacientes/cidades?uf=SP").text
    assert '<option value="Campinas">' in html and "Rio de Janeiro" not in html
    assert "Escolha o estado primeiro" not in html
    assert "Escolha o estado primeiro" in cliente.get("/pacientes/cidades").text


def test_lista_de_municipios_completa():
    assert len(cadastro.MUNICIPIOS) == 27
    assert sum(len(v) for v in cadastro.MUNICIPIOS.values()) == 5571
    assert "Abadia de Goiás" in cadastro.cidades_da_uf("GO")


def test_cidade_do_estado_salva_e_volta_selecionada(cliente, sessao_db):
    cliente.post("/pacientes", data=_formulario(uf="SP", cidade="Campinas"), follow_redirects=False)
    p = sessao_db.exec(select(Paciente)).one()
    assert p.cidade == "Campinas"
    assert '<option value="Campinas" selected>' in cliente.get(f"/pacientes/{p.id}/editar").text


def test_estado_vem_antes_da_cidade_e_cep_aceita_mascara(cliente, sessao_db):
    html = cliente.get("/pacientes/novo").text
    assert html.index('name="uf"') < html.index('name="cidade"')  # a cidade depende do estado
    assert 'name="cep"' in html and 'spellcheck="false"' in html
    resposta = cliente.post("/pacientes", data=_formulario(cep="01310-100", uf="SP", cidade="Campinas"), follow_redirects=False)
    assert resposta.status_code == 303
    assert sessao_db.exec(select(Paciente)).one().cep == "01310100"
