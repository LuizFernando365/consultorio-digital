"""Servidor web. Rodar com: .venv\\Scripts\\uvicorn app.main:app --reload"""

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session

from app import config, servicos
from app.db import obter_sessao
from app.models import OrigemSessao, Paciente, Sessao, StatusPaciente

PASTA = Path(__file__).parent
app = FastAPI(title="Consultório Digital")
app.mount("/static", StaticFiles(directory=PASTA / "static"), name="static")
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
)
telas.env.globals.update(
    nome_usuaria=config.nome_usuaria,
    MESES=servicos.MESES,
    DIAS_SEMANA=servicos.DIAS_SEMANA,
    ORIGEM_ROTULO=servicos.ORIGEM_ROTULO,
    STATUS_ROTULO=servicos.STATUS_ROTULO,
    StatusPaciente=StatusPaciente,
    timedelta=timedelta,
    OrigemSessao=OrigemSessao,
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
    return telas.TemplateResponse(request, arquivo, contexto, status_code=status_code)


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
    return tela(request, "paciente_form.html", pagina="novo_paciente", dados={}, erros={},
                recentes=servicos.pacientes_recentes(s))


@app.get("/pacientes/semelhantes", response_class=HTMLResponse)
def semelhantes(request: Request, s: Banco, nome: str = ""):
    return tela(request, "parciais/semelhantes.html", nome=nome, pacientes=servicos.pacientes_semelhantes(s, nome))


@app.post("/pacientes", response_class=HTMLResponse)
def criar_paciente(
    request: Request,
    s: Banco,
    nome: Annotated[str, Form()] = "",
    nascimento: Annotated[str, Form()] = "",
    contato: Annotated[str, Form()] = "",
    responsavel: Annotated[str, Form()] = "",
    data_inicio: Annotated[str, Form()] = "",
):
    hoje = date.today()
    nasc, inicio_ = ler_data(nascimento), ler_data(data_inicio)
    erros = servicos.validar_paciente(nome, nasc, contato, responsavel, inicio_, hoje)
    if erros:
        dados = dict(nome=nome, nascimento=nascimento, contato=contato, responsavel=responsavel, data_inicio=data_inicio)
        return tela(request, "paciente_form.html", 422, pagina="novo_paciente", dados=dados, erros=erros,
                    recentes=servicos.pacientes_recentes(s))
    paciente = Paciente(
        nome=" ".join(nome.split()),
        nascimento=nasc,
        contato=contato.strip(),
        responsavel=responsavel.strip() or None,
        data_inicio=inicio_,
    )
    s.add(paciente)
    s.commit()
    return RedirectResponse(f"/pacientes/{paciente.id}?aviso=paciente", status_code=303)


@app.get("/pacientes/{paciente_id}", response_class=HTMLResponse)
def ver_paciente(request: Request, s: Banco, paciente_id: int, aviso: str = ""):
    paciente = s.get(Paciente, paciente_id)
    if paciente is None:
        raise HTTPException(404, "Paciente não encontrado")
    return tela(
        request,
        "paciente.html",
        pagina="pacientes",
        paciente=paciente,
        idade=servicos.idade(paciente.nascimento, date.today()),
        sessoes=servicos.sessoes_do_paciente(s, paciente_id),
        aviso=aviso,
    )


@app.get("/sessoes/nova", response_class=HTMLResponse)
def nova_sessao(request: Request, s: Banco, paciente_id: int | None = None, data: str = ""):
    dados = {"paciente_id": paciente_id, "data_sessao": data or date.today().isoformat(), "origem": "atendimento"}
    return _tela_sessao(request, s, dados, {})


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
    )


@app.get("/sessoes/recentes", response_class=HTMLResponse)
def sessoes_recentes(request: Request, s: Banco, paciente_id: str = ""):
    paciente = s.get(Paciente, int(paciente_id)) if paciente_id.isdigit() else None
    recentes = servicos.sessoes_do_paciente(s, paciente.id, limite=5) if paciente else []
    return tela(request, "parciais/recentes.html", paciente=paciente, recentes=recentes)


@app.post("/sessoes", response_class=HTMLResponse)
def criar_sessao(
    request: Request,
    s: Banco,
    paciente_id: Annotated[str, Form()] = "",
    data_sessao: Annotated[str, Form()] = "",
    origem: Annotated[str, Form()] = "atendimento",
    observacao: Annotated[str, Form()] = "",
):
    paciente = s.get(Paciente, int(paciente_id)) if paciente_id.isdigit() else None
    data_ = ler_data(data_sessao)
    erros = servicos.validar_sessao(paciente, data_, observacao, date.today())
    origem_ = OrigemSessao(origem) if origem in {e.value for e in OrigemSessao} else OrigemSessao.ATENDIMENTO
    if erros:
        dados = dict(paciente_id=paciente.id if paciente else None, data_sessao=data_sessao,
                     origem=origem_.value, observacao=observacao)
        return _tela_sessao(request, s, dados, erros, 422)
    s.add(Sessao(paciente_id=paciente.id, data_sessao=data_, origem=origem_, observacao=observacao.strip()))
    s.commit()
    return RedirectResponse(f"/pacientes/{paciente.id}?aviso=sessao", status_code=303)
