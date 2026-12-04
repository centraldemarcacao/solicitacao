"""
lgpd.py
-------
Regras de anonimização (LGPD, Lei 13.709/2018) das solicitações atendidas.

Quando uma solicitação é marcada como "Atendida", o banco chama estas funções para remover
tudo o que identifica o paciente:

  * nome        -> "Paciente anonimizado";
  * contato     -> apagado (telefone, e-mail, CPF digitado no campo...);
  * descrição   -> modo "limpar" (padrão): apaga CPF, CNPJ, telefones, e-mails, números de
                   documento/prontuário/cartão SUS, datas de nascimento e nomes de pessoas;
                   modo "apagar": troca o texto inteiro por um aviso.

A limpeza do texto livre é AUTOMÁTICA e feita por padrões: ela pega o que tem forma reconhecível
(CPF, telefone, e-mail, números longos, as palavras do nome informado, sequências de nomes
próprios), mas não há como garantir que um texto escrito à mão esteja livre de qualquer
identificação. Para a garantia total, use o modo "apagar".

Sem interface e sem dependências além da biblioteca padrão.
"""

import re
import unicodedata
from datetime import date
from typing import Iterable, Optional

TEXTO_NOME = "Paciente anonimizado"
TEXTO_DESCRICAO_APAGADA = "[Descrição removida na anonimização]"
MODO_LIMPAR = "limpar"
MODO_APAGAR = "apagar"
MODOS = (MODO_LIMPAR, MODO_APAGAR)

# palavras de ligação que não identificam ninguém sozinhas
_LIGACAO = {"de", "da", "do", "das", "dos", "e", "di", "du"}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
_CPF = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}(?!\d)")
_TELEFONE = re.compile(
    r"(?<![\d/])(?:\+?55[\s.-]?)?(?:\(?\d{2}\)?[\s.-]?)?9?\d{4}[\s.-]?\d{4}(?![\d/])")
# qualquer sequência de 7+ dígitos (RG, CNS, prontuário, matrícula, carteirinha...) com . ou -
_NUMERO_LONGO = re.compile(r"(?<!\d)\d(?:[.\-]?\d){6,}(?!\d)")
_DATA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_NASCIMENTO = re.compile(
    r"(?i)\b(nasc(?:imento|ida|ido)?\.?|d\.?n\.?|data\s+de\s+nasc(?:imento)?\.?)"
    r"[\s:.\-]*\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}")
_DATA = re.compile(r"(?<![\d/])(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?![\d/])")

_PALAVRA_NOME = r"[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][a-záàâãéêíóôõúç]{2,}"
_PARTICULA = r"(?:\s+(?:de|da|do|das|dos|e|di|du))?"
# duas ou mais palavras com inicial maiúscula em sequência: "Maria Souza", "João da Silva"
_NOME_COMPOSTO = re.compile(rf"\b{_PALAVRA_NOME}(?:{_PARTICULA}\s+{_PALAVRA_NOME})+\b")
# palavras comuns de pedidos que, mesmo com inicial maiúscula, não são nomes de pessoas
_COMUNS = set("""
segunda terca quarta quinta sexta sabado domingo janeiro fevereiro marco abril maio junho julho
agosto setembro outubro novembro dezembro solicita solicitou pede pediu urgente retorno retornar
retorna ligar ligou liga telefone contato agua banho cafe lanche almoco jantar remedio remedios
medicacao medicamento travesseiro cobertor lencol toalha fralda cama leito quarto enfermeira
enfermeiro medico medica doutor doutora hospital consulta exame exames atendimento atendida
atendido pendente paciente acompanhante familiar familia visita alta internacao cirurgia
reclamacao duvida informacao pedido solicitacao
""".split())
# 9 ou mais dígitos em grupos separados por espaço: cartão SUS, telefone com espaços...
_GRUPOS_NUMERICOS = re.compile(r"(?<![\d/])\+?\d{2,}(?:[ ]\d{2,}){2,}(?![\d/])")
# nome depois de um tratamento ou parentesco: "paciente Maria", "mãe Joana", "Sr. Pedro"
_NOME_APOS_TRATAMENTO = re.compile(
    r"(?i:\b(?:sr|sra|srta|dr|dra|dona|seu|paciente|sobrinh[oa]|filh[oa]|m[ãa]e|pai|"
    r"espos[oa]|marido|mulher|irm[ãa]o?|av[óô]|tia|tio|neto|neta|cunhad[oa]|"
    r"acompanhante|respons[áa]vel)\b\.?)"
    rf"\s+(?:(?:de|da|do)\s+)?{_PALAVRA_NOME}")


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _normalizar_mesmo_tamanho(texto: str) -> str:
    """Minúsculas e sem acentos, mantendo UM caractere para cada caractere do original
    (as posições encontradas valem para o texto original)."""
    saida = []
    for c in texto:
        n = _sem_acento(c).lower()
        saida.append(n if len(n) == 1 else c.lower() if len(c.lower()) == 1 else c)
    return "".join(saida)


