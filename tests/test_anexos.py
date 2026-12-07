"""Anexos (requisito 5, ADR 0007): PDF, JPG e PNG dentro do banco criptografado."""

from datetime import date

import pytest
from sqlmodel import select

from app import anexos
from app.models import Anexo, AnexoConteudo, Paciente, Sessao

PDF = b"%PDF-1.4\n% documento ficticio\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 50


def _paciente(sessao_db, nome="Paciente Fictício"):
    p = Paciente(nome=nome, nascimento=date(1990, 1, 1), contato="(11) 90000-0000", data_inicio=date(2024, 1, 1))
    sessao_db.add(p)
    sessao_db.commit()
    return p


def _sessao(sessao_db, paciente, dia=date(2025, 3, 10)):
    s = Sessao(paciente_id=paciente.id, data_sessao=dia, observacao="Sessão fictícia.")
    sessao_db.add(s)
    sessao_db.commit()
    return s


def _enviar(cliente, paciente, conteudo, nome="laudo.pdf", sessao_id=""):
    return cliente.post(f"/pacientes/{paciente.id}/anexos", files={"arquivo": (nome, conteudo)},
                        data={"sessao_id": str(sessao_id)}, follow_redirects=False)


# ---------- regras ----------

@pytest.mark.parametrize("conteudo, tipo", [(PDF, "application/pdf"), (PNG, "image/png"), (JPG, "image/jpeg")])
def test_tipo_e_detectado_pelo_conteudo(conteudo, tipo):
    assert anexos.detectar_tipo(conteudo) == tipo


def test_arquivo_renomeado_para_pdf_e_recusado():
    assert anexos.detectar_tipo(b"MZ\x90\x00 programa") is None  # um .exe com nome de .pdf


@pytest.mark.parametrize("nome, esperado", [
    (r"C:\Users\fulana\Documentos\laudo.pdf", "laudo.pdf"),
    ("../../segredo.png", "segredo.png"),
    ("ficha\x00\n.jpg", "ficha.jpg"),
    ("", "anexo"),
    (None, "anexo"),
])
def test_nome_do_arquivo_fica_seguro(nome, esperado):
    assert anexos.nome_seguro(nome) == esperado


def test_tamanho_legivel():
    assert anexos.tamanho_legivel(2048) == "2 KB"
    assert anexos.tamanho_legivel(3 * 1024 * 1024 + 300_000) == "3,3 MB"


# ---------- enviar e abrir ----------

def test_anexar_ao_paciente_e_abrir(cliente, sessao_db):
    p = _paciente(sessao_db)
    resposta = _enviar(cliente, p, PDF)
    assert resposta.headers["location"] == f"/pacientes/{p.id}?aviso=anexo#anexos"

    anexo = sessao_db.exec(select(Anexo)).one()
    assert (anexo.nome, anexo.tipo, anexo.tamanho, anexo.sessao_id) == ("laudo.pdf", "application/pdf", len(PDF), None)

    aberto = cliente.get(f"/anexos/{anexo.id}")
    assert aberto.content == PDF
    assert aberto.headers["content-type"] == "application/pdf"
    assert aberto.headers["cache-control"] == "no-store"
    assert aberto.headers["x-content-type-options"] == "nosniff"

    html = cliente.get(f"/pacientes/{p.id}?aviso=anexo").text
    assert "Anexo salvo." in html and "laudo.pdf" in html and "Do paciente" in html


def test_anexar_a_uma_sessao_aparece_no_historico(cliente, sessao_db):
    p = _paciente(sessao_db)
    s = _sessao(sessao_db, p)
    _enviar(cliente, p, JPG, nome="desenho.jpg", sessao_id=s.id)
    anexo = sessao_db.exec(select(Anexo)).one()
    assert anexo.sessao_id == s.id
    html = cliente.get(f"/pacientes/{p.id}").text
    assert "Sessão de 10/03/2025" in html
    assert f'class="chip-anexo" href="/anexos/{anexo.id}"' in html


@pytest.mark.parametrize("conteudo, nome, erro", [
    (b"", "vazio.pdf", "vazio"),
    (b"MZ\x90\x00 programa", "virus.pdf", "tipo"),
    (b"texto simples", "nota.txt", "tipo"),
])
def test_arquivo_invalido_e_recusado(cliente, sessao_db, conteudo, nome, erro):
    p = _paciente(sessao_db)
    resposta = _enviar(cliente, p, conteudo, nome=nome)
    assert resposta.headers["location"] == f"/pacientes/{p.id}?erro_anexo={erro}#anexos"
    assert sessao_db.exec(select(Anexo)).all() == []
    assert anexos.ERROS[erro] in cliente.get(f"/pacientes/{p.id}?erro_anexo={erro}").text


