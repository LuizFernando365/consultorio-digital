"""CPF e endereço do paciente: conferência, formatação e as opções dos campos de seleção.

Tudo opcional: pacientes cadastrados antes desses campos continuam válidos. O CPF e o CEP são guardados
só com os números; a tela mostra com pontos e traço.
"""

import json
import re
from pathlib import Path

from sqlmodel import Session, col, select

from app.models import Paciente

UFS = [
    ("AC", "Acre"), ("AL", "Alagoas"), ("AP", "Amapá"), ("AM", "Amazonas"), ("BA", "Bahia"), ("CE", "Ceará"),
    ("DF", "Distrito Federal"), ("ES", "Espírito Santo"), ("GO", "Goiás"), ("MA", "Maranhão"), ("MT", "Mato Grosso"),
    ("MS", "Mato Grosso do Sul"), ("MG", "Minas Gerais"), ("PA", "Pará"), ("PB", "Paraíba"), ("PR", "Paraná"),
    ("PE", "Pernambuco"), ("PI", "Piauí"), ("RJ", "Rio de Janeiro"), ("RN", "Rio Grande do Norte"),
    ("RS", "Rio Grande do Sul"), ("RO", "Rondônia"), ("RR", "Roraima"), ("SC", "Santa Catarina"),
    ("SP", "São Paulo"), ("SE", "Sergipe"), ("TO", "Tocantins"),
]
SIGLAS = {sigla for sigla, _ in UFS}
CAMPOS_ENDERECO = ("cep", "logradouro", "numero", "complemento", "bairro", "cidade", "uf")
LIMITES = {"logradouro": 120, "numero": 10, "complemento": 60, "bairro": 80}
MUNICIPIOS: dict[str, list[str]] = json.loads((Path(__file__).parent / "dados" / "municipios.json").read_text(encoding="utf-8"))


def so_digitos(texto: str | None) -> str:
    return re.sub(r"\D", "", texto or "")


def cpf_valido(digitos: str) -> bool:
    """Confere os dois dígitos verificadores. 111.111.111-11 e parecidos passam na conta, mas não existem."""
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(d) * peso for d, peso in zip(digitos[:tamanho], range(tamanho + 1, 1, -1)))
        if (soma * 10 % 11) % 10 != int(digitos[tamanho]):
            return False
    return True


def formatar_cpf(digitos: str | None) -> str:
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}" if digitos else ""


def formatar_cep(digitos: str | None) -> str:
    return f"{digitos[:5]}-{digitos[5:]}" if digitos else ""


def _texto(valor: str) -> str | None:
    return " ".join(valor.split()) or None


def validar(s: Session, campos: dict[str, str], paciente_id: int | None = None) -> tuple[dict[str, str], dict]:
    """Confere CPF e endereço. Devolve os erros e os valores prontos para o Paciente."""
    erros: dict[str, str] = {}
    valores: dict = {}

    cpf = so_digitos(campos.get("cpf"))
    if cpf:
        if not cpf_valido(cpf):
            erros["cpf"] = "CPF inválido. Confira os números."
        else:
            outro = s.exec(select(Paciente).where(Paciente.cpf == cpf, col(Paciente.id) != paciente_id)).first()
            if outro:
                erros["cpf"] = f"Este CPF já está no cadastro de {outro.nome}."
    valores["cpf"] = cpf or None

    cep = so_digitos(campos.get("cep"))
    if cep and len(cep) != 8:
        erros["cep"] = "O CEP tem 8 números."
    valores["cep"] = cep or None

    uf = (campos.get("uf") or "").strip().upper()
    if uf and uf not in SIGLAS:
        erros["uf"] = "Escolha o estado na lista."
    valores["uf"] = uf or None

    cidade = _texto(campos.get("cidade", ""))
    if cidade and not uf:
        erros["cidade"] = "Escolha o estado primeiro."
    elif cidade and cidade not in cidades_da_uf(uf):
        erros["cidade"] = "Escolha a cidade na lista."
    valores["cidade"] = cidade

    for campo, limite in LIMITES.items():
        valor = _texto(campos.get(campo, ""))
        if valor and len(valor) > limite:
            erros[campo] = f"Use até {limite} caracteres."
        valores[campo] = valor
    return erros, valores


def campos_do_paciente(p: Paciente) -> dict[str, str]:
    """Para preencher o formulário de edição, no formato que a pessoa digita."""
    return {"cpf": formatar_cpf(p.cpf), "cep": formatar_cep(p.cep)} | {
        campo: getattr(p, campo) or "" for campo in ("logradouro", "numero", "complemento", "bairro", "cidade", "uf")}


def linhas_endereco(p: Paciente) -> list[str]:
    """O endereço como aparece na ficha, em até 3 linhas. Sem nada preenchido, lista vazia."""
    rua = ", ".join(x for x in (p.logradouro, p.numero, p.complemento) if x)
    local = " — ".join(x for x in (p.bairro, "/".join(x for x in (p.cidade, p.uf) if x)) if x)
    cep = f"CEP {formatar_cep(p.cep)}" if p.cep else ""
    return [linha for linha in (rua, local, cep) if linha]


def cidades_da_uf(uf: str | None) -> list[str]:
    return MUNICIPIOS.get((uf or "").upper(), [])


def bairros_usados(s: Session) -> list[str]:
    """Bairros já usados em algum cadastro: aparecem como sugestões ao clicar no campo."""
    usados = s.exec(select(Paciente.bairro).where(col(Paciente.bairro).is_not(None))).all()
    return sorted(set(usados), key=str.casefold)
