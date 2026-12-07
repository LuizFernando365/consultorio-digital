"""Tabelas do banco. Fase 1: Usuaria, RegistroAcesso, Paciente e Sessao."""

from datetime import date, datetime
from enum import Enum

from sqlmodel import Field, SQLModel


def agora() -> datetime:
    """Data/hora atual com o fuso do computador (o SQLModel exige fuso)."""
    return datetime.now().astimezone()


class StatusPaciente(str, Enum):
    ATIVO = "ativo"
    ALTA = "alta"
    ARQUIVO = "arquivo"


class OrigemSessao(str, Enum):
    ATENDIMENTO = "atendimento"
    MIGRADO_PAPEL = "migrado_papel"


class EventoAcesso(str, Enum):
    PRIMEIRO_ACESSO = "primeiro_acesso"
    ENTRADA = "entrada"
    SENHA_ERRADA = "senha_errada"
    SAIDA = "saida"
    BLOQUEIO = "bloqueio"  # sessão encerrada por inatividade
    SENHA_REDEFINIDA = "senha_redefinida"


class RegistroAcesso(SQLModel, table=True):
    """Log de acesso (requisito 8). Só eventos de login: nenhum dado de paciente, nenhuma senha."""

    id: int | None = Field(default=None, primary_key=True)
    quando: datetime = Field(default_factory=agora, index=True)  # gravado em UTC
    evento: EventoAcesso
    detalhe: str | None = None


class Usuaria(SQLModel, table=True):
    """Quem usa o sistema (uma só pessoa). Criada no primeiro acesso."""

    id: int | None = Field(default=None, primary_key=True)
    nome: str
    # Hash Argon2 da senha. A senha em si nunca é guardada (ver ADR 0004).
    senha_hash: str
    criado_em: datetime = Field(default_factory=agora)


class Paciente(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nome: str = Field(index=True)
    nascimento: date
    contato: str
    responsavel: str | None = None  # obrigatório na prática se for menor de idade
    data_inicio: date
    # Paciente nunca é apagado: só muda de status.
    status: StatusPaciente = StatusPaciente.ATIVO
    criado_em: datetime = Field(default_factory=agora)


class Sessao(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    paciente_id: int = Field(foreign_key="paciente.id", index=True)
    # Quando a sessão aconteceu. Só a data, sem hora e sem fuso (ver ADR 0002):
    # fichas do papel não têm hora, e um fuso poderia mudar o dia.
    data_sessao: date
    # Quando foi digitada no sistema. Data e hora com fuso, gravada em UTC.
    data_registro: datetime = Field(default_factory=agora)
    origem: OrigemSessao = OrigemSessao.ATENDIMENTO
    observacao: str
    # Texto nunca é sobrescrito: uma correção é uma nova Sessao apontando para a original.
    corrige_sessao_id: int | None = Field(default=None, foreign_key="sessao.id")
