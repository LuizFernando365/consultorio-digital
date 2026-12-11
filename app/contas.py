"""Finanças: contas, lançamentos do mês e a transferência fixa entre contas (ADR 0018).

Regras (servem para a terapeuta, para outro profissional ou para uma empresa):
- O sistema começa sem nenhuma conta: cada pessoa cadastra as suas.
- Cada conta pode ter UMA entrada automática: o faturamento do sistema (os atendimentos pagos no mês,
  o mesmo número do painel) ou uma transferência fixa de outra conta (salário, pró-labore, reserva...).
- Em qualquer conta se lançam à mão despesas e entradas (aluguel recebido, venda, rendimento...).
- Cada mês é separado, como o faturamento. O mês só é "aberto" quando chega: nesse momento ele começa
  com os lançamentos FIXOS do último mês aberto e com as transferências fixas. Os variáveis não passam.
- Saldo = entradas − transferências que saem − despesas. Conta que não recebe nada mostra
  só o total das despesas.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, or_, select

from app import financeiro
from app.models import ContaFinanceira, EntradaConta, Lancamento, MesFinanceiro, Transferencia
from app.servicos import primeiro_dia_mes

ROTULO_ENTRADA = {
    EntradaConta.FATURAMENTO: "Faturamento do sistema",
    EntradaConta.TRANSFERENCIA: "Transferência fixa de outra conta",
    EntradaConta.NENHUMA: "Sem entrada automática",
}
AJUDA_ENTRADA = {
    EntradaConta.FATURAMENTO: "Os atendimentos marcados como pagos entram sozinhos nesta conta, mês a mês. "
                              "Só uma conta pode receber o faturamento.",
    EntradaConta.TRANSFERENCIA: "Um valor que sai de outra conta todo mês, como salário, pró-labore, "
                                "retirada dos sócios ou reserva.",
    EntradaConta.NENHUMA: "Só o que você lançar à mão: despesas e, se houver, entradas avulsas.",
}
ROTULO_FIXO_PADRAO = "Transferência fixa"


# ---------- contas ----------

def contas_ativas(s: Session) -> list[ContaFinanceira]:
    return list(s.exec(select(ContaFinanceira).where(ContaFinanceira.ativa).order_by(ContaFinanceira.id)))


@dataclass
class DadosConta:
    nome: str
    entrada: EntradaConta
    origem_id: int | None = None
    valor_fixo_centavos: int | None = None
    rotulo_fixo: str | None = None


def validar_conta(
    s: Session, nome: str, entrada: str, origem_id: str, valor: str, rotulo: str, conta_id: int | None = None
) -> tuple[dict[str, str], DadosConta | None]:
    erros: dict[str, str] = {}
    nome = " ".join(nome.split())
    outras = [c for c in contas_ativas(s) if c.id != conta_id]
    if not nome:
        erros["nome"] = "Informe o nome da conta, por exemplo o nome do banco."
    elif any(c.nome.casefold() == nome.casefold() for c in outras):
        erros["nome"] = "Já existe uma conta com esse nome."
    if entrada not in {e.value for e in EntradaConta}:
        erros["entrada"] = "Escolha como o dinheiro entra nesta conta."
        return erros, None
    dados = DadosConta(nome, EntradaConta(entrada))
    if dados.entrada == EntradaConta.FATURAMENTO:
        dona = next((c for c in outras if c.entrada == EntradaConta.FATURAMENTO), None)
        if dona:
            erros["entrada"] = f"O faturamento já cai na conta {dona.nome}. Só uma conta pode recebê-lo."
    elif dados.entrada == EntradaConta.TRANSFERENCIA:
        origem = next((c for c in outras if str(c.id) == origem_id), None)
        if origem is None:
            erros["origem_id"] = "Escolha de qual conta sai o valor fixo."
        else:
            dados.origem_id = origem.id
        try:
            dados.valor_fixo_centavos = financeiro.ler_valor(valor)
        except ValueError as erro:
            erros["valor"] = str(erro)
        else:
            if dados.valor_fixo_centavos is None:
                erros["valor"] = "Informe o valor que entra todo mês."
        dados.rotulo_fixo = " ".join(rotulo.split()) or ROTULO_FIXO_PADRAO
    return erros, (None if erros else dados)


def salvar_conta(s: Session, conta: ContaFinanceira, dados: DadosConta, hoje: date) -> ContaFinanceira:
    """Cria ou altera a conta. Se o mês atual já está aberto, o valor fixo dele acompanha a mudança."""
    conta.nome, conta.entrada = dados.nome, dados.entrada
    conta.origem_id, conta.valor_fixo_centavos = dados.origem_id, dados.valor_fixo_centavos
    conta.rotulo_fixo = dados.rotulo_fixo
    s.add(conta)
    s.commit()
    mes = primeiro_dia_mes(hoje)
    if s.get(MesFinanceiro, mes) is not None:
        atual = s.exec(select(Transferencia).where(Transferencia.mes == mes, Transferencia.destino_id == conta.id)).first()
        if conta.entrada == EntradaConta.TRANSFERENCIA:
            atual = atual or Transferencia(mes=mes, destino_id=conta.id, origem_id=0, rotulo="", valor_centavos=0)
            atual.origem_id, atual.rotulo, atual.valor_centavos = conta.origem_id, conta.rotulo_fixo, conta.valor_fixo_centavos
            s.add(atual)
        elif atual is not None:
            s.delete(atual)
        s.commit()
    return conta


def remover_conta(s: Session, conta: ContaFinanceira, hoje: date) -> str:
    """Devolve a mensagem para a tela. Conta com histórico só sai dos meses seguintes."""
    dependente = next((c for c in contas_ativas(s) if c.origem_id == conta.id and c.entrada == EntradaConta.TRANSFERENCIA), None)
    if dependente:
        return f"A conta {dependente.nome} recebe o valor fixo desta. Mude a conta {dependente.nome} antes."
    mes = primeiro_dia_mes(hoje)
    s.exec(delete(Transferencia).where(Transferencia.mes == mes, Transferencia.destino_id == conta.id))
    tem_historico = s.exec(select(Lancamento.id).where(Lancamento.conta_id == conta.id)).first() or s.exec(
        select(Transferencia.id).where(or_(Transferencia.origem_id == conta.id, Transferencia.destino_id == conta.id))
    ).first()
    if tem_historico:
        conta.ativa = False
        s.add(conta)
        s.commit()
        return f"A conta {conta.nome} foi removida. Os meses já registrados continuam guardados."
    s.delete(conta)
    s.commit()
    return f"A conta {conta.nome} foi removida."


# ---------- abrir o mês ----------

def mes_aberto(s: Session, mes: date) -> bool:
    return s.get(MesFinanceiro, primeiro_dia_mes(mes)) is not None


def abrir_mes_atual(s: Session, hoje: date) -> None:
    """Na primeira visita do mês: copia os lançamentos fixos do último mês aberto e cria as transferências fixas."""
    mes = primeiro_dia_mes(hoje)
    if mes_aberto(s, mes):
        return
    anterior = s.exec(select(MesFinanceiro.mes).where(MesFinanceiro.mes < mes).order_by(col(MesFinanceiro.mes).desc())).first()
    ativas = {c.id: c for c in contas_ativas(s)}
    try:
        s.add(MesFinanceiro(mes=mes))
        s.flush()  # se outra aba abriu o mês ao mesmo tempo, para aqui e não copia em dobro
    except IntegrityError:
        s.rollback()
        return
    if anterior is not None:
        fixos = s.exec(select(Lancamento).where(Lancamento.mes == anterior, Lancamento.fixa).order_by(Lancamento.id))
        for item in fixos:
            if item.conta_id in ativas:
                s.add(Lancamento(conta_id=item.conta_id, mes=mes, nome=item.nome, valor_centavos=item.valor_centavos,
                                 receita=item.receita, fixa=True, descricao=item.descricao))
    for conta in ativas.values():
        if conta.entrada == EntradaConta.TRANSFERENCIA and conta.origem_id in ativas:
            s.add(Transferencia(mes=mes, origem_id=conta.origem_id, destino_id=conta.id,
                                rotulo=conta.rotulo_fixo or ROTULO_FIXO_PADRAO, valor_centavos=conta.valor_fixo_centavos or 0))
    s.commit()


# ---------- o mês na tela ----------

@dataclass
class CartaoConta:
    conta: ContaFinanceira
    faturamento: int | None = None  # centavos; só na conta que recebe o faturamento
    entradas: list[Transferencia] = field(default_factory=list)  # transferências fixas que chegam
    receitas: list[Lancamento] = field(default_factory=list)  # entradas lançadas à mão
    saidas: list[Transferencia] = field(default_factory=list)  # transferências fixas que saem
    despesas: list[Lancamento] = field(default_factory=list)

    @property
    def tem_entrada(self) -> bool:
        return self.faturamento is not None or bool(self.entradas) or bool(self.receitas)

    @property
    def total_entradas(self) -> int:
        return ((self.faturamento or 0) + sum(t.valor_centavos for t in self.entradas)
                + sum(r.valor_centavos for r in self.receitas))

    @property
    def total_saidas(self) -> int:
        return sum(t.valor_centavos for t in self.saidas)

    @property
    def total_despesas(self) -> int:
        return sum(d.valor_centavos for d in self.despesas)

    @property
    def saldo(self) -> int:
        return self.total_entradas - self.total_saidas - self.total_despesas


@dataclass
class MesNaTela:
    mes: date
    aberto: bool
    cartoes: list[CartaoConta]

    @property
    def total_despesas(self) -> int:
        return sum(c.total_despesas for c in self.cartoes)

    @property
    def nomes(self) -> dict[int, str]:
        return {c.conta.id: c.conta.nome for c in self.cartoes}


def mes_na_tela(s: Session, mes: date) -> MesNaTela:
    mes = primeiro_dia_mes(mes)
    if not mes_aberto(s, mes):
        return MesNaTela(mes, False, [])
    lancamentos = list(s.exec(select(Lancamento).where(Lancamento.mes == mes).order_by(Lancamento.id)))
    transferencias = list(s.exec(select(Transferencia).where(Transferencia.mes == mes).order_by(Transferencia.id)))
    # As contas ativas e as removidas que têm algo registrado neste mês.
    ids = {item.conta_id for item in lancamentos} | {t.origem_id for t in transferencias} | {t.destino_id for t in transferencias}
    contas = s.exec(
        select(ContaFinanceira).where(or_(ContaFinanceira.ativa, col(ContaFinanceira.id).in_(ids))).order_by(ContaFinanceira.id)
    )
    cartoes = {c.id: CartaoConta(c) for c in contas}
    for item in lancamentos:
        cartao = cartoes[item.conta_id]
        (cartao.receitas if item.receita else cartao.despesas).append(item)
    for t in transferencias:
        cartoes[t.origem_id].saidas.append(t)
        cartoes[t.destino_id].entradas.append(t)
    faturamento = financeiro.ganhos_do_mes(s, mes).recebido
    for cartao in cartoes.values():
        if cartao.conta.ativa and cartao.conta.entrada == EntradaConta.FATURAMENTO:
            cartao.faturamento = faturamento
    return MesNaTela(mes, True, list(cartoes.values()))


# ---------- lançamentos e transferência fixa ----------

LIMITE_NOME = 80
LIMITE_DESCRICAO = 500


def validar_lancamento(nome: str, valor: str, tipo: str, descricao: str = "") -> tuple[dict[str, str], int | None]:
    erros: dict[str, str] = {}
    centavos = None
    if not nome.strip():
        erros["nome"] = "Informe o nome."
    elif len(nome.strip()) > LIMITE_NOME:
        erros["nome"] = f"Use até {LIMITE_NOME} caracteres."
    try:
        centavos = financeiro.ler_valor(valor)
    except ValueError as erro:
        erros["valor"] = str(erro)
    else:
        if centavos is None:
            erros["valor"] = "Informe o valor."
    if tipo not in {"fixa", "variavel"}:
        erros["tipo"] = "Escolha se é fixo ou variável."
    if len(descricao.strip()) > LIMITE_DESCRICAO:
        erros["descricao"] = f"Use até {LIMITE_DESCRICAO} caracteres."
    return erros, centavos


def mudar_valor_fixo(s: Session, transferencia: Transferencia, centavos: int, hoje: date) -> None:
    """No mês atual, o valor novo também vale para os meses seguintes."""
    transferencia.valor_centavos = centavos
    s.add(transferencia)
    if transferencia.mes == primeiro_dia_mes(hoje):
        destino = s.get(ContaFinanceira, transferencia.destino_id)
        if destino and destino.ativa and destino.entrada == EntradaConta.TRANSFERENCIA:
            destino.valor_fixo_centavos = centavos
            s.add(destino)
    s.commit()
