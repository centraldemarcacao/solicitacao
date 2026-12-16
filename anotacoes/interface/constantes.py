"""Constantes compartilhadas da interface (nomes das páginas, tamanhos, filtros)."""

from anotacoes.nucleo.database import STATUS_ATENDIDA, STATUS_PENDENTE

PAG_RESUMO = "resumo"
PAG_AGENDA = "agenda"
PAG_NOVO = "novo"
PAG_HIST = "historico"
PAG_LIXO = "lixeira"
PAG_CONTATOS = "contatos"
PAG_BACKUP = "backup"       # sem página própria: é uma aba de Configurações
PAG_PAINEL = "painel"
PAG_CONFIG = "config"       # sem item no menu: abre pela engrenagem do rodapé (Ctrl + ,)

# Tamanho de projeto da janela (unidades lógicas, antes da escala do Windows)
LARGURA_BASE, ALTURA_BASE = 1240, 780
MINIMO_LARGURA, MINIMO_ALTURA = 1200, 700

# rótulo -> (status, somente retornos de hoje/atrasados, somente urgentes)
FILTROS_STATUS = {
    "Todos": (None, False, False),
    "Pendentes": (STATUS_PENDENTE, False, False),
    "Atendidas": (STATUS_ATENDIDA, False, False),
    "Retornos": (None, True, False),
    "Urgentes": (STATUS_PENDENTE, False, True),
}
PERIODOS = ("Todo o período", "Hoje", "Últimos 7 dias", "Este mês")

COLUNAS_ORDENAVEIS = ("urgente", "data_hora", "nome", "contato", "descricao", "retorno", "status")
