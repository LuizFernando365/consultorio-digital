"""Anexos (requisito 5, ADR 0007): PDF, JPG e PNG guardados dentro do banco criptografado."""

import unicodedata
from pathlib import PureWindowsPath

from sqlmodel import Session, col, select

from app.models import Anexo, AnexoConteudo, Paciente, Sessao

LIMITE_BYTES = 15 * 1024 * 1024  # 15 MB por arquivo

# O tipo é conferido pelos primeiros bytes do arquivo, não pela extensão:
# um .exe renomeado para .pdf é recusado.
ASSINATURAS = {
    b"%PDF-": "application/pdf",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}
ROTULO_TIPO = {"application/pdf": "PDF", "image/png": "PNG", "image/jpeg": "JPG"}

ERROS = {
    "vazio": "Escolha um arquivo para anexar.",
    "grande": f"Arquivo grande demais (máximo {LIMITE_BYTES // (1024 * 1024)} MB).",
    "tipo": "Só é possível anexar PDF, JPG ou PNG.",
    "sessao": "A sessão escolhida não é deste paciente.",
}


def detectar_tipo(dados: bytes) -> str | None:
    for assinatura, tipo in ASSINATURAS.items():
        if dados.startswith(assinatura):
            return tipo
    return None


def nome_seguro(nome: str | None) -> str:
    """Só o nome do arquivo (sem pasta), sem caracteres de controle, até 120 caracteres."""
    nome = PureWindowsPath(nome or "").name  # entende "C:\\pasta\\x.pdf" e "pasta/x.pdf"
    nome = "".join(c for c in nome if unicodedata.category(c)[0] != "C").strip()
    return nome[:120] or "anexo"


def problema(dados: bytes) -> str | None:
    """Código do erro (chave de ERROS) se o arquivo não pode ser anexado; None se está tudo certo."""
    if not dados:
        return "vazio"
    if len(dados) > LIMITE_BYTES:
        return "grande"
    if detectar_tipo(dados) is None:
        return "tipo"
    return None


def anexar(s: Session, paciente: Paciente, dados: bytes, nome: str | None,
           sessao_id: int | None = None) -> Anexo | str:
    """Valida e guarda. Devolve o Anexo criado ou o código do erro (chave de ERROS)."""
    erro = problema(dados)
    if erro:
        return erro
    tipo = detectar_tipo(dados)
    if sessao_id is not None:
        sessao = s.get(Sessao, sessao_id)
        if sessao is None or sessao.paciente_id != paciente.id:
            return "sessao"
    anexo = Anexo(paciente_id=paciente.id, sessao_id=sessao_id, nome=nome_seguro(nome), tipo=tipo, tamanho=len(dados))
    s.add(anexo)
    s.flush()  # gera o id
    s.add(AnexoConteudo(anexo_id=anexo.id, dados=dados))
    s.commit()
    s.refresh(anexo)
    return anexo


def remover(s: Session, anexo_id: int) -> int | None:
    """Apaga o anexo de vez (conteúdo e registro). Devolve o id do paciente, ou None se não existia."""
    anexo = s.get(Anexo, anexo_id)
    if anexo is None:
        return None
    paciente_id = anexo.paciente_id
    guardado = s.get(AnexoConteudo, anexo_id)
    if guardado is not None:
        s.delete(guardado)
        s.flush()  # o conteúdo sai antes do registro (chave estrangeira)
    s.delete(anexo)
    s.commit()
    return paciente_id


def anexos_do_paciente(s: Session, paciente_id: int) -> list[Anexo]:
    consulta = select(Anexo).where(Anexo.paciente_id == paciente_id)
    return list(s.exec(consulta.order_by(col(Anexo.criado_em).desc(), col(Anexo.id).desc())))


def conteudo(s: Session, anexo_id: int) -> tuple[Anexo, bytes] | None:
    anexo = s.get(Anexo, anexo_id)
    guardado = s.get(AnexoConteudo, anexo_id)
    if anexo is None or guardado is None:
        return None
    return anexo, guardado.dados


def tamanho_legivel(n: int) -> str:
    if n < 1024 * 1024:
        return f"{max(1, round(n / 1024))} KB"
    return f"{n / (1024 * 1024):.1f} MB".replace(".", ",")
