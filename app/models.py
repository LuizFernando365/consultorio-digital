"""Tabelas do banco: Usuaria, RegistroAcesso, RegistroBackup, Paciente, Sessao (com pagamento), Anexo, PreparoSessao
e as finanças (ContaFinanceira, MesFinanceiro, Lancamento, Transferencia)."""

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


class StatusPagamento(str, Enum):
    PENDENTE = "pendente"
    PAGO = "pago"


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


class RegistroBackup(SQLModel, table=True):
    """Cada execução do backup (Fase 2, ADR 0008). O aviso na tela olha o último com ok=True."""

    id: int | None = Field(default=None, primary_key=True)
    quando: datetime = Field(default_factory=agora, index=True)  # gravado em UTC
    ok: bool
    arquivo: str  # nome da cópia, ex.: consultorio-2026-12-07_123000.db
    tamanho: int | None = None  # bytes
    detalhe: str | None = None  # motivo da falha (nunca dado de paciente)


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
    # Documento e endereço: opcionais, pacientes cadastrados antes deles não têm.
    cpf: str | None = None  # só os 11 números
    cep: str | None = None  # só os 8 números
    logradouro: str | None = None  # rua, avenida...
    numero: str | None = None  # texto: aceita "s/n"
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    uf: str | None = None  # sigla do estado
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
    # Pagamento (ADR 0010). Valor em centavos inteiros: dinheiro em float erra centavos.
    # Ao contrário do texto, o pagamento pode mudar: pendente -> pago (e desfazer, se marcou errado).
    valor_centavos: int | None = None
    pagamento: StatusPagamento = StatusPagamento.PENDENTE
    pago_em: datetime | None = None


class Anexo(SQLModel, table=True):
    """PDF, JPG ou PNG do paciente, ligado ou não a uma sessão (ADR 0007)."""

    id: int | None = Field(default=None, primary_key=True)
    paciente_id: int = Field(foreign_key="paciente.id", index=True)
    sessao_id: int | None = Field(default=None, foreign_key="sessao.id", index=True)  # vazio = do paciente
    nome: str  # nome original do arquivo, só para exibir
    tipo: str  # application/pdf, image/jpeg ou image/png (conferido pelo conteúdo)
    tamanho: int  # bytes
    criado_em: datetime = Field(default_factory=agora)


class AnexoConteudo(SQLModel, table=True):
    """O arquivo em si, dentro do banco criptografado. Tabela separada para listar sem carregar os bytes."""

    anexo_id: int = Field(foreign_key="anexo.id", primary_key=True)
    dados: bytes


class PreparoSessao(SQLModel, table=True):
    """Preparação de sessão gerada pela IA local (ADR 0011): resumo do acompanhamento e sugestões.

    Uma nova é gerada depois de cada sessão registrada. Quando a terapeuta salva a sessão seguinte,
    a preparação que estava na tela fica ligada a ela (usada_na_sessao_id). Nunca é editada.
    """

    id: int | None = Field(default=None, primary_key=True)
    paciente_id: int = Field(foreign_key="paciente.id", index=True)
    criado_em: datetime = Field(default_factory=agora)
    modelo: str  # qual modelo de IA gerou
    ultima_sessao_id: int | None = Field(default=None, foreign_key="sessao.id")  # até onde ela leu
    resumo: str
    retomar: str = ""  # um ponto por linha: coisas que o paciente trouxe e ficaram em aberto
    sugestoes: str = ""  # um ponto por linha: focos sugeridos para a próxima sessão
    usada_na_sessao_id: int | None = Field(default=None, foreign_key="sessao.id", index=True)


# ---------- finanças (ADR 0018) ----------
# Nada aqui é dado de paciente: são as contas de quem usa o sistema. Começa sem nenhuma conta.

class EntradaConta(str, Enum):
    """De onde vem o dinheiro que entra na conta, todo mês."""

    FATURAMENTO = "faturamento"  # os atendimentos pagos no mês (só uma conta pode ter)
    TRANSFERENCIA = "transferencia"  # um valor fixo que sai de outra conta (salário, pró-labore, reserva...)
    NENHUMA = "nenhuma"  # nada automático: só o que for lançado à mão


class ContaFinanceira(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nome: str  # ex.: "C6 Bank"
    entrada: EntradaConta = EntradaConta.NENHUMA
    # Só para TRANSFERENCIA: de qual conta sai, quanto (o padrão de cada mês) e com que nome aparece.
    origem_id: int | None = Field(default=None, foreign_key="contafinanceira.id")
    valor_fixo_centavos: int | None = None
    rotulo_fixo: str | None = None  # ex.: "Salário"
    # Conta removida que já tem histórico só sai dos meses seguintes; os meses passados continuam iguais.
    ativa: bool = True
    criado_em: datetime = Field(default_factory=agora)


class MesFinanceiro(SQLModel, table=True):
    """Marca que o mês já foi aberto: os lançamentos fixos do mês anterior já foram copiados para ele."""

    mes: date = Field(primary_key=True)  # sempre o dia 1
    criado_em: datetime = Field(default_factory=agora)


class Lancamento(SQLModel, table=True):
    """Despesa ou entrada lançada à mão numa conta, num mês."""

    id: int | None = Field(default=None, primary_key=True)
    conta_id: int = Field(foreign_key="contafinanceira.id", index=True)
    mes: date = Field(index=True)  # sempre o dia 1
    nome: str
    valor_centavos: int
    receita: bool = False  # False: despesa (sai); True: entrada (ex.: aluguel recebido, venda, rendimento)
    fixa: bool = False  # fixa: volta no mês seguinte; variável: só neste mês
    descricao: str | None = None
    criado_em: datetime = Field(default_factory=agora)


class Transferencia(SQLModel, table=True):
    """O valor fixo do mês que sai de uma conta e entra em outra (ex.: salário do C6 para o Inter)."""

    id: int | None = Field(default=None, primary_key=True)
    mes: date = Field(index=True)  # sempre o dia 1
    origem_id: int = Field(foreign_key="contafinanceira.id")
    destino_id: int = Field(foreign_key="contafinanceira.id")
    rotulo: str
    valor_centavos: int
