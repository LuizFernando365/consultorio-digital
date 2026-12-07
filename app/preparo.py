"""Preparação da sessão com IA local (ADR 0011).

Depois de cada sessão registrada, o sistema pede ao Ollama (que roda neste computador) um texto para
a terapeuta se preparar para a próxima:
- resumo do acompanhamento até agora, atualizado a partir do resumo anterior;
- pontos que o paciente trouxe e vale retomar;
- sugestões de foco para a próxima sessão.

Nada vai para a internet: o cliente recusa qualquer endereço que não seja deste computador.
A geração roda em segundo plano (pode levar um ou dois minutos no notebook); a tela não trava.
"""

import json
import re
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from time import monotonic
from urllib.parse import urlsplit

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models import Paciente, PreparoSessao, Sessao
from app.servicos import idade

SESSOES_LIDAS = 5  # quantas sessões mais recentes entram no pedido, além do resumo anterior
LIMITE_TEXTO_SESSAO = 2500  # caracteres por observação, para caber na memória do modelo
ENDERECOS_LOCAIS = {"127.0.0.1", "localhost", "::1"}


class IAIndisponivel(Exception):
    """O Ollama não está instalado, não está aberto ou não tem o modelo."""


# ---------- cliente do Ollama ----------

class OllamaCliente:
    def __init__(self, endereco: str, modelo: str, tempo_limite: float = 600):
        if urlsplit(endereco).hostname not in ENDERECOS_LOCAIS:
            # Regra do projeto: nenhum dado de paciente vai para IA fora deste computador.
            raise ValueError(f"O Ollama precisa estar neste computador, não em {endereco!r}.")
        self.endereco = endereco
        self.modelo = modelo
        self.tempo_limite = tempo_limite
        self._conferido_em: float | None = None
        self._disponivel = False

    def _pedir(self, caminho: str, corpo: dict | None = None, tempo_limite: float = 5) -> dict:
        dados = json.dumps(corpo).encode() if corpo is not None else None
        pedido = urllib.request.Request(self.endereco + caminho, data=dados,
                                        headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(pedido, timeout=tempo_limite) as resposta:
                return json.loads(resposta.read())
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as erro:
            raise IAIndisponivel(f"Ollama não respondeu: {erro}") from erro

    def disponivel(self) -> bool:
        """O Ollama está aberto e tem o modelo? Guarda a resposta por 30 s para não perguntar a toda tela."""
        if self._conferido_em is None or monotonic() - self._conferido_em > 30:
            try:
                nomes = {m.get("name") for m in self._pedir("/api/tags", tempo_limite=2).get("models", [])}
                self._disponivel = self.modelo in nomes or f"{self.modelo}:latest" in nomes
            except IAIndisponivel:
                self._disponivel = False
            self._conferido_em = monotonic()
        return self._disponivel

    def gerar(self, mensagens: list[dict], esquema: dict) -> dict:
        """Pede uma resposta no formato JSON do esquema e devolve o dicionário."""
        resposta = self._pedir("/api/chat", {
            "model": self.modelo,
            "messages": mensagens,
            "stream": False,
            "format": esquema,
            "options": {"temperature": 0.1, "num_ctx": 8192},
        }, tempo_limite=self.tempo_limite)
        try:
            return json.loads(resposta["message"]["content"])
        except (KeyError, TypeError, json.JSONDecodeError) as erro:
            raise IAIndisponivel("Resposta da IA veio num formato inesperado.") from erro


# ---------- o pedido ----------

INSTRUCOES = """Você ajuda uma terapeuta a se preparar para a próxima sessão de um paciente.
Regras:
- Use somente o que está nas anotações e no resumo anterior. Não invente fatos, falas ou datas.
- Não faça diagnósticos nem indique remédios. Você dá apoio à preparação; a decisão clínica é da terapeuta.
- Quando citar algo que o paciente disse, diga de qual sessão (data) veio. Use só as datas que aparecem em "[Sessão de ...]".
- Em "retomar", comece pelo que ficou combinado para a próxima sessão (algo que o paciente vai trazer ou fazer) e ponha a data entre parênteses no fim de cada item.
- Escreva em português do Brasil, de forma curta e objetiva.
- Se as anotações forem poucas, diga isso em vez de completar com suposições."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "resumo": {"type": "string", "description": "Resumo do acompanhamento até agora, em até 6 frases."},
        "retomar": {"type": "array", "items": {"type": "string"},
                    "description": "Até 5 coisas que o paciente trouxe e ficaram em aberto, com a data da sessão."},
        "sugestoes": {"type": "array", "items": {"type": "string"},
                      "description": "Até 5 sugestões de foco para a próxima sessão."},
    },
    "required": ["resumo", "retomar", "sugestoes"],
}


def _cortar(texto: str) -> str:
    texto = texto.strip()
    return texto if len(texto) <= LIMITE_TEXTO_SESSAO else texto[:LIMITE_TEXTO_SESSAO] + " […]"


def montar_mensagens(paciente: Paciente, sessoes: list[Sessao], resumo_anterior: str | None,
                     hoje: date) -> list[dict]:
    """sessoes: as mais recentes, em qualquer ordem. Vão para o pedido da mais antiga para a mais nova."""
    partes = [
        f"Paciente: {paciente.nome.split()[0]}, {idade(paciente.nascimento, hoje)} anos, "
        f"em acompanhamento desde {paciente.data_inicio:%d/%m/%Y}. Hoje é {hoje:%d/%m/%Y} (a próxima sessão ainda não aconteceu).",
    ]
    if resumo_anterior:
        partes.append(f"Resumo anterior do acompanhamento:\n{resumo_anterior.strip()}")
    partes.append("Anotações das sessões mais recentes:")
    for sessao in sorted(sessoes, key=lambda x: (x.data_sessao, x.id or 0)):
        if sessao.corrige_sessao_id:
            cabeca = f"[Correção feita em {sessao.data_registro:%d/%m/%Y} à sessão de {sessao.data_sessao:%d/%m/%Y}]"
        else:
            cabeca = f"[Sessão de {sessao.data_sessao:%d/%m/%Y}]"
        partes.append(f"{cabeca}\n{_cortar(sessao.observacao)}")
    partes.append("Escreva o resumo atualizado, os pontos para retomar e as sugestões para a próxima sessão.")
    return [{"role": "system", "content": INSTRUCOES}, {"role": "user", "content": "\n\n".join(partes)}]


# Modelos pequenos às vezes deixam um pedaço solto depois do último ponto, ex.: '... (30/11).”, 30/11.'
_SOBRA_NO_FIM = re.compile(r"([.!?])\s*[”\"']\s*[,;].*$", re.S)


def _limpar(texto: str) -> str:
    return _SOBRA_NO_FIM.sub(r"\1", texto.strip())


def _linhas(itens) -> str:
    if isinstance(itens, str):
        itens = [itens]
    return "\n".join(str(i).strip().lstrip("-•* ").strip() for i in (itens or []) if str(i).strip())


# ---------- consultas ----------

def preparo_atual(s: Session, paciente_id: int) -> PreparoSessao | None:
    """A preparação mais recente do paciente (a que aparece na tela de nova sessão)."""
    return s.exec(
        select(PreparoSessao).where(PreparoSessao.paciente_id == paciente_id)
        .order_by(PreparoSessao.id.desc())
    ).first()


def preparos_por_sessao(s: Session, paciente_id: int) -> dict[int, PreparoSessao]:
    """{id da sessão: preparação que estava na tela quando ela foi registrada}."""
    usados = s.exec(select(PreparoSessao).where(
        PreparoSessao.paciente_id == paciente_id, PreparoSessao.usada_na_sessao_id.is_not(None)))
    return {p.usada_na_sessao_id: p for p in usados}


def ligar_a_sessao(s: Session, preparo_id: int | None, sessao: Sessao) -> None:
    """Guarda junto com a sessão a preparação que estava na tela. Só uma vez e só do mesmo paciente."""
    if not preparo_id:
        return
    preparo = s.get(PreparoSessao, preparo_id)
    if preparo and preparo.paciente_id == sessao.paciente_id and preparo.usada_na_sessao_id is None:
        preparo.usada_na_sessao_id = sessao.id
        s.add(preparo)
        s.commit()


def gerar_preparo(s: Session, paciente_id: int, ia, hoje: date | None = None) -> PreparoSessao | None:
    """Gera e grava uma nova preparação. None se o paciente ainda não tem sessões."""
    paciente = s.get(Paciente, paciente_id)
    if paciente is None:
        return None
    sessoes = list(s.exec(
        select(Sessao).where(Sessao.paciente_id == paciente_id)
        .order_by(Sessao.data_sessao.desc(), Sessao.id.desc()).limit(SESSOES_LIDAS)
    ))
    if not sessoes:
        return None
    anterior = preparo_atual(s, paciente_id)
    resposta = ia.gerar(montar_mensagens(paciente, sessoes, anterior.resumo if anterior else None,
                                         hoje or date.today()), ESQUEMA)
    resumo = _limpar(str(resposta.get("resumo") or ""))
    if not resumo:
        raise IAIndisponivel("A IA não escreveu o resumo.")
    preparo = PreparoSessao(
        paciente_id=paciente_id, modelo=ia.modelo, ultima_sessao_id=sessoes[0].id, resumo=resumo,
        retomar=_linhas(resposta.get("retomar")), sugestoes=_linhas(resposta.get("sugestoes")),
    )
    s.add(preparo)
    s.commit()
    s.refresh(preparo)
    return preparo


# ---------- em segundo plano ----------

class Preparador:
    """Fila de uma tarefa por vez: a IA usa muita memória, então nunca gera duas ao mesmo tempo."""

    def __init__(self, ia, engine: Callable[[], Engine]):
        self.ia = ia
        self._engine = engine
        self._fila = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preparo")
        self._trava = threading.Lock()
        self._esperando: set[int] = set()  # pacientes na fila, ainda não começados
        self._gerando: set[int] = set()
        self.falhas: dict[int, str] = {}

    def disponivel(self) -> bool:
        return self.ia.disponivel()

    def preparando(self, paciente_id: int) -> bool:
        with self._trava:
            return paciente_id in self._esperando or paciente_id in self._gerando

    def agendar(self, paciente_id: int) -> bool:
        """Pede uma preparação nova. Se o paciente já está esperando na fila, não repete."""
        if not self.disponivel():
            return False
        with self._trava:
            if paciente_id in self._esperando:
                return True
            self._esperando.add(paciente_id)
            self.falhas.pop(paciente_id, None)
        self._fila.submit(self._gerar, paciente_id)
        return True

    def _gerar(self, paciente_id: int) -> None:
        with self._trava:
            self._esperando.discard(paciente_id)
            self._gerando.add(paciente_id)
        try:
            with Session(self._engine()) as s:
                gerar_preparo(s, paciente_id, self.ia)
        except Exception as erro:  # noqa: BLE001 — falha da IA não pode derrubar o sistema
            self.falhas[paciente_id] = str(erro) or erro.__class__.__name__
        finally:
            with self._trava:
                self._gerando.discard(paciente_id)

    def encerrar(self) -> None:
        """Ao fechar o sistema: cancela o que está na fila e espera a geração em andamento terminar,
        para nenhuma tarefa mexer no banco depois que ele é fechado. Depois, a fila volta a aceitar pedidos."""
        self._fila.shutdown(wait=True, cancel_futures=True)
        with self._trava:
            self._esperando.clear()
        self._fila = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preparo")

    def esperar(self) -> None:
        """Para testes e scripts: espera a fila esvaziar."""
        self._fila.submit(lambda: None).result()
