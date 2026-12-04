"""
configuracao.py
---------------
Configuração da instalação (para a TI), lida de um arquivo `configuracao.json`. Sem interface.

O arquivo é OPCIONAL: sem ele o programa funciona com os padrões. Procurado, nesta ordem, em
  1. a pasta do programa (ao lado do .exe);
  2. a pasta `dados`;
  3. %LOCALAPPDATA%\\AnotacoesHospitalares.

Chaves (todas opcionais):
  pasta_atualizacao      pasta de rede com a versão nova (ex.: "\\\\servidor\\solicitacoes\\atualizacao").
                         Atualiza SEM internet e SEM certificado.
  pasta_certificados     pasta (local ou de rede) onde a TI guarda os certificados da rede
                         (.pem/.crt/.cer). Lida a cada conexão: trocar o arquivo ali basta.
  repositorio_github     "usuario/repositorio" (troca o repositório padrão de atualização).
  atualizacao_automatica false desliga a consulta automática ao abrir (padrão: true).
  anonimizacao           true/false: TRAVA a anonimização (LGPD) ligada ou desligada para todos os
                         usuários deste computador; a tela de Configurações não consegue mudar.
                         Ausente = cada usuário decide (padrão: ligada).
  atualizacao_github     false desliga o uso do GitHub (usa só a pasta de rede).
"""

import json
import logging
import os
from typing import Any, List

from anotacoes.caminhos import pasta_programa

log = logging.getLogger(__name__)

NOME_ARQUIVO = "configuracao.json"


def pastas_configuracao() -> List[str]:
    pastas = [pasta_programa(), os.path.join(pasta_programa(), "dados")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        pastas.append(os.path.join(local, "AnotacoesHospitalares"))
    return pastas


def carregar() -> dict:
    """Dicionário com a configuração (vazio se não existir ou estiver inválida)."""
    for pasta in pastas_configuracao():
        caminho = os.path.join(pasta, NOME_ARQUIVO)
        if not os.path.isfile(caminho):
            continue
        try:
            with open(caminho, "r", encoding="utf-8-sig") as arq:
                dados = json.load(arq)
        except (OSError, ValueError):
            log.warning("configuracao.json inválido em %s: ignorado.", caminho)
            continue
        if isinstance(dados, dict):
            return {k: v for k, v in dados.items() if not str(k).startswith("_")}
    return {}


def texto(chave: str, padrao: str = "") -> str:
    valor: Any = carregar().get(chave)
    return valor.strip() if isinstance(valor, str) and valor.strip() else padrao


def booleano(chave: str, padrao: bool = True) -> bool:
    valor = carregar().get(chave)
    return valor if isinstance(valor, bool) else padrao


def anonimizacao_travada():
    """True/False se a TI fixou a anonimização no configuracao.json; None se não fixou."""
    valor = carregar().get("anonimizacao")
    return valor if isinstance(valor, bool) else None


def origens_de_atualizacao() -> dict:
    """Origens de atualização: pasta de rede, repositório do GitHub e se o GitHub vale."""
    from anotacoes import theme
    return {"pasta": texto("pasta_atualizacao"),
            "repositorio": texto("repositorio_github", theme.REPOSITORIO_GITHUB),
            "github": booleano("atualizacao_github", True)}
