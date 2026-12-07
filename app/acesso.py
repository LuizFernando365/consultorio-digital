"""Login: senha com Argon2 e sessões de navegador que expiram por inatividade (ADR 0004)."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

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


def validar_cadastro(nome: str, senha: str, confirmacao: str) -> dict[str, str]:
    erros = {}
    if not nome.strip():
        erros["nome"] = "Informe seu nome."
    if len(senha) < SENHA_MINIMA:
        erros["senha"] = f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres."
    elif senha != confirmacao:
        erros["confirmacao"] = "As duas senhas não são iguais."
    return erros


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
            return None
        aberta.ultimo_uso = agora
        return aberta.nome

    def fechar(self, codigo: str | None) -> None:
        self._abertas.pop(codigo or "", None)
