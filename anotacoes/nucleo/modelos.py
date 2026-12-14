"""
modelos.py
----------
Modelos de descrição: frases prontas para pedidos frequentes ("Solicita água."), inseridas
com um clique no formulário. Sem interface. Ficam em preferencias.json (`modelos_descricao`).
"""

import re
from datetime import datetime
from typing import Any, List, Optional

MAX_MODELOS = 10
MAX_TITULO = 24
MAX_TEXTO = 2000   # igual ao limite das Anotações Copiáveis (MAX_DESCRICAO)

MODELOS_PADRAO = (
    {"titulo": "Água", "texto": "Solicita água."},
    {"titulo": "Travesseiro", "texto": "Solicita travesseiro."},
    {"titulo": "Cobertor", "texto": "Solicita cobertor."},
    {"titulo": "Acompanhante", "texto": "Solicita acompanhante."},
    {"titulo": "Retornar ligação", "texto": "Solicita retorno de ligação."},
)


_DOIS_PONTOS_COLADOS = re.compile(r":(?=[^\s\d/])")


def quebrar_campos(texto: str) -> str:
    """Modelo de formulário gravado numa linha só ("Dados:Nome:Data:") volta a ter um campo por
    linha. Só mexe em textos sem nenhuma quebra de linha e só em ":" colado na palavra seguinte
    (horas como 14:30 e endereços http:// ficam como estão)."""
    texto = texto or ""
    return texto if "\n" in texto else _DOIS_PONTOS_COLADOS.sub(":\n", texto)


_CAMPO = re.compile(r"\{([^{}\n]{1,30})\}")


def campos_do_modelo(texto: str) -> List[str]:
    """Nomes dos {campos} do modelo, sem repetir e na ordem em que aparecem."""
    vistos: List[str] = []
    for achado in _CAMPO.findall(texto or ""):
        nome = achado.strip()
        if nome and nome not in vistos:
            vistos.append(nome)
    return vistos


def valor_inicial(campo: str, agora: Optional[datetime] = None) -> str:
    """Sugestão para campos conhecidos: {data} e {hora} já vêm preenchidos (pode editar)."""
    agora = agora or datetime.now()
    chave = campo.strip().lower()
    if chave == "data":
        return agora.strftime("%d/%m/%Y")
    if chave == "hora":
        return agora.strftime("%H:%M")
    return ""


def preencher_modelo(texto: str, valores: dict) -> str:
    """Troca cada {campo} pelo valor informado (vazio se não houver)."""
    return _CAMPO.sub(lambda m: (valores.get(m.group(1).strip()) or "").strip(), texto or "")


def padrao() -> List[dict]:
    return [dict(m) for m in MODELOS_PADRAO]


def validar_modelos(dados: Any) -> List[dict]:
    """Lista de {"titulo", "texto"} aceitável. Ausente/inválido (não é lista) -> padrão;
    lista vazia é respeitada (o usuário apagou todos). Itens ruins são descartados."""
    if not isinstance(dados, list):
        return padrao()
    saida, vistos = [], set()
    for item in dados:
        if not isinstance(item, dict):
            continue
        titulo, texto = item.get("titulo"), item.get("texto")
        if not isinstance(titulo, str) or not isinstance(texto, str):
            continue
        titulo = " ".join(titulo.split())[:MAX_TITULO]
        texto = quebrar_campos(texto.replace("\r\n", "\n").strip())[:MAX_TEXTO].strip()
        if not titulo or not texto or titulo.lower() in vistos:
            continue
        vistos.add(titulo.lower())
        saida.append({"titulo": titulo, "texto": texto})
        if len(saida) >= MAX_MODELOS:
            break
    return saida


def texto_com_modelo(atual: str, modelo: str, limite: int) -> Optional[str]:
    """Descrição resultante ao inserir `modelo` (em nova linha, se já há texto).
    None se passar de `limite` caracteres."""
    atual = (atual or "").strip()
    novo = modelo if not atual else f"{atual}\n{modelo}"
    return novo if len(novo) <= limite else None
