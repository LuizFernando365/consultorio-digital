"""Preparação da sessão com IA local (ADR 0011) e anexos direto na tela de nova sessão."""

import json
from datetime import date, timedelta

import pytest
from sqlmodel import select

from app import preparo
from app.main import app
from app.models import Anexo, Paciente, PreparoSessao, Sessao
from tests.conftest import IAFalsa

HOJE = date.today()
PDF = b"%PDF-1.4 ficha fict\xc3\xadcia"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def _paciente(s, nome="Paciente Fictício"):
    p = Paciente(nome=nome, nascimento=date(1990, 1, 1), contato="(11) 90000-0000", data_inicio=date(2024, 1, 1))
    s.add(p)
    s.commit()
    return p


def _sessao(s, paciente, dias_atras=0, texto="Anotação fictícia."):
    sessao = Sessao(paciente_id=paciente.id, data_sessao=HOJE - timedelta(days=dias_atras), observacao=texto)
    s.add(sessao)
    s.commit()
    return sessao


def _form(paciente, **mudancas):
    return {"paciente_id": str(paciente.id), "data_sessao": HOJE.isoformat(), "origem": "atendimento",
            "observacao": "Sessão de teste."} | mudancas


# ---------- o pedido para a IA ----------

def test_pedido_leva_sessoes_em_ordem_e_resumo_anterior(sessao_db):
    p = _paciente(sessao_db, "Joana Fictícia da Silva")
    nova = _sessao(sessao_db, p, 0, "Falou do trabalho.")
    antiga = _sessao(sessao_db, p, 14, "Falou da mãe.")
    mensagens = preparo.montar_mensagens(p, [nova, antiga], "Resumo de antes.", HOJE)
    texto = mensagens[1]["content"]
    assert mensagens[0]["role"] == "system" and "Não invente" in mensagens[0]["content"]
    assert texto.index("Falou da mãe.") < texto.index("Falou do trabalho.")  # da mais antiga para a mais nova
    assert "Resumo de antes." in texto
    assert "Joana" in texto and "Silva" not in texto  # só o primeiro nome vai no pedido


def test_texto_muito_longo_e_cortado(sessao_db):
    p = _paciente(sessao_db)
    longa = _sessao(sessao_db, p, texto="a" * (preparo.LIMITE_TEXTO_SESSAO + 500))
    texto = preparo.montar_mensagens(p, [longa], None, HOJE)[1]["content"]
    assert "[…]" in texto and "a" * (preparo.LIMITE_TEXTO_SESSAO + 1) not in texto


def test_gerar_preparo_le_so_as_ultimas_sessoes_e_usa_resumo_anterior(sessao_db):
    p = _paciente(sessao_db)
    for dias in range(8, 0, -1):
        _sessao(sessao_db, p, dias, f"Sessão de {dias} dias atrás.")
    ia = IAFalsa()
    primeiro = preparo.gerar_preparo(sessao_db, p.id, ia)
    assert primeiro.resumo == "Resumo fictício número 1."
    assert primeiro.retomar == "Tema em aberto da última sessão"  # sem o "- " do começo
    assert primeiro.sugestoes == "Retomar o combinado"  # linha vazia descartada
    pedido = ia.pedidos[0][1]["content"]
    assert "Sessão de 1 dias atrás." in pedido and "Sessão de 8 dias atrás." not in pedido  # só as 5 últimas

    segundo = preparo.gerar_preparo(sessao_db, p.id, ia)
    assert "Resumo fictício número 1." in ia.pedidos[1][1]["content"]  # o resumo vai se atualizando
    assert preparo.preparo_atual(sessao_db, p.id).id == segundo.id


def test_sem_sessoes_nao_gera(sessao_db):
    ia = IAFalsa()
    assert preparo.gerar_preparo(sessao_db, _paciente(sessao_db).id, ia) is None
    assert ia.pedidos == []


def test_resposta_sem_resumo_e_falha(sessao_db):
    class IAMuda(IAFalsa):
        def gerar(self, mensagens, esquema):
            return {"resumo": " ", "retomar": [], "sugestoes": []}

    p = _paciente(sessao_db)
    _sessao(sessao_db, p)
    with pytest.raises(preparo.IAIndisponivel):
        preparo.gerar_preparo(sessao_db, p.id, IAMuda())


# ---------- o cliente do Ollama ----------

@pytest.mark.parametrize("endereco", ["https://api.exemplo.com", "http://192.168.0.10:11434", "http://ollama.com"])
def test_ollama_fora_deste_computador_e_recusado(endereco):
    with pytest.raises(ValueError):
        preparo.OllamaCliente(endereco, "gemma3:4b")


def test_ollama_desligado_fica_indisponivel():
    cliente = preparo.OllamaCliente("http://127.0.0.1:9", "gemma3:4b")  # porta onde nada atende
    assert cliente.disponivel() is False


