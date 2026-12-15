"""
preferencias.py
---------------
Preferências do usuário (tema, tamanho da janela, ordenação, filtros e alertas de pausa:
liga/desliga e horários), guardadas em dados/preferencias.json. Nunca impedem o programa de abrir:
arquivo ausente, vazio ou corrompido volta aos padrões.
"""

import logging
import json
import os

from anotacoes.nucleo import lgpd
from anotacoes.nucleo.modelos import validar_modelos
from anotacoes.nucleo.pausas import horarios_validos, nomes_validos
from anotacoes.nucleo.prazos import validar_prazos
from anotacoes.nucleo.recursos import ALERTAS_PAUSA, PADROES, limite_valido

log = logging.getLogger(__name__)

CHAVE_ALERTAS_PAUSA = "alertas_pausa"
CHAVE_HORARIOS_PAUSA = "horarios_pausa"
CHAVE_NOMES_PAUSA = "nomes_pausa"
CHAVE_MODELOS = "modelos_descricao"
CHAVE_PRAZOS_RETORNO = "prazos_retorno"
CHAVE_PRIMEIRO_USO = "primeiro_uso_concluido"
CHAVE_LGPD_DESCRICAO = "lgpd_modo_descricao"
CHAVE_LGPD_ANONIMIZAR = "lgpd_anonimizar"
CHAVE_RECURSOS = "recursos"
CHAVE_LIMITE_URGENTE = "urgente_limite_horas"


def deve_mostrar_primeiro_uso(concluido: bool, total_registros: int, tem_pin: bool) -> bool:
    """Assistente de boas-vindas: só em instalação realmente nova (sem registros, sem PIN e
    sem ter sido concluído antes)."""
    return not (concluido or total_registros > 0 or tem_pin)