def test_arquivo_grande_demais_e_recusado(cliente, sessao_db, monkeypatch):
    monkeypatch.setattr(anexos, "LIMITE_BYTES", 100)
    p = _paciente(sessao_db)
    resposta = _enviar(cliente, p, PDF + b"x" * 200)
    assert "erro_anexo=grande" in resposta.headers["location"]
    assert sessao_db.exec(select(Anexo)).all() == []


def test_nao_anexa_em_sessao_de_outro_paciente(cliente, sessao_db):
    ana, beto = _paciente(sessao_db, "Ana Fictícia"), _paciente(sessao_db, "Beto Fictício")
    sessao_do_beto = _sessao(sessao_db, beto)
    resposta = _enviar(cliente, ana, PDF, sessao_id=sessao_do_beto.id)
    assert "erro_anexo=sessao" in resposta.headers["location"]
    assert sessao_db.exec(select(Anexo)).all() == []


def test_anexo_inexistente_da_404(cliente):
    assert cliente.get("/anexos/999").status_code == 404


def test_anexos_exigem_login(cliente_anonimo, sessao_db):
    p = _paciente(sessao_db)
    assert _enviar(cliente_anonimo, p, PDF).headers["location"] == "/entrar"
    assert sessao_db.exec(select(Anexo)).all() == []
    assert cliente_anonimo.get("/anexos/1", follow_redirects=False).status_code == 303


def test_conteudo_fica_no_banco_e_nao_em_pasta(cliente, sessao_db, caminho_db):
    p = _paciente(sessao_db)
    _enviar(cliente, p, PNG, nome="foto.png")
    guardado = sessao_db.exec(select(AnexoConteudo)).one()
    assert guardado.dados == PNG
    # nenhum arquivo novo ao lado do banco (só o próprio banco)
    assert [f.name for f in caminho_db.parent.iterdir() if f.is_file() and not f.name.startswith("teste.db")] == []


# ---------- remover (apaga de vez) ----------

def test_remover_apaga_de_vez(cliente, sessao_db):
    p = _paciente(sessao_db)
    _enviar(cliente, p, PDF, nome="enviado-por-engano.pdf")
    anexo_id = sessao_db.exec(select(Anexo)).one().id

    resposta = cliente.post(f"/anexos/{anexo_id}/remover", follow_redirects=False)
    assert resposta.headers["location"] == f"/pacientes/{p.id}?aviso=anexo_removido#anexos"
    sessao_db.expire_all()
    assert sessao_db.exec(select(Anexo)).all() == []
    assert sessao_db.exec(select(AnexoConteudo)).all() == []
    assert cliente.get(f"/anexos/{anexo_id}").status_code == 404
    html = cliente.get(f"/pacientes/{p.id}?aviso=anexo_removido").text
    assert "Anexo apagado." in html and "enviado-por-engano.pdf" not in html


def test_remover_pede_confirmacao_mesmo_com_apostrofo_no_nome(cliente, sessao_db):
    p = _paciente(sessao_db)
    _enviar(cliente, p, PDF, nome="ficha d'Ana.pdf")
    html = cliente.get(f"/pacientes/{p.id}").text
    assert 'onsubmit="return confirm(this.dataset.confirmar)"' in html
    assert 'data-confirmar="Apagar “ficha d&#39;Ana.pdf” de vez?' in html  # apóstrofo não quebra o JavaScript


def test_remover_nao_mexe_nos_outros_anexos(cliente, sessao_db):
    p = _paciente(sessao_db)
    _enviar(cliente, p, PDF, nome="fica.pdf")
    _enviar(cliente, p, PNG, nome="sai.png")
    sai = sessao_db.exec(select(Anexo).where(Anexo.nome == "sai.png")).one()
    cliente.post(f"/anexos/{sai.id}/remover")
    sessao_db.expire_all()
    assert [a.nome for a in sessao_db.exec(select(Anexo))] == ["fica.pdf"]


def test_remover_exige_login(cliente_anonimo):
    assert cliente_anonimo.post("/anexos/1/remover", follow_redirects=False).headers["location"] == "/entrar"


def test_remover_anexo_inexistente_da_404(cliente):
    assert cliente.post("/anexos/999/remover").status_code == 404


def test_banco_sobrescreve_o_que_foi_apagado(engine):
    with engine.connect() as conexao:
        assert conexao.exec_driver_sql("PRAGMA secure_delete").scalar() == 1
