"""Redefine a senha esquecida, sem perder nenhum dado.

Rodar no computador do consultório, com o sistema fechado:
    .venv\\Scripts\\python -m scripts.redefinir_senha

Por que é seguro: o script precisa da chave do banco (no .env). Sem ela o banco
nem abre. Ou seja, só quem tem acesso a este computador consegue usar. A senha
de login não é a chave do banco: trocar a senha não mexe nos prontuários.
Cada redefinição fica registrada no log de acesso.
"""

import getpass
import sys
from collections.abc import Callable

from sqlalchemy import Engine
from sqlmodel import Session, select

from app import acesso
from app.db import criar_engine
from app.models import Usuaria

DETALHE = "pelo script de redefinição"
TENTATIVAS = 3


def main(engine: Engine | None = None, perguntar: Callable[[str], str] = getpass.getpass) -> int:
    """Pergunta a nova senha (sem mostrar na tela) e grava. Devolve 0 se deu certo."""
    with Session(engine or criar_engine()) as s:
        usuaria = s.exec(select(Usuaria)).first()
        if usuaria is None:
            print("Ainda não existe senha. Abra o sistema e faça o primeiro acesso.")
            return 1
        print(f"Redefinir a senha de {usuaria.nome}.")
        print(f"A senha precisa ter pelo menos {acesso.SENHA_MINIMA} caracteres. O que você digita não aparece.")
        for _ in range(TENTATIVAS):
            senha = perguntar("Nova senha: ")
            confirmacao = perguntar("Repita a nova senha: ")
            erros = acesso.redefinir_senha(s, senha, confirmacao, DETALHE)
            if not erros:
                print("Senha redefinida. Se o sistema estiver aberto, feche e abra de novo.")
                return 0
            print(*erros.values())
        print("Nada foi alterado.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