def palavras_de_nome(*textos: str) -> list:
    """Palavras com 3+ letras de nomes (sem 'de', 'da'...), em minúsculas e sem acentos."""
    palavras = []
    for texto in textos:
        for p in re.findall(r"[^\W\d_]+", _normalizar_mesmo_tamanho(texto or "")):
            if len(p) >= 3 and p not in _LIGACAO and p not in palavras:
                palavras.append(p)
    return palavras


def _remover_palavras(texto: str, palavras: Iterable[str], marca: str) -> str:
    palavras = [re.escape(p) for p in palavras]
    if not palavras:
        return texto
    normal = _normalizar_mesmo_tamanho(texto)
    padrao = re.compile(r"(?<![^\W\d_])(?:" + "|".join(palavras) + r")(?![^\W\d_])")
    pedacos, fim = [], 0
    for m in padrao.finditer(normal):
        pedacos.append(texto[fim:m.start()])
        pedacos.append(marca)
        fim = m.end()
    pedacos.append(texto[fim:])
    return "".join(pedacos)


def _ano_provavel_de_nascimento(ano: int, hoje: date) -> bool:
    """Datas de anos bem anteriores ao atual (2+ anos) só podem ser nascimento ou histórico
    pessoal: são removidas."""
    return ano <= hoje.year - 2


def _trocar_nome_composto(m) -> str:
    """Troca por '[nome removido]' o miolo de uma sequência de palavras com inicial maiúscula,
    deixando de fora as pontas que são palavras comuns ('Solicita Maria Souza' -> 'Solicita
    [nome removido]'). Só vale com 2+ palavras que não sejam comuns."""
    texto = m.group(0)
    palavras = list(re.finditer(r"[^\W\d_]+", texto))
    reais = [(i, w) for i, w in enumerate(palavras)
             if _sem_acento(w.group(0)).lower() not in _LIGACAO]
    while reais and _sem_acento(reais[0][1].group(0)).lower() in _COMUNS:
        reais.pop(0)
    while reais and _sem_acento(reais[-1][1].group(0)).lower() in _COMUNS:
        reais.pop()
    if len(reais) < 2:
        return texto
    inicio, fim = reais[0][1].start(), reais[-1][1].end()
    return texto[:inicio] + "[nome removido]" + texto[fim:]


