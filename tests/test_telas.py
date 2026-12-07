"""As telas abrem e os formulários salvam (ou recusam) corretamente."""

from datetime import date, timedelta

from sqlmodel import select

from app.models import OrigemSessao, Paciente, Sessao


def _criar_paciente(sessao_db, nome="Clara Fictícia"):
    p = Paciente(nome=nome, nascimento=date(1985, 2, 3), contato="(11) 91111-2222", data_inicio=date(2021, 1, 1))
    sessao_db.add(p)
    sessao_db.commit()
    return p


def test_telas_abrem(cliente, sessao_db):
    p = _criar_paciente(sessao_db)
    for caminho in ["/", "/pacientes", "/pacientes?status=todos", "/pacientes/novo",
                    f"/pacientes/{p.id}", "/sessoes/nova", f"/sessoes/nova?paciente_id={p.id}"]:
        assert cliente.get(caminho).status_code == 200, caminho
    assert cliente.get("/static/css/estilo.css").status_code == 200


def test_painel_mostra_blocos_principais(cliente):
    html = cliente.get("/").text
    for texto in ["Sem sessão há mais de 30 dias", "Sessões por semana", "Registrar sessão", "Com sessão"]:
        assert texto in html


def test_clicar_num_dia_mostra_as_sessoes_dele(cliente, sessao_db):
    p = _criar_paciente(sessao_db)
    dia = date.today() - timedelta(days=3)
    sessao_db.add(Sessao(paciente_id=p.id, data_sessao=dia, observacao="Texto."))
    sessao_db.commit()
    html = cliente.get(f"/painel/agenda?mes={dia:%Y-%m}&dia={dia.isoformat()}").text
    assert "Clara Fictícia" in html
    assert 'id="agenda"' in html


def test_cadastrar_paciente(cliente, sessao_db):
    resposta = cliente.post("/pacientes", data={
        "nome": "  Bruno   Fictício ", "nascimento": "1990-04-10", "contato": "(21) 98888-7777",
        "responsavel": "", "data_inicio": "2026-01-15",
    }, follow_redirects=False)
    assert resposta.status_code == 303
    paciente = sessao_db.exec(select(Paciente)).one()
    assert paciente.nome == "Bruno Fictício"  # espaços extras removidos
    assert resposta.headers["location"] == f"/pacientes/{paciente.id}?aviso=paciente"


def test_menor_sem_responsavel_e_recusado(cliente, sessao_db):
    menor = (date.today() - timedelta(days=10 * 365)).isoformat()
    resposta = cliente.post("/pacientes", data={
        "nome": "Criança Fictícia", "nascimento": menor, "contato": "(11) 9", "data_inicio": "2026-01-01",
    })
    assert resposta.status_code == 422
    assert "informe o responsável" in resposta.text
    assert sessao_db.exec(select(Paciente)).all() == []


def test_registrar_sessao_migrada_do_papel(cliente, sessao_db):
    p = _criar_paciente(sessao_db)
    resposta = cliente.post("/sessoes", data={
        "paciente_id": str(p.id), "data_sessao": "2015-08-20", "origem": "migrado_papel",
        "observacao": "Ficha antiga digitada.",
    }, follow_redirects=False)
    assert resposta.status_code == 303
    sessao = sessao_db.exec(select(Sessao)).one()
    assert sessao.data_sessao == date(2015, 8, 20)
    assert sessao.origem == OrigemSessao.MIGRADO_PAPEL
    assert "Ficha antiga digitada." in cliente.get(f"/pacientes/{p.id}").text


def test_sessao_no_futuro_e_recusada(cliente, sessao_db):
    p = _criar_paciente(sessao_db)
    amanha = (date.today() + timedelta(days=1)).isoformat()
    resposta = cliente.post("/sessoes", data={"paciente_id": str(p.id), "data_sessao": amanha, "observacao": "x"})
    assert resposta.status_code == 422
    assert "não pode ser no futuro" in resposta.text
    assert sessao_db.exec(select(Sessao)).all() == []


def test_busca_e_parecidos(cliente, sessao_db):
    _criar_paciente(sessao_db, "José Fictício")
    assert "José Fictício" in cliente.get("/pacientes?busca=jose&status=todos").text
    assert "José Fictício" in cliente.get("/pacientes/semelhantes?nome=JOSE").text


def test_ultimas_sessoes_do_paciente(cliente, sessao_db):
    p = _criar_paciente(sessao_db)
    sessao_db.add(Sessao(paciente_id=p.id, data_sessao=date(2026, 3, 9), observacao="Texto."))
    sessao_db.commit()
    assert "09/03/2026" in cliente.get(f"/sessoes/recentes?paciente_id={p.id}").text


def test_paciente_inexistente_da_404(cliente):
    assert cliente.get("/pacientes/9999").status_code == 404
