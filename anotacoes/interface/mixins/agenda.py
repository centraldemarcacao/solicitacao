"""
agenda.py
---------
Página "Agenda do dia": os retornos de solicitações e de contatos ativos num só lugar, por
horário. Mostra o dia escolhido (◀ ▶ ou "Hoje"); em "hoje" os atrasados vêm primeiro.
As regras de montagem/ordenação ficam em nucleo/agenda.py.
"""

from datetime import date, datetime, timedelta

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.widgets import DialogoConfirmacao, Pilula, alinhar_esquerda, fonte
from anotacoes.nucleo import agenda as ag
from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.util import DIAS, MESES, exibir_nome, plural, resumir


def titulo_do_dia(dia: date, hoje: date) -> str:
    """'Hoje • quarta-feira, 16 de dezembro' (ou Amanhã / Ontem)."""
    base = f"{DIAS[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]}"
    rel = {0: "Hoje", 1: "Amanhã", -1: "Ontem"}.get((dia - hoje).days)
    return f"{rel} • {base}" if rel else base


class AgendaMixin:
    """Requer: self._card, self._cabecalho, self.db, self.ver_detalhes(id),
    self._abrir_contato_do_alerta(id)."""

    def _criar_pagina_agenda(self, pai) -> ctk.CTkFrame:
        pagina = ctk.CTkFrame(pai, fg_color="transparent")
        self._cabecalho(pagina, "Agenda do dia",
                        "Retornos de solicitações e de contatos ativos, por horário.")
        self._agenda_dia = date.today()

        barra = ctk.CTkFrame(pagina, fg_color="transparent")
        barra.pack(fill="x", padx=34, pady=(0, 12))
        self.btn_agenda_ant = ctk.CTkButton(
            barra, text="◀", width=44, height=38, font=fonte(15, "bold"), fg_color="transparent",
            text_color=T.TEAL, border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
            command=lambda: self.agenda_mover(-1))
        self.btn_agenda_ant.pack(side="left")
        self.btn_agenda_hoje = ctk.CTkButton(
            barra, text="Hoje", width=84, height=38, font=fonte(14, "bold"), fg_color=T.TEAL,
            hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
            command=lambda: self.agenda_mover(0))
        self.btn_agenda_hoje.pack(side="left", padx=8)
        self.btn_agenda_prox = ctk.CTkButton(
            barra, text="▶", width=44, height=38, font=fonte(15, "bold"), fg_color="transparent",
            text_color=T.TEAL, border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
            command=lambda: self.agenda_mover(1))
        self.btn_agenda_prox.pack(side="left")
        self.lbl_agenda_dia = ctk.CTkLabel(barra, text="", font=fonte(17, "bold"),
                                           text_color=T.TEXTO, anchor="w")
        self.lbl_agenda_dia.pack(side="left", padx=18)

        card = self._card(pagina)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 30))
        rolavel = getattr(ctk, "CTkScrollableFrame", None) or ctk.CTkFrame   # (a simulação não tem)
        self.lista_agenda = rolavel(card, fg_color="transparent")
        self.lista_agenda.pack(fill="both", expand=True, padx=14, pady=14)
        return pagina

    # ------------------------------------------------------------------
    # Duplicidade (mesmo CPF ou telefone já cadastrado)
    # ------------------------------------------------------------------
    def confirmar_duplicidade(self, cpf="", telefone="", pai=None, ignorar_solicitacao=None,
                              ignorar_contato=None, abrir_anterior=True) -> bool:
        """True = pode salvar. Se já existir cadastro com o mesmo CPF/telefone, pergunta:
        "Salvar mesmo assim" (True) ou "Ver o anterior" (abre o cadastro e devolve False).
        `abrir_anterior=False` (janela modal aberta): o botão só volta ao formulário."""
        if not self.prefs.recurso(rec.AVISO_DUPLICIDADE):
            return True
        try:
            achados = ag.procurar_duplicados(self.db, cpf, telefone, ignorar_solicitacao,
                                             ignorar_contato)
        except Exception:
            return True               # a checagem nunca impede de salvar
        if not achados:
            return True
        primeiro = achados[0]
        resumo = "; ".join(f"{exibir_nome(a.nome)} ({a.motivo}, {a.detalhe})" for a in achados[:3])
        mais = len(achados) - 3
        if mais > 0:
            resumo += f" e mais {mais}"
        if DialogoConfirmacao.perguntar(
                pai or self, "Cadastro já existente", resumir(resumo, 120),
                "Já existe um cadastro com o mesmo CPF ou telefone. Salvar mesmo assim cria "
                "outro. Para evitar duplicados, veja o cadastro anterior.",
                "Salvar mesmo assim", nome_icone="warning", cor=T.AMBAR,
                cor_hover=T.AMBAR_HOVER, cor_clara=T.AMBAR_CLARO,
                texto_cancelar="Ver o anterior" if abrir_anterior else "Voltar"):
            return True
        if abrir_anterior:
            if primeiro.origem == ag.ORIGEM_CONTATO:
                self._abrir_contato_do_alerta(primeiro.id)
            else:
                self.ver_detalhes(primeiro.id)
        return False

    def agenda_mover(self, passos: int) -> None:
        """-1/+1 = dia anterior/seguinte; 0 = volta para hoje."""
        self._agenda_dia = date.today() if passos == 0 else self._agenda_dia + timedelta(days=passos)
        self.atualizar_agenda()

    def atualizar_agenda(self) -> None:
        hoje = date.today()
        dia = self._agenda_dia
        self.lbl_agenda_dia.configure(text=titulo_do_dia(dia, hoje))
        for filho in self.lista_agenda.winfo_children():
            filho.destroy()
        itens = ag.montar_agenda(self.db, dia.isoformat(), hoje.isoformat())
        if not itens:
            ctk.CTkLabel(
                self.lista_agenda, text="Nada agendado para este dia.", font=fonte(15, "bold"),
                text_color=T.TEXTO).pack(pady=(40, 4))
            ctk.CTkLabel(
                self.lista_agenda, text="Os retornos marcados em registros e contatos aparecem aqui.",
                font=fonte(13), text_color=T.TEXTO_SUAVE).pack()
            return
        grupos = (
            ("Atrasados", [i for i in itens if i.atrasado]),
            ("Com horário", [i for i in itens if not i.atrasado and i.hora]),
            ("Sem horário", [i for i in itens if not i.atrasado and not i.hora]),
        )
        for titulo, lista in grupos:
            if not lista:
                continue
            ctk.CTkLabel(
                self.lista_agenda, text=f"{titulo} • {plural(len(lista), 'item', 'itens')}",
                font=fonte(13, "bold"), text_color=T.VERMELHO if titulo == "Atrasados" else T.TEXTO_SUAVE,
                anchor="w").pack(fill="x", padx=6, pady=(10, 2))
            for item in lista:
                self._linha_agenda(item)

    def _linha_agenda(self, item) -> None:
        linha = ctk.CTkFrame(self.lista_agenda, fg_color=T.FUNDO, corner_radius=10)
        linha.pack(fill="x", pady=3, padx=2)
        contato = item.origem == ag.ORIGEM_CONTATO
        abrir = ((lambda i=item.id: self._abrir_contato_do_alerta(i)) if contato
                 else (lambda i=item.id: self.ver_detalhes(i)))
        ctk.CTkButton(
            linha, text="Abrir paciente" if contato else "Abrir", width=124 if contato else 84,
            height=34, corner_radius=8, font=fonte(13, "bold"), fg_color="transparent",
            text_color=T.TEAL, border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
            command=abrir).pack(side="right", padx=12, pady=10)
        if item.atrasado:
            hora = datetime.strptime(item.data, "%Y-%m-%d").strftime("%d/%m")
            hora = f"{hora} {item.hora}".strip()
        else:
            hora = item.hora or "—"
        ctk.CTkLabel(linha, text=hora, width=92, font=fonte(15, "bold"),
                     text_color=T.VERMELHO if item.atrasado else T.TEAL, anchor="w"
                     ).pack(side="left", padx=(14, 6), pady=10)
        textos = ctk.CTkFrame(linha, fg_color="transparent")
        textos.pack(side="left", fill="x", expand=True, pady=8)
        topo = ctk.CTkFrame(textos, fg_color="transparent")
        topo.pack(anchor="w")
        ctk.CTkLabel(topo, text=resumir(exibir_nome(item.nome), 40), font=fonte(14, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(side="left")
        Pilula(topo, "Contato ativo" if contato else "Solicitação",
               T.TEAL_CLARO, T.TEAL, 11).pack(side="left", padx=10)
        alinhar_esquerda(ctk.CTkLabel(
            textos, text=resumir(item.detalhe, 90) or "sem detalhes", font=fonte(12),
            text_color=T.TEXTO_SUAVE, anchor="w")).pack(anchor="w")