class Preferencias:
    def __init__(self, caminho: str) -> None:
        self.caminho = caminho
        self.dados = self._ler()

    def _ler(self) -> dict:
        try:
            with open(self.caminho, encoding="utf-8") as arq:
                dados = json.load(arq)
            return dados if isinstance(dados, dict) else {}
        except (OSError, ValueError):
            return {}

    def get(self, chave: str, padrao=None):
        return self.dados.get(chave, padrao)

    def definir(self, **valores) -> None:
        self.dados.update(valores)

    @property
    def alertas_pausa(self) -> bool:
        """Alertas de pausa ligados? Padrão: sim.
        Valor inválido no arquivo (ex.: texto) volta ao padrão."""
        valor = self.dados.get(CHAVE_ALERTAS_PAUSA, True)
        return valor if isinstance(valor, bool) else True

    @alertas_pausa.setter
    def alertas_pausa(self, ativo: bool) -> None:
        self.dados[CHAVE_ALERTAS_PAUSA] = bool(ativo)

    def recurso(self, chave: str) -> bool:
        """Funcionalidade opcional ligada? (chaves em nucleo/recursos.py). Valor ausente ou
        inválido -> padrão. Os alertas de pausa usam a preferência antiga `alertas_pausa`."""
        if chave == ALERTAS_PAUSA:
            return self.alertas_pausa
        guardados = self.dados.get(CHAVE_RECURSOS)
        valor = guardados.get(chave) if isinstance(guardados, dict) else None
        return valor if isinstance(valor, bool) else PADROES.get(chave, False)

    def definir_recurso(self, chave: str, ativo: bool) -> None:
        if chave == ALERTAS_PAUSA:
            self.alertas_pausa = ativo
            return
        if chave not in PADROES:
            raise KeyError(f"Recurso desconhecido: {chave}")
        guardados = self.dados.get(CHAVE_RECURSOS)
        if not isinstance(guardados, dict):
            guardados = self.dados[CHAVE_RECURSOS] = {}
        guardados[chave] = bool(ativo)

    @property
    def urgente_limite_horas(self) -> int:
        """Tempo-limite (horas) do alerta de urgente parado. Padrão: 2."""
        return limite_valido(self.dados.get(CHAVE_LIMITE_URGENTE))

    @urgente_limite_horas.setter
    def urgente_limite_horas(self, horas: int) -> None:
        self.dados[CHAVE_LIMITE_URGENTE] = limite_valido(horas)

    @property
    def horarios_pausa(self) -> dict:
        """{"nr17_1": "14:40", "lanche": "17:00", "nr17_2": "18:10"} (ou os que o
        usuário escolheu). Ausente ou inválido volta ao padrão, item a item."""
        return horarios_validos(self.dados.get(CHAVE_HORARIOS_PAUSA))

    @horarios_pausa.setter
    def horarios_pausa(self, horarios: dict) -> None:
        self.dados[CHAVE_HORARIOS_PAUSA] = horarios_validos(horarios)

    @property
    def nomes_pausa(self) -> dict:
        """{"nr17_1": "Pausa NR 17 (1ª)", ...} (ou os nomes que o usuário escolheu).
        Ausente ou vazio volta ao nome padrão, item a item."""
        return nomes_validos(self.dados.get(CHAVE_NOMES_PAUSA))

    @nomes_pausa.setter
    def nomes_pausa(self, nomes: dict) -> None:
        self.dados[CHAVE_NOMES_PAUSA] = nomes_validos(nomes)

    @property
    def prazos_retorno(self) -> list:
        """Dias dos atalhos de "Retornar em" (padrão: [1, 3, 7] = Amanhã, 3 dias, 7 dias)."""
        return validar_prazos(self.dados.get(CHAVE_PRAZOS_RETORNO))

    @prazos_retorno.setter
    def prazos_retorno(self, prazos) -> None:
        self.dados[CHAVE_PRAZOS_RETORNO] = validar_prazos(prazos)

    @property
    def modelos_descricao(self) -> list:
        """Modelos de descrição ([{"titulo", "texto"}]). Ausente/inválido -> os padrões."""
        return validar_modelos(self.dados.get(CHAVE_MODELOS))

    @modelos_descricao.setter
    def modelos_descricao(self, modelos: list) -> None:
        self.dados[CHAVE_MODELOS] = validar_modelos(modelos)

    @property
    def lgpd_modo_descricao(self) -> str:
        """Como a descrição de uma solicitação atendida é anonimizada: "limpar" (padrão: tira
        só o que identifica) ou "apagar" (troca o texto todo). Valor inválido volta ao padrão."""
        return lgpd.modo_valido(self.dados.get(CHAVE_LGPD_DESCRICAO))

    @lgpd_modo_descricao.setter
    def lgpd_modo_descricao(self, modo: str) -> None:
        self.dados[CHAVE_LGPD_DESCRICAO] = lgpd.modo_valido(modo)

    @property
    def lgpd_anonimizar(self) -> bool:
        """Chave geral da anonimização. Só vale desligada se estiver explicitamente `false`:
        ausente ou inválido = ligada (padrão seguro)."""
        return self.dados.get(CHAVE_LGPD_ANONIMIZAR) is not False

    @lgpd_anonimizar.setter
    def lgpd_anonimizar(self, ativa: bool) -> None:
        self.dados[CHAVE_LGPD_ANONIMIZAR] = bool(ativa)

    @property
    def primeiro_uso_concluido(self) -> bool:
        return self.dados.get(CHAVE_PRIMEIRO_USO) is True

    @primeiro_uso_concluido.setter
    def primeiro_uso_concluido(self, valor: bool) -> None:
        self.dados[CHAVE_PRIMEIRO_USO] = bool(valor)

    def salvar(self) -> bool:
        """Grava com segurança (arquivo temporário + troca). False se não foi possível."""
        temporario = self.caminho + ".tmp"
        try:
            with open(temporario, "w", encoding="utf-8") as arq:
                json.dump(self.dados, arq, ensure_ascii=False, indent=2)
            os.replace(temporario, self.caminho)
            return True
        except OSError:
            try:
                os.remove(temporario)
            except OSError:
                log.warning("Falha ignorada em salvar()", exc_info=True)
            return False
