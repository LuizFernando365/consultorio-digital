"""Regras e consultas usadas pelas telas. Sem HTML aqui: tudo testável sozinho."""

import calendar
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import and_
from sqlmodel import Session, col, func, select

from app.models import OrigemSessao, Paciente, Sessao, StatusPaciente

MESES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]
DIAS_SEMANA = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]
DIAS_SEM_SESSAO_ALERTA = 30


# ---------- datas ----------

def idade(nascimento: date, hoje: date) -> int:
    anos = hoje.year - nascimento.year
    if (hoje.month, hoje.day) < (nascimento.month, nascimento.day):
        anos -= 1
    return anos


def primeiro_dia_mes(dia: date) -> date:
    return dia.replace(day=1)


def mes_anterior(dia: date) -> date:
    return primeiro_dia_mes(primeiro_dia_mes(dia) - timedelta(days=1))


def mes_seguinte(dia: date) -> date:
    return primeiro_dia_mes(primeiro_dia_mes(dia) + timedelta(days=32))


def semanas_do_mes(ano: int, mes: int) -> list[list[date | None]]:
    """Semanas do mês começando no domingo; dias de outros meses viram None."""
    semanas = calendar.Calendar(firstweekday=6).monthdatescalendar(ano, mes)
    return [[d if d.month == mes else None for d in semana] for semana in semanas]


# ---------- painel inicial ----------

@dataclass
class Resumo:
    pacientes_ativos: int
    pacientes_total: int
    atendidos_mes: int
    atendidos_mes_anterior: int
    sessoes_mes: int
    sessoes_mes_anterior: int
    dia_comparado: int  # o mês anterior é contado só até este dia, para a comparação ser justa


def _intervalo(inicio: date) -> tuple[date, date]:
    return inicio, mes_seguinte(inicio)


def _contar_sessoes(s: Session, de: date, ate: date) -> tuple[int, int]:
    """(pacientes distintos atendidos, total de sessões) com data em [de, ate)."""
    filtro = (Sessao.data_sessao >= de, Sessao.data_sessao < ate, SO_ORIGINAIS)
    distintos = s.exec(select(func.count(func.distinct(Sessao.paciente_id))).where(*filtro)).one()
    total = s.exec(select(func.count()).select_from(Sessao).where(*filtro)).one()
    return distintos, total


def resumo(s: Session, hoje: date) -> Resumo:
    """Números do mês até hoje, comparados ao mesmo período do mês anterior (1 a N)."""
    ativos = s.exec(
        select(func.count()).select_from(Paciente).where(Paciente.status == StatusPaciente.ATIVO)
    ).one()
    total = s.exec(select(func.count()).select_from(Paciente)).one()
    atendidos, sessoes = _contar_sessoes(s, primeiro_dia_mes(hoje), hoje + timedelta(days=1))
    anterior = mes_anterior(hoje)
    ultimo_dia_anterior = calendar.monthrange(anterior.year, anterior.month)[1]
    dia = min(hoje.day, ultimo_dia_anterior)
    atendidos_ant, sessoes_ant = _contar_sessoes(s, anterior, anterior.replace(day=dia) + timedelta(days=1))
    return Resumo(ativos, total, atendidos, atendidos_ant, sessoes, sessoes_ant, dia)


@dataclass
class Semana:
    inicio: date  # domingo
    total: int
    atual: bool