def test_ollama_monta_o_pedido_certo(monkeypatch):
    enviados = []

    class Resposta:
        def __init__(self, corpo):
            self.corpo = corpo

        def __enter__(self):
            return self

        def __exit__(self, *erro):
            return False

        def read(self):
            return json.dumps(self.corpo).encode()

    def falso_urlopen(pedido, timeout):
        enviados.append(pedido)
        if pedido.full_url.endswith("/api/tags"):
            return Resposta({"models": [{"name": "gemma3:4b"}]})
        return Resposta({"message": {"content": json.dumps({"resumo": "ok", "retomar": [], "sugestoes": []})}})

    monkeypatch.setattr(preparo.urllib.request, "urlopen", falso_urlopen)
    cliente = preparo.OllamaCliente("http://127.0.0.1:11434", "gemma3:4b")
    assert cliente.disponivel()
    assert cliente.gerar([{"role": "user", "content": "x"}], preparo.ESQUEMA)["resumo"] == "ok"
    corpo = json.loads(enviados[-1].data)
    assert corpo["model"] == "gemma3:4b" and corpo["stream"] is False and corpo["format"] == preparo.ESQUEMA


# ---------- em segundo plano ----------

def test_preparador_guarda_a_falha_sem_derrubar_o_sistema(engine, sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p)
    preparador = preparo.Preparador(IAFalsa(erro=preparo.IAIndisponivel("Ollama fechado")), lambda: engine)
    assert preparador.agendar(p.id)
    preparador.esperar()
    assert "Ollama fechado" in preparador.falhas[p.id]
    assert not preparador.preparando(p.id)


def test_preparador_sem_ia_nao_agenda(engine):
    preparador = preparo.Preparador(IAFalsa(instalada=False), lambda: engine)
    assert preparador.agendar(1) is False


# ---------- telas ----------

def test_salvar_sessao_gera_nova_preparacao(cliente, sessao_db):
    p = _paciente(sessao_db)
    cliente.post("/sessoes", data=_form(p, observacao="Primeira sessão fictícia."))
    app.state.preparador.esperar()
    atual = preparo.preparo_atual(sessao_db, p.id)
    assert atual is not None and atual.usada_na_sessao_id is None
    assert "Primeira sessão fictícia." in app.state.preparador.ia.pedidos[-1][1]["content"]


def test_preparacao_na_tela_vai_junto_com_a_sessao_e_uma_nova_e_gerada(cliente, sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p, 7)
    usada = preparo.gerar_preparo(sessao_db, p.id, IAFalsa())

    html = cliente.get(f"/sessoes/preparo?paciente_id={p.id}").text
    assert "Preparação da sessão" in html and f'name="preparo_id" value="{usada.id}"' in html

    cliente.post("/sessoes", data=_form(p, preparo_id=str(usada.id)))
    app.state.preparador.esperar()
    sessao_db.expire_all()
    nova_sessao = sessao_db.exec(select(Sessao).where(Sessao.data_sessao == HOJE)).one()
    assert sessao_db.get(PreparoSessao, usada.id).usada_na_sessao_id == nova_sessao.id
    seguinte = preparo.preparo_atual(sessao_db, p.id)
    assert seguinte.id != usada.id and seguinte.usada_na_sessao_id is None  # sempre uma nova
    # a ficha mostra a preparação usada junto da sessão
    assert "Preparação usada nesta sessão" in cliente.get(f"/pacientes/{p.id}").text


def test_preparacao_de_outro_paciente_nao_e_ligada(cliente, sessao_db):
    ana, bia = _paciente(sessao_db, "Ana Fictícia"), _paciente(sessao_db, "Bia Fictícia")
    _sessao(sessao_db, bia)
    da_bia = preparo.gerar_preparo(sessao_db, bia.id, IAFalsa())
    cliente.post("/sessoes", data=_form(ana, preparo_id=str(da_bia.id)))
    sessao_db.refresh(da_bia)
    assert da_bia.usada_na_sessao_id is None


def test_tela_de_preparo_nos_varios_casos(cliente, sessao_db):
    p = _paciente(sessao_db, "Carla Fictícia")
    assert "Escolha o paciente" in cliente.get("/sessoes/preparo").text
    assert "Primeira sessão" in cliente.get(f"/sessoes/preparo?paciente_id={p.id}").text
    _sessao(sessao_db, p)
    assert "Preparar agora" in cliente.get(f"/sessoes/preparo?paciente_id={p.id}").text
    app.state.preparador.ia.instalada = False
    assert "não instalada" in cliente.get(f"/sessoes/preparo?paciente_id={p.id}").text


def test_botao_preparar_agora(cliente, sessao_db):
    p = _paciente(sessao_db)
    _sessao(sessao_db, p)
    assert cliente.post(f"/pacientes/{p.id}/preparo").status_code == 200
    app.state.preparador.esperar()
    html = cliente.get(f"/sessoes/preparo?paciente_id={p.id}").text
    assert "Resumo fictício número 1." in html and "Retomar o combinado" in html


