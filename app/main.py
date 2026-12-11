"""Servidor web. Rodar com: .venv\\Scripts\\uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask
from starlette.datastructures import UploadFile as StarletteUploadFile
from sqlmodel import Session, select

from app import acesso, anexos, backup, cadastro, config, contas, ditado, financeiro, migracao, preparo, servicos
from app.db import engine_padrao, obter_sessao
from app.models import (ContaFinanceira, EntradaConta, Lancamento, EventoAcesso, OrigemSessao, Paciente, Sessao,
                        StatusPaciente, StatusPagamento, Transferencia, Usuaria)

PASTA = Path(__file__).parent


@asynccontextmanager
async def ao_abrir(app_: FastAPI):
    """Antes de atender a primeira tela: cria ou atualiza o banco (ADR 0009)."""
    app_.state.preparar_banco()
    yield
    app_.state.preparador.encerrar()  # nenhuma preparação mexe no banco depois de fechado (ADR 0011)


app = FastAPI(title="Consultório Digital", lifespan=ao_abrir)
app.state.preparar_banco = lambda: migracao.atualizar_banco(engine_padrao(), config.pasta_backups())
app.state.encerrar = None  # o app.abrir troca por uma função que para o servidor (ADR 0015)
app.mount("/static", StaticFiles(directory=PASTA / "static"), name="static")
app.state.sessoes = acesso.Sessoes(config.minutos_inatividade())
app.state.transcritor = ditado.TranscritorWhisper(config.caminho_modelo_ditado())
app.state.preparador = preparo.Preparador(
    preparo.OllamaCliente(config.endereco_ollama(), config.modelo_preparo()), engine_padrao)
telas = Jinja2Templates(directory=PASTA / "templates")

Banco = Annotated[Session, Depends(obter_sessao)]

# ---------- formatação usada nos templates ----------

DIAS_EXTENSO = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def data_br(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def data_extenso(d: date) -> str:
    return f"{DIAS_EXTENSO[d.weekday()]}, {d.day} de {servicos.MESES[d.month - 1].lower()} de {d.year}"


def datahora_local(dt: datetime) -> str:
    """O banco guarda em UTC; a tela mostra no horário do computador."""
    return dt.astimezone().strftime("%d/%m/%Y às %H:%M")


def iniciais(nome: str) -> str:
    partes = nome.split()
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper()


telas.env.filters.update(
    data_br=data_br,
    data_extenso=data_extenso,
    datahora=datahora_local,
    iniciais=iniciais,
    idade=lambda nascimento: servicos.idade(nascimento, date.today()),
    tamanho=anexos.tamanho_legivel,
    reais=financeiro.reais,
    valor_campo=financeiro.valor_para_campo,
    reais_sinal=financeiro.reais_com_sinal,
    cpf=cadastro.formatar_cpf,
)
telas.env.globals.update(
    MESES=servicos.MESES,
    DIAS_SEMANA=servicos.DIAS_SEMANA,
    ORIGEM_ROTULO=servicos.ORIGEM_ROTULO,
    ROTULO_TIPO=anexos.ROTULO_TIPO,
    STATUS_ROTULO=servicos.STATUS_ROTULO,
    StatusPaciente=StatusPaciente,
    timedelta=timedelta,
    OrigemSessao=OrigemSessao,
    StatusPagamento=StatusPagamento,
    UFS=cadastro.UFS,
    linhas_endereco=cadastro.linhas_endereco,
)


def ler_data(texto: str | None) -> date | None:
    try:
        return date.fromisoformat(texto) if texto else None
    except ValueError:
        return None


def ler_mes(texto: str | None, padrao: date) -> date:
    try:
        return date.fromisoformat(f"{texto}-01") if texto else padrao.replace(day=1)
    except ValueError:
        return padrao.replace(day=1)


def tela(request: Request, arquivo: str, status_code: int = 200, **contexto) -> HTMLResponse:
    contexto.setdefault("hoje", date.today())
    contexto.setdefault("nome_usuaria", getattr(request.state, "nome_usuaria", "") or config.nome_usuaria())
    contexto.setdefault("limite_inatividade", request.app.state.sessoes.limite)
    return telas.TemplateResponse(request, arquivo, contexto, status_code=status_code)


# ---------- login (ADR 0004) ----------

ROTAS_LIVRES = {"/entrar", "/primeiro-acesso", "/saude"}
VOLTAR_AO_LOGIN = "/entrar?motivo=expirou"


@app.middleware("http")
async def exigir_login(request: Request, call_next):
    """Porteiro: toda rota exige login, menos as livres. Protegido por padrão."""
    caminho = request.url.path
    if caminho in ROTAS_LIVRES or caminho.startswith("/static/"):
        return await call_next(request)
    codigo = request.cookies.get(acesso.COOKIE)
    nome = request.app.state.sessoes.usar(codigo)
    if nome is None:
        destino = VOLTAR_AO_LOGIN if codigo else "/entrar"
        if request.headers.get("HX-Request"):
            # Pedido do HTMX (pedaço de tela): manda o navegador inteiro para o login.
            return Response(status_code=401, headers={"HX-Redirect": destino})
        return RedirectResponse(destino, status_code=303)
    request.state.nome_usuaria = nome
    return await call_next(request)


def _usuaria(s: Session) -> Usuaria | None:
    return s.exec(select(Usuaria)).first()


def _entrar_e_ir_para_inicio(request: Request, nome: str) -> RedirectResponse:
    resposta = RedirectResponse("/", status_code=303)
    codigo = request.app.state.sessoes.abrir(nome)
    # httponly: o JavaScript da página não lê o cookie. samesite=strict: outro site não o usa.
    resposta.set_cookie(acesso.COOKIE, codigo, httponly=True, samesite="strict", path="/")
    return resposta


@app.get("/entrar", response_class=HTMLResponse)
def tela_entrar(request: Request, s: Banco, motivo: str = ""):
    if _usuaria(s) is None:
        return RedirectResponse("/primeiro-acesso", status_code=303)
    codigo = request.cookies.get(acesso.COOKIE)
    if motivo == "expirou":
        if request.app.state.sessoes.fechar(codigo):
            acesso.registrar(s, EventoAcesso.BLOQUEIO)
    elif request.app.state.sessoes.usar(codigo):
        return RedirectResponse("/", status_code=303)
    resposta = tela(request, "entrar.html", primeiro=False, erros={}, dados={}, motivo=motivo)
    if motivo == "expirou":
        resposta.delete_cookie(acesso.COOKIE, path="/")
    return resposta


@app.post("/entrar", response_class=HTMLResponse)
def entrar(request: Request, s: Banco, senha: Annotated[str, Form()] = ""):
    usuaria = _usuaria(s)
    if usuaria is None:
        return RedirectResponse("/primeiro-acesso", status_code=303)
    if not acesso.senha_confere(usuaria.senha_hash, senha):
        acesso.registrar(s, EventoAcesso.SENHA_ERRADA)
        return tela(request, "entrar.html", 401, primeiro=False, dados={},
                    erros={"senha": "Senha incorreta. Tente de novo."}, motivo="")
    if acesso.precisa_novo_hash(usuaria.senha_hash):
        usuaria.senha_hash = acesso.gerar_hash(senha)
        s.add(usuaria)
    acesso.registrar(s, EventoAcesso.ENTRADA)
    return _entrar_e_ir_para_inicio(request, usuaria.nome)


@app.get("/primeiro-acesso", response_class=HTMLResponse)
def tela_primeiro_acesso(request: Request, s: Banco):
    if _usuaria(s) is not None:
        return RedirectResponse("/entrar", status_code=303)
    return tela(request, "entrar.html", primeiro=True, erros={}, dados={}, motivo="")


@app.post("/primeiro-acesso", response_class=HTMLResponse)
def primeiro_acesso(
    request: Request,
    s: Banco,
    nome: Annotated[str, Form()] = "",
    senha: Annotated[str, Form()] = "",
    confirmacao: Annotated[str, Form()] = "",
):
    if _usuaria(s) is not None:
        # Já existe senha: esta rota nunca troca a senha de ninguém.
        return RedirectResponse("/entrar", status_code=303)
    erros = acesso.validar_cadastro(nome, senha, confirmacao)
    if erros:
        return tela(request, "entrar.html", 422, primeiro=True, erros=erros, dados={"nome": nome}, motivo="")
    usuaria = Usuaria(nome=" ".join(nome.split()), senha_hash=acesso.gerar_hash(senha))
    s.add(usuaria)
    acesso.registrar(s, EventoAcesso.PRIMEIRO_ACESSO)
    return _entrar_e_ir_para_inicio(request, usuaria.nome)


@app.post("/sair")
def sair(request: Request, s: Banco):
    if request.app.state.sessoes.fechar(request.cookies.get(acesso.COOKIE)):
        acesso.registrar(s, EventoAcesso.SAIDA)
    resposta = RedirectResponse("/entrar", status_code=303)
    resposta.delete_cookie(acesso.COOKIE, path="/")
    return resposta


@app.post("/encerrar", response_class=HTMLResponse)
def encerrar(request: Request, s: Banco):
    """Fecha o sistema sem desligar o computador (ADR 0015). Só existe quando aberto pelo atalho."""
    desligar = request.app.state.encerrar
    if desligar is None:
        raise HTTPException(404)
    if request.app.state.sessoes.fechar(request.cookies.get(acesso.COOKIE)):
        acesso.registrar(s, EventoAcesso.SAIDA)
    # O servidor só para depois de mandar esta página, que não depende de mais nada dele.
    resposta = telas.TemplateResponse(request, "fechado.html", {}, background=BackgroundTask(desligar))
    resposta.delete_cookie(acesso.COOKIE, path="/")
    return resposta


@app.post("/sessao/renovar")
def renovar_sessao():
    """Chamado pela página enquanto a usuária digita ou mexe o mouse (o porteiro já renovou)."""
    return Response(status_code=204)


@app.get("/acessos", response_class=HTMLResponse)
def log_de_acesso(request: Request, s: Banco):
    """Log de acesso (requisito 8): entradas, saídas, senhas erradas e bloqueios."""
    return tela(
        request,
        "acessos.html",
        pagina="acessos",
        registros=acesso.ultimos_registros(s),
        resumo=acesso.resumo_acessos(s),
        EVENTO_ROTULO=acesso.EVENTO_ROTULO,
        EVENTOS_ATENCAO=acesso.EVENTOS_ATENCAO,
        EventoAcesso=EventoAcesso,
    )


# ---------- rotas ----------

@app.get("/saude")
def saude() -> dict:
    """Rota simples para conferir se o servidor está no ar."""
    return {"status": "ok"}


def _contexto_agenda(s: Session, mes: date, dia: date) -> dict:
    return {
        "mes": mes,
        "mes_anterior": servicos.mes_anterior(mes),
        "mes_seguinte": servicos.mes_seguinte(mes),
        "semanas": servicos.semanas_do_mes(mes.year, mes.month),
        "dias_com_sessao": servicos.dias_com_sessao(s, mes.year, mes.month),
        "dia": dia,
        "sessoes_dia": servicos.sessoes_do_dia(s, dia),
    }


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request, s: Banco):
    hoje = date.today()
    return tela(
        request,
        "inicio.html",
        pagina="inicio",
        resumo=servicos.resumo(s, hoje),
        ganhos=financeiro.ganhos_do_mes(s, hoje),
        sem_sessao=servicos.ativos_sem_sessao(s, hoje, limite=1000),
        por_semana=servicos.sessoes_por_semana(s, hoje),
        **_contexto_agenda(s, hoje.replace(day=1), hoje),
    )


@app.get("/painel/agenda", response_class=HTMLResponse)
def agenda(request: Request, s: Banco, mes: str | None = None, dia: str | None = None):
    """Parte da tela inicial (calendário + sessões do dia) trocada pelo HTMX."""
    hoje = date.today()
    dia_escolhido = ler_data(dia) or hoje
    mes_escolhido = ler_mes(mes, dia_escolhido)
    return tela(request, "parciais/agenda.html", **_contexto_agenda(s, mes_escolhido, dia_escolhido))


@app.get("/pacientes", response_class=HTMLResponse)
def pacientes(request: Request, s: Banco, busca: str = "", status: str = "ativo"):
    filtro = StatusPaciente(status) if status in {e.value for e in StatusPaciente} else None
    return tela(
        request,
        "pacientes.html",
        pagina="pacientes",
        linhas=servicos.listar_pacientes(s, busca, filtro),
        busca=busca,
        status=filtro.value if filtro else "todos",
    )


@app.get("/pacientes/novo", response_class=HTMLResponse)
def novo_paciente(request: Request, s: Banco):
    return _tela_novo(request, s, {}, {})


def _listas_do_endereco(s: Session, dados: dict) -> dict:
    return {"bairros": cadastro.bairros_usados(s), "cidades": cadastro.cidades_da_uf(dados.get("uf"))}


def _tela_novo(request: Request, s: Session, dados: dict, erros: dict, status_code: int = 200) -> HTMLResponse:
    return tela(request, "paciente_form.html", status_code, pagina="novo_paciente", dados=dados, erros=erros,
                recentes=servicos.pacientes_recentes(s), **_listas_do_endereco(s, dados))


@app.get("/pacientes/cidades", response_class=HTMLResponse)
def cidades_do_estado(request: Request, uf: str = "", cidade: str = ""):
    """Opções do campo Cidade: trocadas pelo HTMX quando a usuária escolhe o estado."""
    return tela(request, "parciais/cidades.html", cidades=cadastro.cidades_da_uf(uf), selecionada=cidade)


@app.get("/pacientes/semelhantes", response_class=HTMLResponse)
def semelhantes(request: Request, s: Banco, nome: str = ""):
    return tela(request, "parciais/semelhantes.html", nome=nome, pacientes=servicos.pacientes_semelhantes(s, nome))


CAMPOS_PACIENTE = ("nome", "nascimento", "contato", "responsavel", "data_inicio", "status", "cpf", *cadastro.CAMPOS_ENDERECO)
async def _formulario_paciente(request: Request) -> dict[str, str]:
    formulario = await request.form()
    return {campo: str(formulario.get(campo) or "") for campo in CAMPOS_PACIENTE}


FormPaciente = Annotated[dict[str, str], Depends(_formulario_paciente)]


def _validar_paciente(s: Session, f: dict[str, str], paciente_id: int | None = None) -> tuple[dict, dict]:
    """Confere o formulário. Sem erros, devolve os valores prontos para o Paciente."""
    nasc, inicio_ = ler_data(f["nascimento"]), ler_data(f["data_inicio"])
    erros = servicos.validar_paciente(f["nome"], nasc, f["contato"], f["responsavel"], inicio_, date.today())
    erros_doc, valores = cadastro.validar(s, f, paciente_id)
    valores |= dict(nome=" ".join(f["nome"].split()), nascimento=nasc, data_inicio=inicio_,
                    contato=f["contato"].strip(), responsavel=f["responsavel"].strip() or None)
    return erros | erros_doc, valores


@app.post("/pacientes", response_class=HTMLResponse)
def criar_paciente(request: Request, s: Banco, f: FormPaciente):
    erros, valores = _validar_paciente(s, f)
    if erros:
        return _tela_novo(request, s, f, erros, 422)
    paciente = Paciente(**valores)
    s.add(paciente)
    s.commit()
    return RedirectResponse(f"/pacientes/{paciente.id}?aviso=paciente", status_code=303)


def _paciente_ou_404(s: Session, paciente_id: int) -> Paciente:
    paciente = s.get(Paciente, paciente_id)
    if paciente is None:
        raise HTTPException(404, "Paciente não encontrado")
    return paciente


def _tela_editar(request: Request, s: Session, paciente: Paciente, dados: dict, erros: dict, status_code: int = 200):
    sessoes = servicos.sessoes_do_paciente(s, paciente.id)  # da mais recente para a mais antiga
    return tela(request, "paciente_form.html", status_code, pagina="pacientes", edicao=paciente, dados=dados,
                erros=erros, sessoes=sessoes, **_listas_do_endereco(s, dados),
                dias_desde_ultima=(date.today() - sessoes[0].data_sessao).days if sessoes else None)


@app.get("/pacientes/{paciente_id}/editar", response_class=HTMLResponse)
def editar_paciente(request: Request, s: Banco, paciente_id: int):
    p = _paciente_ou_404(s, paciente_id)
    dados = dict(nome=p.nome, nascimento=p.nascimento.isoformat(), contato=p.contato, responsavel=p.responsavel or "",
                 data_inicio=p.data_inicio.isoformat(), status=p.status.value) | cadastro.campos_do_paciente(p)
    return _tela_editar(request, s, p, dados, {})


@app.post("/pacientes/{paciente_id}", response_class=HTMLResponse)
def salvar_paciente(request: Request, s: Banco, paciente_id: int, f: FormPaciente):
    """Salva a edição do cadastro. O paciente nunca é apagado: "sair" é mudar o status."""
    p = _paciente_ou_404(s, paciente_id)
    erros, valores = _validar_paciente(s, f, p.id)
    if f["status"] not in {e.value for e in StatusPaciente}:
        erros["status"] = "Escolha o status."
    if erros:
        return _tela_editar(request, s, p, f, erros, 422)
    for campo, valor in valores.items():
        setattr(p, campo, valor)
    p.status = StatusPaciente(f["status"])
    s.add(p)
    s.commit()
    return RedirectResponse(f"/pacientes/{p.id}?aviso=paciente_editado", status_code=303)


@app.get("/pacientes/{paciente_id}", response_class=HTMLResponse)
def ver_paciente(request: Request, s: Banco, paciente_id: int, aviso: str = "", erro_anexo: str = ""):
    paciente = s.get(Paciente, paciente_id)
    if paciente is None:
        raise HTTPException(404, "Paciente não encontrado")
    lista_anexos = anexos.anexos_do_paciente(s, paciente_id)
    por_sessao: dict[int, list] = {}
    for a in lista_anexos:
        if a.sessao_id:
            por_sessao.setdefault(a.sessao_id, []).append(a)
    return tela(
        request,
        "paciente.html",
        pagina="pacientes",
        paciente=paciente,
        idade=servicos.idade(paciente.nascimento, date.today()),
        sessoes=servicos.sessoes_do_paciente(s, paciente_id),
        preparos=preparo.preparos_por_sessao(s, paciente_id),
        correcoes=servicos.correcoes_por_sessao(s, paciente_id),
        anexos=lista_anexos,
        anexos_por_sessao=por_sessao,
        aviso=aviso,
        erro_anexo=anexos.ERROS.get(erro_anexo, ""),
    )


@app.post("/pacientes/{paciente_id}/anexos")
def enviar_anexo(
    s: Banco,
    paciente_id: int,
    arquivo: Annotated[UploadFile | None, File()] = None,
    sessao_id: Annotated[str, Form()] = "",
):
    paciente = s.get(Paciente, paciente_id)
    if paciente is None:
        raise HTTPException(404, "Paciente não encontrado")
    dados = arquivo.file.read(anexos.LIMITE_BYTES + 1) if arquivo else b""
    resultado = anexos.anexar(s, paciente, dados, arquivo.filename if arquivo else None,
                              int(sessao_id) if sessao_id.isdigit() else None)
    if isinstance(resultado, str):
        return RedirectResponse(f"/pacientes/{paciente_id}?erro_anexo={resultado}#anexos", status_code=303)
    return RedirectResponse(f"/pacientes/{paciente_id}?aviso=anexo#anexos", status_code=303)


@app.post("/anexos/{anexo_id}/remover")
def remover_anexo(s: Banco, anexo_id: int):
    """Apaga de vez (decisão da usuária, ADR 0007). A tela pede confirmação antes."""
    paciente_id = anexos.remover(s, anexo_id)
    if paciente_id is None:
        raise HTTPException(404, "Anexo não encontrado")
    return RedirectResponse(f"/pacientes/{paciente_id}?aviso=anexo_removido#anexos", status_code=303)


@app.get("/anexos/{anexo_id}")
def abrir_anexo(s: Banco, anexo_id: int):
    encontrado = anexos.conteudo(s, anexo_id)
    if encontrado is None:
        raise HTTPException(404, "Anexo não encontrado")
    anexo, dados = encontrado
    return Response(dados, media_type=anexo.tipo, headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(anexo.nome)}",
        "Cache-Control": "no-store",  # o navegador não guarda cópia do documento do paciente
        "X-Content-Type-Options": "nosniff",
    })


@app.get("/sessoes/nova", response_class=HTMLResponse)
def nova_sessao(request: Request, s: Banco, paciente_id: int | None = None, data: str = ""):
    request.app.state.transcritor.preaquecer_em_segundo_plano()
    dados = {"paciente_id": paciente_id, "data_sessao": data or date.today().isoformat(), "origem": "atendimento",
             "pagamento": "pendente", "valor": financeiro.valor_para_campo(_ultimo_valor(s, paciente_id))}
    return _tela_sessao(request, s, dados, {})


def _ultimo_valor(s: Session, paciente_id: int | None) -> int | None:
    """Valor da última sessão com valor do paciente, para já vir preenchido."""
    if not paciente_id:
        return None
    return s.exec(
        select(Sessao.valor_centavos)
        .where(Sessao.paciente_id == paciente_id, Sessao.valor_centavos.is_not(None))
        .order_by(Sessao.data_sessao.desc(), Sessao.id.desc())
    ).first()


def _tela_sessao(request: Request, s: Session, dados: dict, erros: dict, status_code: int = 200) -> HTMLResponse:
    paciente = s.get(Paciente, dados["paciente_id"]) if dados.get("paciente_id") else None
    return tela(
        request,
        "sessao_form.html",
        status_code,
        pagina="nova_sessao",
        pacientes=servicos.pacientes_para_sessao(s),
        paciente=paciente,
        recentes=servicos.sessoes_do_paciente(s, paciente.id, limite=5) if paciente else [],
        dados=dados,
        erros=erros,
        ditado_disponivel=request.app.state.transcritor.disponivel(),
    )


@app.get("/sessoes/recentes", response_class=HTMLResponse)
def sessoes_recentes(request: Request, s: Banco, paciente_id: str = ""):
    paciente = s.get(Paciente, int(paciente_id)) if paciente_id.isdigit() else None
    recentes = servicos.sessoes_do_paciente(s, paciente.id, limite=5) if paciente else []
    return tela(request, "parciais/recentes.html", paciente=paciente, recentes=recentes)


async def _arquivos_do_formulario(request: Request) -> list[tuple[str, bytes]]:
    """Fotos ou PDF da ficha enviados com a sessão (ADR 0007), como (nome, conteúdo).

    Sem arquivo escolhido, o navegador manda o campo vazio, que chega como texto: é ignorado.
    """
    formulario = await request.form()
    return [
        (arquivo.filename, await arquivo.read(anexos.LIMITE_BYTES + 1))
        for arquivo in formulario.getlist("arquivos")
        if isinstance(arquivo, StarletteUploadFile) and arquivo.filename
    ]


@app.post("/sessoes", response_class=HTMLResponse)
def criar_sessao(
    request: Request,
    s: Banco,
    recebidos: Annotated[list[tuple[str, bytes]], Depends(_arquivos_do_formulario)],
    paciente_id: Annotated[str, Form()] = "",
    data_sessao: Annotated[str, Form()] = "",
    origem: Annotated[str, Form()] = "atendimento",
    observacao: Annotated[str, Form()] = "",
    valor: Annotated[str, Form()] = "",
    pagamento: Annotated[str, Form()] = "pendente",
    preparo_id: Annotated[str, Form()] = "",
):
    paciente = s.get(Paciente, int(paciente_id)) if paciente_id.isdigit() else None
    data_ = ler_data(data_sessao)
    erros = servicos.validar_sessao(paciente, data_, observacao, date.today())
    origem_ = OrigemSessao(origem) if origem in {e.value for e in OrigemSessao} else OrigemSessao.ATENDIMENTO
    pagamento_ = StatusPagamento.PAGO if pagamento == "pago" else StatusPagamento.PENDENTE
    try:
        centavos = financeiro.ler_valor(valor)
    except ValueError as erro:
        centavos, erros["valor"] = None, str(erro)
    if pagamento_ == StatusPagamento.PAGO and centavos is None and "valor" not in erros:
        erros["valor"] = "Para marcar como pago, informe o valor da sessão."
    for nome, dados in recebidos:
        if codigo := anexos.problema(dados):
            erros["arquivos"] = f"{anexos.nome_seguro(nome)}: {anexos.ERROS[codigo]}"
            break
    if erros and recebidos and "arquivos" not in erros:
        erros["arquivos"] = "Por segurança, o navegador não guarda os arquivos: escolha-os de novo."
    if erros:
        dados = dict(paciente_id=paciente.id if paciente else None, data_sessao=data_sessao,
                     origem=origem_.value, observacao=observacao, valor=valor, pagamento=pagamento_.value)
        return _tela_sessao(request, s, dados, erros, 422)
    sessao = Sessao(
        paciente_id=paciente.id, data_sessao=data_, origem=origem_, observacao=observacao.strip(),
        valor_centavos=centavos, pagamento=pagamento_,
        pago_em=financeiro.agora() if pagamento_ == StatusPagamento.PAGO else None,
    )
    s.add(sessao)
    s.commit()
    for nome, dados in recebidos:
        anexos.anexar(s, paciente, dados, nome, sessao.id)
    # A preparação que estava na tela vai junto com a sessão; e já começa a próxima (ADR 0011).
    preparo.ligar_a_sessao(s, int(preparo_id) if preparo_id.isdigit() else None, sessao)
    request.app.state.preparador.agendar(paciente.id)
    return RedirectResponse(f"/pacientes/{paciente.id}?aviso=sessao", status_code=303)


# ---------- correção de sessão (ADR 0012) ----------
# O texto original nunca muda: a correção é uma nova entrada, com a data em que foi feita,
# ligada à sessão corrigida. Ela não tem valor nem pagamento, para não contar em dobro.

def _sessao_ou_404(s: Session, sessao_id: int) -> Sessao:
    sessao = s.get(Sessao, sessao_id)
    if sessao is None:
        raise HTTPException(404, "Sessão não encontrada")
    return sessao


def _tela_corrigir(request: Request, s: Session, sessao: Sessao, texto: str, erro: str, status_code: int = 200):
    return tela(request, "corrigir_sessao.html", status_code, pagina="pacientes", sessao=sessao,
                paciente=s.get(Paciente, sessao.paciente_id), texto=texto, erro=erro)


@app.get("/sessoes/{sessao_id}/corrigir", response_class=HTMLResponse)
def tela_corrigir_sessao(request: Request, s: Banco, sessao_id: int):
    sessao = _sessao_ou_404(s, sessao_id)
    if sessao.corrige_sessao_id:  # corrigir uma correção: vale corrigir a original
        return RedirectResponse(f"/sessoes/{sessao.corrige_sessao_id}/corrigir", status_code=303)
    return _tela_corrigir(request, s, sessao, "", "")


@app.post("/sessoes/{sessao_id}/corrigir", response_class=HTMLResponse)
def corrigir_sessao(request: Request, s: Banco, sessao_id: int, observacao: Annotated[str, Form()] = ""):
    sessao = _sessao_ou_404(s, sessao_id)
    if sessao.corrige_sessao_id:
        return RedirectResponse(f"/sessoes/{sessao.corrige_sessao_id}/corrigir", status_code=303)
    if not observacao.strip():
        return _tela_corrigir(request, s, sessao, observacao, "Escreva a correção.", 422)
    s.add(Sessao(paciente_id=sessao.paciente_id, data_sessao=sessao.data_sessao, origem=sessao.origem,
                 observacao=observacao.strip(), corrige_sessao_id=sessao.id))
    s.commit()
    request.app.state.preparador.agendar(sessao.paciente_id)
    return RedirectResponse(f"/pacientes/{sessao.paciente_id}?aviso=correcao#sessao-{sessao.id}", status_code=303)


# ---------- preparação da sessão (ADR 0011) ----------

def _tela_preparo(request: Request, s: Session, paciente_id: int | None) -> HTMLResponse:
    preparador = request.app.state.preparador
    paciente = s.get(Paciente, paciente_id) if paciente_id else None
    atual = preparo.preparo_atual(s, paciente.id) if paciente else None
    ate = s.get(Sessao, atual.ultima_sessao_id) if atual and atual.ultima_sessao_id else None
    tem_sessoes = bool(paciente and servicos.sessoes_do_paciente(s, paciente.id, limite=1))
    return tela(
        request, "parciais/preparo.html",
        paciente=paciente, preparo=atual, ate=ate, tem_sessoes=tem_sessoes,
        disponivel=preparador.disponivel(),
        preparando=bool(paciente) and preparador.preparando(paciente.id),
        falha=preparador.falhas.get(paciente.id) if paciente else None,
    )


@app.get("/sessoes/preparo", response_class=HTMLResponse)
def ver_preparo(request: Request, s: Banco, paciente_id: str = ""):
    return _tela_preparo(request, s, int(paciente_id) if paciente_id.isdigit() else None)


@app.post("/pacientes/{paciente_id}/preparo", response_class=HTMLResponse)
def pedir_preparo(request: Request, s: Banco, paciente_id: int):
    _paciente_ou_404(s, paciente_id)
    request.app.state.preparador.agendar(paciente_id)
    return _tela_preparo(request, s, paciente_id)


# ---------- pagamento e relatório (ADR 0010) ----------

def _voltar(voltar: str, sessao: Sessao) -> RedirectResponse:
    """Volta para a tela de onde veio. Só aceita páginas do próprio sistema ("/..."), nunca outro site."""
    seguro = voltar.startswith("/") and not voltar.startswith(("//", "/\\"))
    return RedirectResponse(voltar if seguro else f"/pacientes/{sessao.paciente_id}", status_code=303)


@app.post("/sessoes/{sessao_id}/pagamento")
def mudar_pagamento(
    s: Banco,
    sessao_id: int,
    acao: Annotated[str, Form()] = "",
    voltar: Annotated[str, Form()] = "",
):
    sessao = s.get(Sessao, sessao_id)
    if sessao is None:
        raise HTTPException(404, "Sessão não encontrada.")
    if acao == "pagar":
        if sessao.valor_centavos is None:
            raise HTTPException(422, "Sessão sem valor não pode ser marcada como paga.")
        financeiro.marcar_pago(s, sessao)
    elif acao == "desfazer":
        financeiro.desfazer_pagamento(s, sessao)
    else:
        raise HTTPException(422, "Ação desconhecida.")
    return _voltar(voltar, sessao)


@app.post("/sessoes/{sessao_id}/valor")
def definir_valor(s: Banco, sessao_id: int, valor: Annotated[str, Form()] = "", voltar: Annotated[str, Form()] = ""):
    """Para sessões antigas ou sem valor: informar o valor depois. Só enquanto pendente."""
    sessao = s.get(Sessao, sessao_id)
    if sessao is None:
        raise HTTPException(404, "Sessão não encontrada.")
    if sessao.pagamento == StatusPagamento.PAGO:
        raise HTTPException(422, "Sessão já paga: desfaça o pagamento antes de mudar o valor.")
    try:
        sessao.valor_centavos = financeiro.ler_valor(valor)
    except ValueError as erro:
        raise HTTPException(422, str(erro)) from None
    s.add(sessao)
    s.commit()
    return _voltar(voltar, sessao)


@app.get("/relatorios/mensal", response_class=HTMLResponse)
def relatorio_mensal(request: Request, s: Banco, mes: str | None = None):
    hoje = date.today()
    inicio = ler_mes(mes, hoje)
    return tela(
        request,
        "relatorio.html",
        pagina="relatorio",
        relatorio=financeiro.relatorio_mensal(s, inicio),
        mes_anterior=servicos.mes_anterior(inicio),
        mes_seguinte=servicos.mes_seguinte(inicio),
        e_mes_atual=inicio == hoje.replace(day=1),
    )


# ---------- finanças (ADR 0018) ----------

def _tela_financeiro(request: Request, s: Session, mes: date, status_code: int = 200, **extra) -> HTMLResponse:
    hoje = date.today()
    extra.setdefault("dialogo", None)
    extra.setdefault("aviso", "")
    return tela(
        request, "financeiro.html", status_code,
        pagina="financeiro",
        painel=contas.mes_na_tela(s, mes),
        tem_contas=bool(contas.contas_ativas(s)),
        mes_anterior=servicos.mes_anterior(mes),
        mes_seguinte=servicos.mes_seguinte(mes),
        e_mes_atual=mes == hoje.replace(day=1),
        ROTULO_ENTRADA=contas.ROTULO_ENTRADA,
        EntradaConta=EntradaConta,
        **extra,
    )


def _ir_para_mes(mes: date, ancora: str = "") -> RedirectResponse:
    return RedirectResponse(f"/financeiro?mes={mes.strftime('%Y-%m')}{ancora}", status_code=303)


@app.get("/financeiro", response_class=HTMLResponse)
def ver_financeiro(request: Request, s: Banco, mes: str | None = None, aviso: str = ""):
    hoje = date.today()
    escolhido = min(ler_mes(mes, hoje), hoje.replace(day=1))  # o mês que ainda não chegou não existe
    contas.abrir_mes_atual(s, hoje)
    return _tela_financeiro(request, s, escolhido, aviso=aviso)


def _tela_contas(request: Request, s: Session, conta: ContaFinanceira | None, dados: dict, erros: dict,
                 status_code: int = 200, aviso: str = "") -> HTMLResponse:
    return tela(request, "financeiro_contas.html", status_code, pagina="financeiro", contas=contas.contas_ativas(s),
                edicao=conta, dados=dados, erros=erros, aviso=aviso, ROTULO_ENTRADA=contas.ROTULO_ENTRADA,
                AJUDA_ENTRADA=contas.AJUDA_ENTRADA, EntradaConta=EntradaConta)


def _dados_da_conta(c: ContaFinanceira) -> dict:
    return dict(nome=c.nome, entrada=c.entrada.value, origem_id=str(c.origem_id or ""),
                valor=financeiro.valor_para_campo(c.valor_fixo_centavos), rotulo=c.rotulo_fixo or "")


def _conta_ou_404(s: Session, conta_id: int) -> ContaFinanceira:
    conta = s.get(ContaFinanceira, conta_id)
    if conta is None or not conta.ativa:
        raise HTTPException(404, "Conta não encontrada.")
    return conta


@app.get("/financeiro/contas", response_class=HTMLResponse)
def tela_contas(request: Request, s: Banco, aviso: str = ""):
    return _tela_contas(request, s, None, {"entrada": "nenhuma"}, {}, aviso=aviso)


@app.get("/financeiro/contas/{conta_id}", response_class=HTMLResponse)
def tela_editar_conta(request: Request, s: Banco, conta_id: int):
    conta = _conta_ou_404(s, conta_id)
    return _tela_contas(request, s, conta, _dados_da_conta(conta), {})


@app.post("/financeiro/contas", response_class=HTMLResponse)
@app.post("/financeiro/contas/{conta_id}", response_class=HTMLResponse)
def salvar_conta(
    request: Request,
    s: Banco,
    conta_id: int | None = None,
    nome: Annotated[str, Form()] = "",
    entrada: Annotated[str, Form()] = "",
    origem_id: Annotated[str, Form()] = "",
    valor: Annotated[str, Form()] = "",
    rotulo: Annotated[str, Form()] = "",
):
    conta = _conta_ou_404(s, conta_id) if conta_id is not None else None
    erros, dados = contas.validar_conta(s, nome, entrada, origem_id, valor, rotulo, conta_id)
    if erros:
        enviado = dict(nome=nome, entrada=entrada, origem_id=origem_id, valor=valor, rotulo=rotulo)
        return _tela_contas(request, s, conta, enviado, erros, 422)
    contas.salvar_conta(s, conta or ContaFinanceira(nome=dados.nome), dados, date.today())
    return RedirectResponse("/financeiro/contas?aviso=salva", status_code=303)


@app.post("/financeiro/contas/{conta_id}/remover")
def remover_conta(s: Banco, conta_id: int):
    mensagem = contas.remover_conta(s, _conta_ou_404(s, conta_id), date.today())
    return RedirectResponse(f"/financeiro/contas?aviso={quote(mensagem)}", status_code=303)


def _lancamento_ou_404(s: Session, lancamento_id: int) -> Lancamento:
    lancamento = s.get(Lancamento, lancamento_id)
    if lancamento is None:
        raise HTTPException(404, "Lançamento não encontrado.")
    return lancamento


@app.post("/financeiro/lancamentos", response_class=HTMLResponse)
@app.post("/financeiro/lancamentos/{lancamento_id}", response_class=HTMLResponse)
def salvar_lancamento(
    request: Request,
    s: Banco,
    lancamento_id: int | None = None,
    conta_id: Annotated[str, Form()] = "",
    mes: Annotated[str, Form()] = "",
    natureza: Annotated[str, Form()] = "despesa",
    nome: Annotated[str, Form()] = "",
    valor: Annotated[str, Form()] = "",
    tipo: Annotated[str, Form()] = "",
    descricao: Annotated[str, Form()] = "",
):
    """O pop-up de adicionar ou editar uma despesa ou uma entrada."""
    lancamento = _lancamento_ou_404(s, lancamento_id) if lancamento_id is not None else None
    if lancamento is None:
        conta = s.get(ContaFinanceira, int(conta_id)) if conta_id.isdigit() else None
        mes_ = ler_mes(mes, date.today())
        if conta is None or not contas.mes_aberto(s, mes_):
            raise HTTPException(422, "Conta ou mês inválido.")
        receita = natureza == "entrada"
    else:
        conta, mes_, receita = s.get(ContaFinanceira, lancamento.conta_id), lancamento.mes, lancamento.receita
    erros, centavos = contas.validar_lancamento(nome, valor, tipo, descricao)
    if erros:
        dialogo = dict(lancamento_id=lancamento_id or "", conta_id=conta.id, conta_nome=conta.nome, receita=receita,
                       nome=nome, valor=valor, tipo=tipo, descricao=descricao, erros=erros)
        return _tela_financeiro(request, s, mes_, 422, dialogo=dialogo)
    lancamento = lancamento or Lancamento(conta_id=conta.id, mes=mes_, nome="", valor_centavos=0, receita=receita)
    lancamento.nome, lancamento.valor_centavos = " ".join(nome.split()), centavos
    lancamento.fixa, lancamento.descricao = tipo == "fixa", descricao.strip() or None
    s.add(lancamento)
    s.commit()
    return _ir_para_mes(mes_, f"#conta-{conta.id}")


def _erro_campo(mensagem: str) -> JSONResponse:
    return JSONResponse({"erro": mensagem}, status_code=422)


@app.post("/financeiro/lancamentos/{lancamento_id}/rapido")
def salvar_lancamento_na_linha(
    s: Banco,
    lancamento_id: int,
    nome: Annotated[str, Form()] = "",
    valor: Annotated[str, Form()] = "",
):
    """Nome e valor digitados direto na linha: salva sem recarregar a tela."""
    lancamento = _lancamento_ou_404(s, lancamento_id)
    erros, centavos = contas.validar_lancamento(nome, valor, "fixa" if lancamento.fixa else "variavel")
    if erros:
        return _erro_campo(erros.get("valor") or erros["nome"])
    lancamento.nome, lancamento.valor_centavos = " ".join(nome.split()), centavos
    s.add(lancamento)
    s.commit()
    return Response(status_code=204)


@app.post("/financeiro/lancamentos/{lancamento_id}/excluir")
def excluir_lancamento(s: Banco, lancamento_id: int):
    lancamento = _lancamento_ou_404(s, lancamento_id)
    mes, conta_id = lancamento.mes, lancamento.conta_id
    s.delete(lancamento)
    s.commit()
    return _ir_para_mes(mes, f"#conta-{conta_id}")


@app.post("/financeiro/transferencias/{transferencia_id}/valor")
def salvar_valor_fixo(s: Banco, transferencia_id: int, valor: Annotated[str, Form()] = ""):
    """A transferência fixa (ex.: salário) editada na conta de onde ela sai."""
    transferencia = s.get(Transferencia, transferencia_id)
    if transferencia is None:
        raise HTTPException(404, "Valor não encontrado.")
    try:
        centavos = financeiro.ler_valor(valor)
    except ValueError as erro:
        return _erro_campo(str(erro))
    if centavos is None:
        return _erro_campo("Informe o valor.")
    contas.mudar_valor_fixo(s, transferencia, centavos, date.today())
    return Response(status_code=204)


# ---------- ditado (ADR 0006) ----------

def _erro_ditado(status: int, mensagem: str) -> JSONResponse:
    return JSONResponse({"erro": mensagem}, status_code=status)


@app.post("/ditado")
async def transcrever_ditado(request: Request):
    """Recebe o áudio gravado no navegador e devolve o texto.

    O áudio vem no corpo do pedido (não como upload de formulário, que pode ir para um
    arquivo temporário): fica só na memória e é descartado ao fim desta função.
    """
    audio = bytearray()
    async for pedaco in request.stream():
        audio += pedaco
        if len(audio) > ditado.LIMITE_BYTES:
            return _erro_ditado(413, "Gravação longa demais. Dite em partes menores.")
    if not audio:
        return _erro_ditado(400, "Nenhum áudio recebido. Tente gravar de novo.")
    try:
        texto = await run_in_threadpool(request.app.state.transcritor, bytes(audio))
    except ditado.MotorAusente:
        return _erro_ditado(503, "O ditado não conseguiu iniciar: falta o Microsoft Visual C++ "
                                 "Redistributable neste computador.")
    except ditado.ModeloAusente:
        return _erro_ditado(503, "O ditado ainda não foi instalado neste computador.")
    except Exception:
        # Mensagem genérica: nada do áudio vai para a tela nem para o log.
        return _erro_ditado(422, "Não consegui transcrever este áudio. Tente gravar de novo.")
    finally:
        audio.clear()
    return {"texto": texto}


# ---------- backup (Fase 2, ADR 0008) ----------

@app.get("/backup/aviso", response_class=HTMLResponse)
def aviso_de_backup(request: Request, s: Banco):
    """Faixa de aviso carregada em todas as telas. Vazia se o último backup tem até 2 dias."""
    return tela(request, "parciais/aviso_backup.html", aviso=backup.aviso(s))