def sessoes_por_semana(s: Session, hoje: date, semanas: int = 8) -> list[Semana]:
    """Total de sessões nas últimas N semanas (domingo a sábado), a atual por último."""
    inicio_atual = hoje - timedelta(days=(hoje.weekday() + 1) % 7)
    primeira = inicio_atual - timedelta(weeks=semanas - 1)
    datas = s.exec(
        select(Sessao.data_sessao).where(Sessao.data_sessao >= primeira, Sessao.data_sessao <= hoje, SO_ORIGINAIS)
    ).all()
    contagem = [0] * semanas
    for d in datas:
        contagem[(d - primeira).days // 7] += 1
    return [
        Semana(primeira + timedelta(weeks=i), contagem[i], i == semanas - 1) for i in range(semanas)
    ]


def dias_com_sessao(s: Session, ano: int, mes: int) -> set[date]:
    de, ate = _intervalo(date(ano, mes, 1))
    datas = s.exec(
        select(Sessao.data_sessao).where(Sessao.data_sessao >= de, Sessao.data_sessao < ate, SO_ORIGINAIS).distinct()
    ).all()
    return set(datas)


def sessoes_do_dia(s: Session, dia: date) -> list[tuple[Sessao, Paciente]]:
    return list(
        s.exec(
            select(Sessao, Paciente)
            .join(Paciente)
            .where(Sessao.data_sessao == dia, SO_ORIGINAIS)
            .order_by(Sessao.data_registro)
        ).all()
    )


@dataclass
class SemSessao:
    paciente: Paciente
    ultima: date | None
    dias: int | None


def ativos_sem_sessao(s: Session, hoje: date, limite: int = 8) -> list[SemSessao]:
    """Pacientes ativos sem sessão há mais de 30 dias (ou nunca), os mais antigos primeiro."""
    ultima = func.max(Sessao.data_sessao).label("ultima")
    linhas = s.exec(
        select(Paciente, ultima)
        .outerjoin(Sessao)
        .where(Paciente.status == StatusPaciente.ATIVO)
        .group_by(Paciente.id)
    ).all()
    corte = hoje - timedelta(days=DIAS_SEM_SESSAO_ALERTA)
    atrasados = [
        SemSessao(p, u, (hoje - u).days if u else None)
        for p, u in linhas
        if u is None or u < corte
    ]
    atrasados.sort(key=lambda x: (x.ultima is not None, x.ultima or date.min))
    return atrasados[:limite]


# ---------- pacientes ----------

def normalizar(texto: str) -> str:
    """Minúsculas e sem acento: "José" e "jose" ficam iguais."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def pacientes_semelhantes(s: Session, nome: str, limite: int = 6) -> list[Paciente]:
    """Pacientes cujo nome contém todas as palavras digitadas (ignora acento e maiúsculas)."""
    palavras = [p for p in normalizar(nome).split() if len(p) >= 2]
    if not palavras:
        return []
    encontrados = [
        p for p in s.exec(select(Paciente).order_by(Paciente.nome)).all()
        if all(palavra in normalizar(p.nome) for palavra in palavras)
    ]
    return encontrados[:limite]


@dataclass
class LinhaPaciente:
    paciente: Paciente
    ultima: date | None
    total_sessoes: int


def listar_pacientes(s: Session, busca: str = "", status: StatusPaciente | None = None) -> list[LinhaPaciente]:
    consulta = (
        select(Paciente, func.max(Sessao.data_sessao), func.count(col(Sessao.id)))
        .outerjoin(Sessao, _sessoes_do_paciente_na_lista)
        .group_by(Paciente.id)
        .order_by(Paciente.nome)
    )
    if status:
        consulta = consulta.where(Paciente.status == status)
    linhas = [LinhaPaciente(p, u, n) for p, u, n in s.exec(consulta).all()]
    if busca:
        termos = normalizar(busca).split()
        linhas = [l for l in linhas if all(t in normalizar(l.paciente.nome) for t in termos)]
    return linhas


def pacientes_recentes(s: Session, limite: int = 6) -> list[LinhaPaciente]:
    """Últimos cadastrados, com a contagem de sessões (útil ao migrar fichas do papel)."""
    consulta = (
        select(Paciente, func.max(Sessao.data_sessao), func.count(col(Sessao.id)))
        .outerjoin(Sessao, _sessoes_do_paciente_na_lista)
        .group_by(Paciente.id)
        .order_by(col(Paciente.criado_em).desc(), col(Paciente.id).desc())
        .limit(limite)
    )
    return [LinhaPaciente(p, u, n) for p, u, n in s.exec(consulta).all()]


# Correção (ADR 0012) é uma sessão com corrige_sessao_id preenchido. Ela NÃO conta como sessão:
# aparece junto da original. Por isso todas as contagens e listas usam SO_ORIGINAIS.
SO_ORIGINAIS = Sessao.corrige_sessao_id.is_(None)
_sessoes_do_paciente_na_lista = and_(Sessao.paciente_id == Paciente.id, SO_ORIGINAIS)


def correcoes_por_sessao(s: Session, paciente_id: int) -> dict[int, list[Sessao]]:
    """Correções do paciente, agrupadas pelo id da sessão que corrigem."""
    lista = s.exec(
        select(Sessao).where(Sessao.paciente_id == paciente_id, Sessao.corrige_sessao_id.is_not(None))
        .order_by(col(Sessao.data_registro), col(Sessao.id))
    ).all()
    grupos: dict[int, list[Sessao]] = {}
    for correcao in lista:
        grupos.setdefault(correcao.corrige_sessao_id, []).append(correcao)
    return grupos


def sessoes_do_paciente(s: Session, paciente_id: int, limite: int | None = None) -> list[Sessao]:
    """Sessões do paciente, da mais recente para a mais antiga."""
    consulta = (
        select(Sessao)
        .where(Sessao.paciente_id == paciente_id, SO_ORIGINAIS)
        .order_by(col(Sessao.data_sessao).desc(), col(Sessao.data_registro).desc())
    )
    if limite:
        consulta = consulta.limit(limite)
    return list(s.exec(consulta).all())


def pacientes_para_sessao(s: Session) -> list[Paciente]:
    """Ativos primeiro (por nome), depois os demais: sessões antigas podem ser de quem já teve alta."""
    todos = s.exec(select(Paciente).order_by(Paciente.nome)).all()
    return sorted(todos, key=lambda p: p.status != StatusPaciente.ATIVO)


# ---------- validação dos formulários ----------

def validar_paciente(
    nome: str, nascimento: date | None, contato: str, responsavel: str, data_inicio: date | None, hoje: date
) -> dict[str, str]:
    erros: dict[str, str] = {}
    if not nome.strip():
        erros["nome"] = "Informe o nome."
    if nascimento is None:
        erros["nascimento"] = "Informe a data de nascimento."
    elif nascimento > hoje:
        erros["nascimento"] = "A data de nascimento não pode ser no futuro."
    elif idade(nascimento, hoje) < 18 and not responsavel.strip():
        erros["responsavel"] = "Paciente menor de idade: informe o responsável."
    if not contato.strip():
        erros["contato"] = "Informe um contato."
    if data_inicio is None:
        erros["data_inicio"] = "Informe a data de início."
    elif data_inicio > hoje:
        erros["data_inicio"] = "A data de início não pode ser no futuro."
    return erros


def validar_sessao(paciente: Paciente | None, data_sessao: date | None, observacao: str, hoje: date) -> dict[str, str]:
    erros: dict[str, str] = {}
    if paciente is None:
        erros["paciente_id"] = "Escolha o paciente."
    if data_sessao is None:
        erros["data_sessao"] = "Informe a data da sessão."
    elif data_sessao > hoje:
        erros["data_sessao"] = "A data da sessão não pode ser no futuro."
    if not observacao.strip():
        erros["observacao"] = "Escreva a observação da sessão."
    return erros


ORIGEM_ROTULO = {
    OrigemSessao.ATENDIMENTO: "Atendimento",
    OrigemSessao.MIGRADO_PAPEL: "Migrado do papel",
}
STATUS_ROTULO = {
    StatusPaciente.ATIVO: "Ativo",
    StatusPaciente.ALTA: "Alta",
    StatusPaciente.ARQUIVO: "Arquivo",
}
