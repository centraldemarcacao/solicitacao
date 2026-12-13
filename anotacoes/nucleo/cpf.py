"""
cpf.py
------
CPF opcional da solicitação: só dígitos no banco (11), máscara 000.000.000-00 na tela, validação
dos dígitos verificadores. Sem dependências. O CPF é dado pessoal: é apagado na anonimização
(solicitação atendida), junto com nome e contato.
"""

import re
from typing import Optional


def somente_digitos(texto) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def cpf_valido(digitos: str) -> bool:
    """11 dígitos, não todos iguais, e os dois dígitos verificadores corretos."""
    if len(digitos) != 11 or not digitos.isdigit() or digitos == digitos[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(digitos[i]) * (tamanho + 1 - i) for i in range(tamanho))
        resto = (soma * 10) % 11 % 10
        if resto != int(digitos[tamanho]):
            return False
    return True


def validar_cpf(valor) -> Optional[str]:
    """None/vazio -> None (campo opcional). Válido -> os 11 dígitos. Senão ValueError."""
    digitos = somente_digitos(valor)
    if not digitos:
        return None
    if len(digitos) != 11:
        raise ValueError("CPF deve ter 11 números (ex.: 123.456.789-09).")
    if not cpf_valido(digitos):
        raise ValueError("CPF inválido: confira os números digitados.")
    return digitos


def formatar_cpf(valor) -> str:
    """Máscara progressiva: '12345' -> '123.45'; 11 dígitos -> '123.456.789-09'."""
    d = somente_digitos(valor)[:11]
    if len(d) <= 3:
        return d
    if len(d) <= 6:
        return f"{d[:3]}.{d[3:]}"
    if len(d) <= 9:
        return f"{d[:3]}.{d[3:6]}.{d[6:]}"
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