def anonimizar_texto(texto: Optional[str], nomes: Iterable[str] = (),
                     hoje: Optional[date] = None) -> str:
    """Remove de `texto` os dados que identificam uma pessoa (veja o topo do módulo).

    `nomes`: textos com nomes conhecidos (nome do paciente, contato) cujas palavras são
    removidas onde aparecerem. Devolve o texto limpo (pode ficar vazio)."""
    hoje = hoje or date.today()
    saida = texto or ""
    saida = _EMAIL.sub("[e-mail removido]", saida)
    saida = _NASCIMENTO.sub("[data de nascimento removida]", saida)
    saida = _CNPJ.sub("[CNPJ removido]", saida)
    saida = _CPF.sub("[CPF removido]", saida)

    def grupos(m):
        return ("[número removido]" if sum(c.isdigit() for c in m.group(0)) >= 9
                else m.group(0))
    saida = _GRUPOS_NUMERICOS.sub(grupos, saida)
    saida = _TELEFONE.sub("[telefone removido]", saida)

    def numero(m):
        return m.group(0) if _DATA_ISO.fullmatch(m.group(0)) else "[número removido]"
    saida = _NUMERO_LONGO.sub(numero, saida)

    def data(m):
        return ("[data removida]" if _ano_provavel_de_nascimento(int(m.group(3)), hoje)
                else m.group(0))
    saida = _DATA.sub(data, saida)

    saida = _remover_palavras(saida, palavras_de_nome(*nomes), "[nome removido]")
    saida = _NOME_APOS_TRATAMENTO.sub(
        lambda m: re.sub(rf"{_PALAVRA_NOME}$", "[nome removido]", m.group(0)), saida)
    saida = _NOME_COMPOSTO.sub(_trocar_nome_composto, saida)
    saida = re.sub(r"\[nome removido\](?:\s+(?:de|da|do|das|dos|e|di|du))?\s*(?=\[nome removido\])",
                   "", saida)
    return saida.strip()


def cpf_valido(texto: str) -> bool:
    """True se `texto` tem 11 dígitos com os dois dígitos verificadores de um CPF."""
    d = [int(c) for c in texto if c.isdigit()]
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for i in (9, 10):
        soma = sum(d[j] * (i + 1 - j) for j in range(i))
        if d[i] != (soma * 10 % 11) % 10:
            return False
    return True


def tem_cpf(texto: Optional[str]) -> bool:
    """CPF no texto: com pontuação (123.456.789-09) ou 11 dígitos que formam um CPF válido."""
    for m in _CPF.finditer(texto or ""):
        achado = m.group(0)
        if re.search(r"[.\-]", achado) or cpf_valido(achado):
            return True
    return False


def detectar_dados_pessoais(texto: Optional[str], nomes: Iterable[str] = ()) -> list:
    """Avisos para quem está digitando: o que no `texto` parece dado pessoal ("CPF", "e-mail",
    "telefone", "número de documento", "data de nascimento", "nome de pessoa"). Só detecta;
    não altera nada. Lista vazia = nada suspeito."""
    resto = texto or ""
    achados = []
    if tem_cpf(resto):
        achados.append("CPF")
    resto = _CPF.sub(lambda m: " " if (re.search(r"[.\-]", m.group(0)) or cpf_valido(m.group(0)))
                     else m.group(0), resto)
    if _EMAIL.search(resto):
        achados.append("e-mail")
        resto = _EMAIL.sub(" ", resto)
    if _NASCIMENTO.search(resto) or any(
            _ano_provavel_de_nascimento(int(m.group(3)), date.today()) for m in _DATA.finditer(resto)):
        achados.append("data de nascimento")
    resto = _NASCIMENTO.sub(" ", resto)
    if _TELEFONE.search(resto):
        achados.append("telefone")
        resto = _TELEFONE.sub(" ", resto)
    if _NUMERO_LONGO.search(resto) or any(
            sum(c.isdigit() for c in m.group(0)) >= 9 for m in _GRUPOS_NUMERICOS.finditer(resto)):
        achados.append("número de documento")
    palavras = palavras_de_nome(*nomes)
    if (_NOME_APOS_TRATAMENTO.search(texto or "")
            or _NOME_COMPOSTO.sub(_trocar_nome_composto, texto or "") != (texto or "")
            or (palavras and _remover_palavras(texto or "", palavras, "#") != (texto or ""))):
        achados.append("nome de pessoa")
    return achados


def descricao_anonimizada(descricao: Optional[str], nome: str = "", contato: str = "",
                          modo: str = MODO_LIMPAR) -> str:
    """Descrição que fica gravada no registro atendido (nunca vazia: o banco exige texto)."""
    if not (descricao or "").strip():
        return ""                      # nada foi escrito: nada a esconder
    if modo == MODO_APAGAR:
        return TEXTO_DESCRICAO_APAGADA
    limpa = anonimizar_texto(descricao, (nome, contato))
    return limpa or TEXTO_DESCRICAO_APAGADA


def modo_valido(valor) -> str:
    return valor if valor in MODOS else MODO_LIMPAR