def test_preparacao_ja_usada_nao_vai_de_novo(cliente, sessao_db):
    p = _paciente(sessao_db)
    sessao = _sessao(sessao_db, p)
    usada = preparo.gerar_preparo(sessao_db, p.id, IAFalsa())
    preparo.ligar_a_sessao(sessao_db, usada.id, sessao)
    html = cliente.get(f"/sessoes/preparo?paciente_id={p.id}").text
    assert "já foi usada" in html and 'name="preparo_id"' not in html


def test_nova_sessao_tem_area_de_preparo_acima_da_observacao(cliente):
    html = cliente.get("/sessoes/nova").text
    assert html.index('hx-get="/sessoes/preparo"') < html.index('id="observacao"')


# ---------- anexos na nova sessão ----------

def test_anexar_fotos_da_ficha_ao_registrar(cliente, sessao_db):
    p = _paciente(sessao_db)
    arquivos = [("arquivos", ("ficha1.pdf", PDF, "application/pdf")), ("arquivos", ("ficha2.png", PNG, "image/png"))]
    r = cliente.post("/sessoes", data=_form(p, origem="migrado_papel"), files=arquivos, follow_redirects=False)
    assert r.status_code == 303
    sessao = sessao_db.exec(select(Sessao)).one()
    anexos = sessao_db.exec(select(Anexo).order_by(Anexo.id)).all()
    assert [(a.nome, a.sessao_id) for a in anexos] == [("ficha1.pdf", sessao.id), ("ficha2.png", sessao.id)]


def test_sem_arquivo_escolhido_salva_normal(cliente, sessao_db):
    p = _paciente(sessao_db)
    vazio = [("arquivos", ("", b"", "application/octet-stream"))]  # o que o navegador manda sem arquivo
    assert cliente.post("/sessoes", data=_form(p), files=vazio, follow_redirects=False).status_code == 303
    assert sessao_db.exec(select(Anexo)).first() is None


def test_arquivo_invalido_nao_salva_nada_e_mantem_o_texto(cliente, sessao_db):
    p = _paciente(sessao_db)
    arquivos = [("arquivos", ("ok.pdf", PDF, "application/pdf")), ("arquivos", ("virus.exe", b"MZ\x90\x00", "application/pdf"))]
    r = cliente.post("/sessoes", data=_form(p, observacao="Texto que não pode sumir."), files=arquivos)
    assert r.status_code == 422
    assert "virus.exe" in r.text and "Só é possível anexar PDF, JPG ou PNG." in r.text
    assert "Texto que não pode sumir." in r.text
    assert sessao_db.exec(select(Sessao)).first() is None and sessao_db.exec(select(Anexo)).first() is None


def test_erro_em_outro_campo_avisa_para_escolher_arquivos_de_novo(cliente, sessao_db):
    p = _paciente(sessao_db)
    r = cliente.post("/sessoes", data=_form(p, observacao=""), files=[("arquivos", ("f.pdf", PDF, "application/pdf"))])
    assert r.status_code == 422 and "escolha-os de novo" in r.text


def test_encerrar_cancela_a_fila_e_espera_a_geracao(engine, sessao_db):
    import threading

    liberar, comecou = threading.Event(), threading.Event()

    class IALenta(IAFalsa):
        def gerar(self, mensagens, esquema):
            comecou.set()
            liberar.wait(5)
            return super().gerar(mensagens, esquema)

    ana, bia = _paciente(sessao_db, "Ana Fictícia"), _paciente(sessao_db, "Bia Fictícia")
    _sessao(sessao_db, ana)
    _sessao(sessao_db, bia)
    ia = IALenta()
    preparador = preparo.Preparador(ia, lambda: engine)
    preparador.agendar(ana.id)
    assert comecou.wait(5)  # a da Ana já está sendo gerada
    preparador.agendar(bia.id)  # fica na fila
    threading.Timer(0.3, liberar.set).start()
    preparador.encerrar()
    assert len(ia.pedidos) == 1  # a da Ana terminou; a da Bia foi cancelada
    assert not preparador.preparando(bia.id)
    assert preparador.agendar(bia.id)  # depois de encerrar, ainda aceita pedidos
    preparador.esperar()


def test_limpa_pedaco_solto_no_fim_do_resumo():
    # Caso visto com o gemma3:4b de verdade: sobrou '”, 30/11/2026.' depois do último ponto.
    sujo = "Tem dormido melhor após a respiração (30/11/2026).”, 30/11/2026. "
    assert preparo._limpar(sujo) == "Tem dormido melhor após a respiração (30/11/2026)."
    # Texto normal, inclusive com citação entre aspas, não é mexido.
    normal = 'Disse que "ninguém escuta" (09/11/2026). Dormiu melhor.'
    assert preparo._limpar(normal) == normal


def test_instrucoes_pedem_combinados_primeiro_com_data():
    assert "combinado para a próxima sessão" in preparo.INSTRUCOES
