"""Valor das sessões, pagamento e relatório mensal (ADR 0010).

Regras:
- O valor é guardado em centavos inteiros (R$ 100,00 -> 10000).
- Uma sessão nasce "pendente". Só entra nos ganhos depois que a terapeuta marca "pago".
- O mês de uma sessão é o mês da DATA DA SESSÃO, tanto no painel quanto no relatório,
  para os dois números sempre baterem.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from sqlmodel import Session, col, select

from app.models import Paciente, Sessao, StatusPagamento, agora
from app.servicos import mes_seguinte, primeiro_dia_mes

VALOR_MAXIMO = 100_000_00  # R$ 100.000,00: acima disso é quase certamente erro de digitação
ERRO_VALOR = "Valor inválido. Use só números, por exemplo 150 ou 150,00."


# ---------- dinheiro ----------

def ler_valor(texto: str | None) -> int | None:
    """Converte o que a usuária digitou em centavos. Vazio -> None. Inválido -> ValueError.

    Aceita "150", "150,5", "150,50", "1.500", "1.500,00" e "R$ 150".
    """
    limpo = (texto or "").replace("R$", "").replace(" ", "").strip()
    if not limpo:
        return None
    if not re.fullmatch(r"\d{1,3}(\.\d{3})*(,\d{1,2})?|\d+(,\d{1,2})?", limpo):
        raise ValueError(ERRO_VALOR)
    reais, _, centavos = limpo.replace(".", "").partition(",")
    total = int(reais) * 100 + int(centavos.ljust(2, "0") or 0)
    if total > VALOR_MAXIMO:
        raise ValueError("Valor alto demais. Confira se digitou certo.")
    return total


def reais(centavos: int | None) -> str:
    """10000 -> "R$ 100,00"; 123456 -> "R$ 1.234,56"; None -> "—"."""
    if centavos is None:
        return "—"
    inteiro, resto = divmod(centavos, 100)
    return f"R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


def reais_com_sinal(centavos: int) -> str:
    """Para saldos, que podem ficar negativos: -10000 -> "−R$ 100,00"."""
    return ("−" if centavos < 0 else "") + reais(abs(centavos))


def valor_para_campo(centavos: int | None) -> str:
    """Formato para devolver ao campo do formulário: 10000 -> "100,00"."""
    return "" if centavos is None else reais(centavos).removeprefix("R$ ")


# ---------- pagamento ----------

def marcar_pago(s: Session, sessao: Sessao) -> None:
    if sessao.pagamento != StatusPagamento.PAGO:
        sessao.pagamento = StatusPagamento.PAGO
        sessao.pago_em = agora()
        s.add(sessao)
        s.commit()


def desfazer_pagamento(s: Session, sessao: Sessao) -> None:
    """Para quando marcou "pago" por engano."""
    if sessao.pagamento != StatusPagamento.PENDENTE:
        sessao.pagamento = StatusPagamento.PENDENTE
        sessao.pago_em = None
        s.add(sessao)
        s.commit()


# ---------- ganhos e relatório ----------

def _sessoes_do_mes(mes: date):
    inicio = primeiro_dia_mes(mes)
    return (Sessao.data_sessao >= inicio, Sessao.data_sessao < mes_seguinte(inicio), Sessao.corrige_sessao_id.is_(None))


@dataclass
class Ganhos:
    recebido: int = 0  # centavos das sessões do mês marcadas como pagas
    a_receber: int = 0  # centavos das sessões do mês com valor e ainda pendentes
    sessoes_pendentes: int = 0


def ganhos_do_mes(s: Session, mes: date) -> Ganhos:
    ganhos = Ganhos()
    sessoes = s.exec(select(Sessao).where(*_sessoes_do_mes(mes), col(Sessao.valor_centavos).is_not(None)))
    for sessao in sessoes:
        if sessao.pagamento == StatusPagamento.PAGO:
            ganhos.recebido += sessao.valor_centavos
        else:
            ganhos.a_receber += sessao.valor_centavos
            ganhos.sessoes_pendentes += 1
    return ganhos


@dataclass
class LinhaRelatorio:
    paciente: Paciente
    sessoes: int = 0
    pago: int = 0  # centavos
    a_receber: int = 0  # centavos
    pendentes: list[Sessao] = field(default_factory=list)


@dataclass
class Relatorio:
    mes: date
    linhas: list[LinhaRelatorio]

    @property
    def total_sessoes(self) -> int:
        return sum(linha.sessoes for linha in self.linhas)

    @property
    def total_pago(self) -> int:
        return sum(linha.pago for linha in self.linhas)

    @property
    def total_a_receber(self) -> int:
        return sum(linha.a_receber for linha in self.linhas)

    @property
    def pendentes(self) -> list[tuple[Paciente, Sessao]]:
        """Sessões do mês com valor e ainda não pagas, da mais antiga para a mais nova."""
        lista = [(linha.paciente, sessao) for linha in self.linhas for sessao in linha.pendentes]
        return sorted(lista, key=lambda par: (par[1].data_sessao, par[1].id))


def relatorio_mensal(s: Session, mes: date) -> Relatorio:
    """Todos os pacientes com sessão no mês: quantas sessões fizeram e quanto pagaram por elas."""
    consulta = (
        select(Sessao, Paciente)
        .join(Paciente)
        .where(*_sessoes_do_mes(mes))
        .order_by(Sessao.data_sessao, Sessao.id)
    )
    por_paciente: dict[int, LinhaRelatorio] = {}
    for sessao, paciente in s.exec(consulta):
        linha = por_paciente.setdefault(paciente.id, LinhaRelatorio(paciente))
        linha.sessoes += 1
        if sessao.valor_centavos is None:
            continue
        if sessao.pagamento == StatusPagamento.PAGO:
            linha.pago += sessao.valor_centavos
        else:
            linha.a_receber += sessao.valor_centavos
            linha.pendentes.append(sessao)
    linhas = sorted(por_paciente.values(), key=lambda linha: linha.paciente.nome.casefold())
    return Relatorio(primeiro_dia_mes(mes), linhas)
