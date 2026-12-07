"""Login: senha com Argon2, sessões que expiram por inatividade (ADR 0004) e log de acesso (ADR 0005)."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlmodel import Session, col, func, select

from app.models import EventoAcesso, RegistroAcesso, Usuaria, agora

COOKIE = "consultorio_sessao"
SENHA_MINIMA = 8

_hasher = PasswordHasher()  # Argon2id com os parâmetros recomendados pela biblioteca


# ---------- senha ----------

def gerar_hash(senha: str) -> str:
    return _hasher.hash(senha)


def senha_confere(senha_hash: str, senha: str) -> bool:
    try:
        return _hasher.verify(senha_hash, senha)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def precisa_novo_hash(senha_hash: str) -> bool:
    """True se o hash foi feito com parâmetros antigos (a biblioteca ficou mais forte)."""
    return _hasher.check_needs_rehash(senha_hash)


def validar_senha(senha: str, confirmacao: str) -> dict[str, str]:
    if len(senha) < SENHA_MINIMA:
        return {"senha": f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres."}
    if senha != confirmacao:
        return {"confirmacao": "As duas senhas não são iguais."}
    return {}


def validar_cadastro(nome: str, senha: str, confirmacao: str) -> dict[str, str]:
    erros = {} if nome.strip() else {"nome": "Informe seu nome."}
    return erros | validar_senha(senha, confirmacao)


def redefinir_senha(s: Session, senha: str, confirmacao: str, detalhe: str) -> dict[str, str]:
    """Troca a senha da usuária e registra no log. Devolve os erros (vazio = deu certo)."""
    usuaria = s.exec(select(Usuaria)).first()
    if usuaria is None:
        return {"usuaria": "Ainda não existe senha. Abra o sistema e faça o primeiro acesso."}
    erros = validar_senha(senha, confirmacao)
    if erros:
        return erros
    usuaria.senha_hash = gerar_hash(senha)
    s.add(usuaria)
    registrar(s, EventoAcesso.SENHA_REDEFINIDA, detalhe)
    return {}


# ---------- log de acesso ----------

EVENTO_ROTULO = {
    EventoAcesso.PRIMEIRO_ACESSO: "Primeiro acesso",
    EventoAcesso.ENTRADA: "Entrada",
    EventoAcesso.SENHA_ERRADA: "Senha errada",
    EventoAcesso.SAIDA: "Saída",
    EventoAcesso.BLOQUEIO: "Bloqueio por inatividade",
    EventoAcesso.SENHA_REDEFINIDA: "Senha redefinida",
}
EVENTOS_ATENCAO = {EventoAcesso.SENHA_ERRADA, EventoAcesso.SENHA_REDEFINIDA}
ENTRADAS = (EventoAcesso.ENTRADA, EventoAcesso.PRIMEIRO_ACESSO)


def registrar(s: Session, evento: EventoAcesso, detalhe: str | None = None) -> None:
    """Grava um evento no log (e salva no banco). O log nunca é apagado nem editado."""
    s.add(RegistroAcesso(evento=evento, detalhe=detalhe))
    s.commit()


def ultimos_registros(s: Session, limite: int = 200) -> list[RegistroAcesso]:
    consulta = select(RegistroAcesso).order_by(col(RegistroAcesso.quando).desc(), col(RegistroAcesso.id).desc())
    return list(s.exec(consulta.limit(limite)))


@dataclass
class ResumoAcessos:
    acesso_anterior: datetime | None  # a entrada antes da atual
    contagem: dict[EventoAcesso, int]  # últimos 30 dias
    dias: int = 30


def resumo_acessos(s: Session, dias: int = 30) -> ResumoAcessos:
    entradas = s.exec(
        select(RegistroAcesso.quando).where(col(RegistroAcesso.evento).in_(ENTRADAS))
        .order_by(col(RegistroAcesso.quando).desc()).limit(2)
    ).all()
    desde = agora() - timedelta(days=dias)
    linhas = s.exec(
        select(RegistroAcesso.evento, func.count()).where(RegistroAcesso.quando >= desde)
        .group_by(RegistroAcesso.evento)
    ).all()
    contagem = {evento: 0 for evento in EventoAcesso} | dict(linhas)
    return ResumoAcessos(entradas[1] if len(entradas) > 1 else None, contagem, dias)


# ---------- sessões do navegador ----------

@dataclass
class _Aberta:
    nome: str
    ultimo_uso: float


class Sessoes:
    """Sessões abertas, guardadas só na memória do servidor.

    Cada login gera um código aleatório que vai num cookie. Se o código ficar
    sem uso por mais que o limite, ele deixa de valer. Fechar o servidor
    encerra todas as sessões.
    """

    def __init__(self, minutos: int, relogio: Callable[[], float] = time.monotonic):
        self.limite = minutos * 60
        self._relogio = relogio
        self._abertas: dict[str, _Aberta] = {}
        # Códigos que venceram por inatividade e ainda não viraram registro no log.
        self._vencidas: set[str] = set()

    def abrir(self, nome: str) -> str:
        codigo = secrets.token_urlsafe(32)
        self._abertas[codigo] = _Aberta(nome, self._relogio())
        return codigo

    def usar(self, codigo: str | None) -> str | None:
        """Confere o código e renova o prazo. Devolve o nome da usuária ou None."""
        aberta = self._abertas.get(codigo or "")
        if aberta is None:
            return None
        agora = self._relogio()
        if agora - aberta.ultimo_uso > self.limite:
            del self._abertas[codigo]
            self._vencidas.add(codigo)
            return None
        aberta.ultimo_uso = agora
        return aberta.nome

    def fechar(self, codigo: str | None) -> bool:
        """Encerra a sessão. True se ela existia (aberta ou vencida), para registrar no log uma vez só."""
        codigo = codigo or ""
        vencida = codigo in self._vencidas
        self._vencidas.discard(codigo)
        return self._abertas.pop(codigo, None) is not None or vencida
