"""
agenda.py
---------
Regras puras da "Agenda do dia" (retornos de solicitações e de contatos ativos reunidos por
horário) e da checagem de DUPLICIDADE (mesmo CPF ou telefone já cadastrado).

Nada aqui depende da interface. O banco só entrega linhas; a ordenação e os rótulos ficam aqui.
LGPD: registros anonimizados (atendidos) já não têm CPF nem contato, então nunca aparecem como
duplicados.
"""

import re
from collections import namedtuple

ORIGEM_SOLICITACAO = "solicitacao"
ORIGEM_CONTATO = "contato"

# origem, id, hora ('HH:MM' ou ''), nome, detalhe, data (ISO), atrasado (bool)
ItemAgenda = namedtuple("ItemAgenda", "origem id hora nome detalhe data atrasado")
# origem, id, nome, motivo ('CPF' ou 'telefone'), detalhe
Duplicado = namedtuple("Duplicado", "origem id nome motivo detalhe")

MIN_DIGITOS_TELEFONE = 8        # abaixo disso (ramais, "123") não vale como identificador


def so_digitos(texto) -> str:
    return re.sub(r"\D", "", texto or "")


def telefone_comparavel(texto) -> str:
    """Dígitos do telefone, ou '' se não parecer um telefone (texto, e-mail, ramal curto)."""
    texto = (texto or "").strip()
    if not texto or re.search(r"[^\d\s().+\-]", texto):
        return ""
    d = so_digitos(texto)
    if d.startswith("55") and len(d) in (12, 13):      # DDI do Brasil
        d = d[2:]
    return d if len(d) >= MIN_DIGITOS_TELEFONE else ""


def mesmo_telefone(a: str, b: str) -> bool:
    """Compara telefones ignorando máscara e DDI; sem DDD, vale o final do número."""
    a, b = telefone_comparavel(a), telefone_comparavel(b)
    if not a or not b:
        return False
    if a == b:
        return True
    curto, longo = sorted((a, b), key=len)
    return len(curto) <= 9 and longo.endswith(curto)


def ordenar_agenda(itens: list) -> list:
    """Atrasados primeiro (mais antigos antes), depois por horário; sem horário ao fim do dia."""
    return sorted(itens, key=lambda i: (not i.atrasado, i.data if i.atrasado else "",
                                        i.hora or "99:99", i.origem, i.id))


def montar_agenda(db, dia: str, hoje: str) -> list:
    """Itens da agenda para `dia` (ISO). Quando `dia` é hoje, inclui também os atrasados."""
    itens = []
    atrasados = dia == hoje
    for rid, data, hora, nome, contato, descricao in db.retornos_da_agenda(dia, atrasados):
        itens.append(ItemAgenda(
            ORIGEM_SOLICITACAO, rid, hora or "", nome or "",
            " • ".join(p for p in (contato, descricao) if p), data, data < dia))
    for cid, data, hora, nome, telefone, observacao in db.retornos_contatos_da_agenda(dia, atrasados):
        itens.append(ItemAgenda(
            ORIGEM_CONTATO, cid, hora or "", nome or "",
            " • ".join(p for p in (telefone, observacao) if p), data, data < dia))
    return ordenar_agenda(itens)


def procurar_duplicados(db, cpf: str = "", telefone: str = "",
                        ignorar_solicitacao=None, ignorar_contato=None) -> list:
    """Registros já existentes com o mesmo CPF ou telefone. Lista de `Duplicado`
    (no máximo um motivo por registro: CPF vence telefone)."""
    cpf = so_digitos(cpf)
    cpf = cpf if len(cpf) == 11 else ""
    tel = telefone_comparavel(telefone)
    if not cpf and not tel:
        return []
    achados = []
    for rid, nome, contato, cpf_reg, status in db.candidatos_duplicidade_solicitacoes():
        if rid == ignorar_solicitacao:
            continue
        motivo = ("CPF" if cpf and so_digitos(cpf_reg) == cpf
                  else "telefone" if tel and mesmo_telefone(contato, tel) else "")
        if motivo:
            achados.append(Duplicado(ORIGEM_SOLICITACAO, rid, nome or "", motivo,
                                     f"solicitação {status.lower()}"))
    for cid, nome, cpf_reg, telefone_reg in db.candidatos_duplicidade_contatos():
        if cid == ignorar_contato:
            continue
        motivo = ("CPF" if cpf and so_digitos(cpf_reg) == cpf
                  else "telefone" if tel and mesmo_telefone(telefone_reg, tel) else "")
        if motivo:
            achados.append(Duplicado(ORIGEM_CONTATO, cid, nome or "", motivo, "contato ativo"))
    return achados
