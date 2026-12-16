"""
recursos.py
-----------
Chaves liga/desliga ("flags") das funcionalidades opcionais do programa, mostradas na aba
Recursos de Configurações, e as regras puras do controle de URGENTES (tempo, alerta de parado).

Cada recurso tem um padrão. As escolhas ficam em preferencias.json (nunca impedem o programa de
abrir: valor ausente ou inválido volta ao padrão).
"""

from collections import namedtuple
from datetime import datetime, timedelta
from typing import Optional

Recurso = namedtuple("Recurso", "chave titulo descricao padrao")

ALERTA_URGENTE = "alerta_urgente"
URGENTES_NO_TOPO = "urgentes_no_topo"
TEMPO_URGENTE = "tempo_urgente"
ALERTAS_PAUSA = "alertas_pausa"
ARRASTAR_SOLTAR = "arrastar_soltar"
MODELOS_BALOES = "modelos_baloes"
MASCARAS_AUTOMATICAS = "mascaras_automaticas"
ATUALIZACAO_AUTOMATICA = "atualizacao_automatica"
AVISO_DUPLICIDADE = "aviso_duplicidade"

RECURSOS = (
    Recurso(ALERTA_URGENTE, "Alerta de urgente parado",
            "Avisa com uma janela quando uma solicitação urgente continua pendente além do tempo-limite.",
            True),
    Recurso(URGENTES_NO_TOPO, "Urgentes no topo do Histórico",
            "Mostra as urgentes pendentes primeiro e com a linha destacada.", True),
    Recurso(TEMPO_URGENTE, "Mostrar há quanto tempo está urgente",
            "Acrescenta \"há 3h20\" no Resumo e nos detalhes das urgentes pendentes.", True),
    Recurso(ALERTAS_PAUSA, "Alertas de pausa",
            "Avisos de pausa NR 17 e lanche nos horários escolhidos (sino do menu).", True),
    Recurso(ARRASTAR_SOLTAR, "Arrastar e soltar imagens",
            "Aceita imagens soltas do Explorador de Arquivos nos campos de imagens.", True),
    Recurso(MODELOS_BALOES, "Balões de modelos no formulário",
            "Mostra, abaixo das Anotações Copiáveis, os balões de frases prontas (um clique copia).", True),
    Recurso(MASCARAS_AUTOMATICAS, "Máscaras automáticas de CPF, telefone e hora",
            "Formata sozinho o que for digitado: 000.000.000-00, (85) 99999-0000 e 14:30.", True),
    Recurso(ATUALIZACAO_AUTOMATICA, "Procurar atualizações sozinho",
            "Consulta novas versões ao abrir e de tempos em tempos. Se a TI desligou isso em "
            "configuracao.json, a chave não tem efeito.", True),
    Recurso(AVISO_DUPLICIDADE, "Avisar cadastro duplicado",
            "Ao salvar um registro ou paciente com CPF ou telefone que já existe, avisa e deixa "
            "abrir o cadastro anterior. A comparação é feita só neste computador.", True),
)
PADROES = {r.chave: r.padrao for r in RECURSOS}

# tempo-limite do alerta de urgente parado (horas)
LIMITES_URGENTE = (1, 2, 4, 8, 12, 24)
LIMITE_URGENTE_PADRAO = 2
FORMATO = "%Y-%m-%d %H:%M:%S"


def limite_valido(valor) -> int:
    """Horas do tempo-limite; qualquer coisa fora das opções volta ao padrão."""
    if isinstance(valor, bool) or not isinstance(valor, int):
        return LIMITE_URGENTE_PADRAO
    return valor if valor in LIMITES_URGENTE else LIMITE_URGENTE_PADRAO


def tempo_decorrido(data_hora: str, agora: datetime) -> Optional[timedelta]:
    """Tempo desde o registro ('AAAA-MM-DD HH:MM:SS'); None se a data for ilegível.
    Relógio atrasado nunca gera tempo negativo."""
    try:
        inicio = datetime.strptime((data_hora or "")[:19], FORMATO)
    except ValueError:
        return None
    return max(timedelta(0), agora - inicio)


def rotulo_tempo(tempo: timedelta) -> str:
    """'agora há pouco' / '35 min' / '3h20' / '5h' / '2 dias' (curto, para caber nas telas)."""
    minutos = int(tempo.total_seconds() // 60)
    if minutos < 1:
        return "menos de 1 min"
    if minutos < 60:
        return f"{minutos} min"
    horas, resto = divmod(minutos, 60)
    if horas < 24:
        return f"{horas}h{resto:02d}" if resto else f"{horas}h"
    dias = horas // 24
    return f"{dias} dia" if dias == 1 else f"{dias} dias"


def urgente_parado(data_hora: str, agora: datetime, limite_horas: int) -> bool:
    tempo = tempo_decorrido(data_hora, agora)
    return tempo is not None and tempo >= timedelta(hours=limite_valido(limite_horas))


def urgentes_para_avisar(registros, agora: datetime, limite_horas: int, avisados: dict) -> list:
    """Urgentes pendentes que passaram do limite e ainda não foram avisadas (ou cujo último
    aviso foi há mais de `limite_horas`: lembra de novo). `registros`: tuplas de listar()
    (id, data_hora, nome, ...). Atualiza `avisados` ({id: quando}) e devolve as linhas a avisar,
    a mais antiga primeiro."""
    limite = timedelta(hours=limite_valido(limite_horas))
    ativos = {r[0] for r in registros}
    for rid in [i for i in avisados if i not in ativos]:      # atendida/excluída: esquece
        del avisados[rid]
    saida = []
    for reg in sorted(registros, key=lambda r: (r[1], r[0])):
        tempo = tempo_decorrido(reg[1], agora)
        if tempo is None or tempo < limite:
            continue
        ultimo = avisados.get(reg[0])
        if ultimo is None or agora - ultimo >= limite:
            avisados[reg[0]] = agora
            saida.append(reg)
    return saida
