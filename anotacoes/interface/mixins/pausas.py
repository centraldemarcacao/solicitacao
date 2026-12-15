"""
pausas.py
---------
Alertas de pausa do dia (padrão: 14:40 NR 17, 17:00 lanche e 18:10 NR 17; os horários são editáveis).
Os horários e a regra de "já avisei hoje" ficam em nucleo/pausas.py.

  - A checagem roda no próprio laço do Tk (`after`, a cada segundo): é só
    uma comparação de horário, não trava a janela e dispensa thread (o Tk não
    pode ser usado fora da thread principal).
  - O aviso é uma janelinha sem bloqueio (a pessoa pode terminar o que está
    fazendo), sempre à frente das outras e com sinal sonoro.
  - O sino do relógio (menu lateral) abre a janela "Alertas de pausa": liga/desliga
    e muda os três horários. Ctrl + L liga/desliga direto. Tudo fica salvo em
    preferencias.json ("alertas_pausa" e "horarios_pausa").
"""

import logging
from datetime import datetime

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.icons import icone
from anotacoes.interface.widgets import alinhar_esquerda, centralizar, fonte
from anotacoes.nucleo import inicializacao
from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.database import STATUS_PENDENTE
from anotacoes.nucleo.pausas import (HORARIOS_PADRAO, MODELOS, NOMES_PADRAO,
                                     interpretar_horario, limpar_nome, marcar_avisada,
                                     marcar_retorno_avisado, montar_pausas, pausa_devida,
                                     retorno_devido)

log = logging.getLogger(__name__)

INTERVALO_MS = 1000          # com 1 s o aviso sai em HH:MM:00 (no máximo 1 s depois)
BIPES = 3                    # quantas vezes o sinal sonoro se repete
INTERVALO_BIPES_MS = 700


def _tocar_sinal(janela) -> None:
    """Sinal sonoro do sistema (Windows); em outros sistemas, o bip do Tk."""
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        try:
            janela.bell()
        except Exception:
            log.debug("Falha ignorada em _tocar_sinal()", exc_info=True)


class DialogoPausa(ctk.CTkToplevel):
    """Aviso de pausa. Não é modal e não depende da janela principal estar visível."""

    def __init__(self, pai, pausa) -> None:
        super().__init__(pai, fg_color=T.CARD)
        lanche = pausa.tipo == "lanche"
        cor = T.AMBAR if lanche else T.TEAL
        cor_hover = T.AMBAR_HOVER if lanche else T.TEAL_ESCURO
        cor_clara = T.AMBAR_CLARO if lanche else T.TEAL_CLARO

        self.title(pausa.titulo)
        self.resizable(False, False)
        centralizar(self, pai, 460, 280)
        # Sem `transient`: no Windows, uma janela filha de outra minimizada
        # fica escondida, e o aviso precisa aparecer mesmo assim.
        self.attributes("-topmost", True)

        ctk.CTkFrame(self, fg_color=cor, height=6, corner_radius=0).pack(fill="x")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=30, pady=(24, 8))

        topo = ctk.CTkFrame(corpo, fg_color="transparent")
        topo.pack(fill="x")
        circulo = ctk.CTkFrame(topo, width=56, height=56, corner_radius=28, fg_color=cor_clara)
        circulo.pack(side="left")
        circulo.pack_propagate(False)
        ctk.CTkLabel(circulo, text="", image=icone("clock", cor, 28)).place(
            relx=0.5, rely=0.5, anchor="center")
        textos = ctk.CTkFrame(topo, fg_color="transparent")
        textos.pack(side="left", padx=(16, 0), fill="x", expand=True)
        ctk.CTkLabel(textos, text=pausa.titulo, font=fonte(19, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w")
        ctk.CTkLabel(textos, text=pausa.rotulo, font=fonte(14, "bold"),
                     text_color=cor, anchor="w").pack(anchor="w")

        alinhar_esquerda(ctk.CTkLabel(
            corpo, text=pausa.mensagem, font=fonte(14), text_color=T.TEXTO_SUAVE,
            anchor="w", wraplength=390)).pack(anchor="w", pady=(18, 0))

        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=30, pady=(8, 24))
        self._ok = ctk.CTkButton(
            botoes, text="Ok, vou pausar", width=150, height=42, font=fonte(14, "bold"),
            fg_color=cor, hover_color=cor_hover, text_color=T.SOBRE_COR,
            command=self.destroy)
        self._ok.pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self.destroy())
        self._trazer_para_frente()

    def _trazer_para_frente(self) -> None:
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            log.debug("Falha ignorada em _trazer_para_frente()", exc_info=True)


class DialogoRetorno(ctk.CTkToplevel):
    """Aviso de retorno agendado (data + horário). Igual ao de pausa: não é modal, fica à frente
    das outras janelas e toca o sinal; oferece abrir a solicitação."""

    def __init__(self, pai, item, ao_abrir, contato: bool = False) -> None:
        super().__init__(pai, fg_color=T.CARD)
        rid, hora, nome, contato_info, descricao = item[:5]
        titulo = "Retornar contato" if contato else "Retorno agendado"
        self.title(titulo)
        self.resizable(False, False)
        centralizar(self, pai, 460, 320)
        self.attributes("-topmost", True)

        ctk.CTkFrame(self, fg_color=T.AMBAR, height=6, corner_radius=0).pack(fill="x")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=30, pady=(24, 8))
        topo = ctk.CTkFrame(corpo, fg_color="transparent")
        topo.pack(fill="x")
        circulo = ctk.CTkFrame(topo, width=56, height=56, corner_radius=28, fg_color=T.AMBAR_CLARO)
        circulo.pack(side="left")
        circulo.pack_propagate(False)
        ctk.CTkLabel(circulo, text="", image=icone("bell", T.AMBAR, 28)).place(
            relx=0.5, rely=0.5, anchor="center")
        textos = ctk.CTkFrame(topo, fg_color="transparent")
        textos.pack(side="left", padx=(16, 0), fill="x", expand=True)
        ctk.CTkLabel(textos, text=titulo, font=fonte(19, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w")
        ctk.CTkLabel(textos, text=f"{hora}  •  " + (f"Paciente nº {rid}" if contato
                                                    else f"Solicitação nº {rid}"),
                     font=fonte(14, "bold"),
                     text_color=T.AMBAR, anchor="w").pack(anchor="w")

        resumo = " ".join((descricao or "").split())
        if len(resumo) > 140:
            resumo = resumo[:137] + "..."
        linhas = [t for t in ((nome or "").strip(), (contato_info or "").strip(), resumo) if t]
        alinhar_esquerda(ctk.CTkLabel(
            corpo, text="\n".join(linhas) or "Sem detalhes.", font=fonte(14),
            text_color=T.TEXTO_SUAVE, anchor="w", wraplength=390,
        )).pack(anchor="w", pady=(18, 0))

        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=30, pady=(8, 24))
        ctk.CTkButton(
            botoes, text="Ok", width=90, height=42, font=fonte(14, "bold"),
            fg_color=T.AMBAR, hover_color=T.AMBAR_HOVER, text_color=T.SOBRE_COR,
            command=self.destroy).pack(side="right")
        ctk.CTkButton(
            botoes, text="Abrir paciente" if contato else "Abrir solicitação", width=150, height=42, font=fonte(14, "bold"),
            fg_color="transparent", text_color=T.TEXTO, border_width=2,
            border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
            command=lambda: (self.destroy(), ao_abrir(rid))).pack(side="right", padx=(0, 10))
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            log.debug("Falha ignorada em DialogoRetorno()", exc_info=True)


class DialogoUrgentes(ctk.CTkToplevel):
    """Aviso de solicitações urgentes que continuam pendentes além do tempo-limite. Não é modal;
    lista até 5 (a mais antiga primeiro) com botão para abrir cada uma."""
    MAX_LINHAS = 5

    def __init__(self, pai, registros, agora, ao_abrir) -> None:
        super().__init__(pai, fg_color=T.CARD)
        self.title("Urgente pendente")
        self.resizable(False, False)
        mostradas = registros[:self.MAX_LINHAS]
        centralizar(self, pai, 500, 250 + 54 * len(mostradas))
        self.attributes("-topmost", True)
        ctk.CTkFrame(self, fg_color=T.VERMELHO, height=6, corner_radius=0).pack(fill="x")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=30, pady=(22, 8))
        topo = ctk.CTkFrame(corpo, fg_color="transparent")
        topo.pack(fill="x")
        circulo = ctk.CTkFrame(topo, width=56, height=56, corner_radius=28, fg_color=T.VERMELHO_CLARO)
        circulo.pack(side="left")
        circulo.pack_propagate(False)
        ctk.CTkLabel(circulo, text="", image=icone("warning", T.VERMELHO, 28)).place(
            relx=0.5, rely=0.5, anchor="center")
        textos = ctk.CTkFrame(topo, fg_color="transparent")
        textos.pack(side="left", padx=(16, 0), fill="x", expand=True)
        total = len(registros)
        ctk.CTkLabel(textos, text="Urgente sem atendimento" if total == 1
                     else f"{total} urgentes sem atendimento", font=fonte(19, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w")
        ctk.CTkLabel(textos, text="Pendente além do tempo-limite", font=fonte(13, "bold"),
                     text_color=T.VERMELHO, anchor="w").pack(anchor="w")
        for reg in mostradas:
            tempo = rec.tempo_decorrido(reg[1], agora)
            linha = ctk.CTkFrame(corpo, fg_color="transparent")
            linha.pack(fill="x", pady=(10, 0))
            ctk.CTkButton(
                linha, text="Abrir", width=76, height=34, font=fonte(13, "bold"),
                fg_color="transparent", text_color=T.TEAL, border_width=2, border_color=T.TEAL,
                hover_color=T.TEAL_CLARO,
                command=lambda i=reg[0]: (self.destroy(), ao_abrir(i))).pack(side="right")
            nome = (reg[2] or "").strip() or "Sem nome"
            ctk.CTkLabel(
                linha, text=f"{nome}  •  urgente há {rec.rotulo_tempo(tempo) if tempo else '?'}",
                font=fonte(14), text_color=T.TEXTO, anchor="w", wraplength=340,
            ).pack(side="left", fill="x", expand=True)
        if total > len(mostradas):
            ctk.CTkLabel(corpo, text=f"e mais {total - len(mostradas)} no Resumo do dia.",
                         font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w").pack(anchor="w", pady=(10, 0))
        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=30, pady=(8, 22))
        ctk.CTkButton(botoes, text="Ok", width=90, height=42, font=fonte(14, "bold"),
                      fg_color=T.VERMELHO, hover_color=T.VERMELHO_HOVER, text_color=T.SOBRE_COR,
                      command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            log.debug("Falha ignorada em DialogoUrgentes()", exc_info=True)


class DialogoHorariosPausa(ctk.CTkToplevel):
    """Janela "Alertas de pausa": liga/desliga e horários. Não é modal, para que um
    aviso que chegue enquanto ela está aberta possa ser fechado normalmente."""

    def __init__(self, pai, ativo: bool, horarios: dict, ao_salvar, inicio_windows=None,
                 nomes: dict = None) -> None:
        """`inicio_windows`: None = indisponível (só no .exe); True/False = estado atual.
        `ao_salvar(ativo, horarios, inicio_windows, nomes)`. `nomes`: {chave: nome} (None = padrão)."""
        super().__init__(pai, fg_color=T.CARD)
        self._ao_salvar = ao_salvar
        self.title("Alertas de pausa")
        self.resizable(False, False)
        centralizar(self, pai, 520, 640)
        self.transient(pai)

        ctk.CTkFrame(self, fg_color=T.TEAL, height=6, corner_radius=0).pack(fill="x")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=30, pady=(22, 0))

        ctk.CTkLabel(corpo, text="Alertas de pausa", font=fonte(19, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w")
        alinhar_esquerda(ctk.CTkLabel(
            corpo, text="Uma janela com sinal sonoro avisa nos horários abaixo, todos os dias. "
                        "Você pode mudar o nome e o horário de cada pausa (formato 14:40). "
                        "O nome aparece no título do aviso. Os avisos de retorno "
                        "agendado não dependem desta opção: ficam sempre ativos.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=450,
        )).pack(anchor="w", pady=(4, 14))

        self.chk_ativo = ctk.CTkCheckBox(
            corpo, text="Avisar nos horários de pausa", font=fonte(14, "bold"),
            text_color=T.TEXTO, fg_color=T.TEAL, hover_color=T.TEAL_ESCURO,
            border_color=T.BORDA_FORTE, checkmark_color=T.SOBRE_COR)
        (self.chk_ativo.select if ativo else self.chk_ativo.deselect)()
        self.chk_ativo.pack(anchor="w", pady=(0, 12))

        nomes = nomes or {}
        cabecalho = ctk.CTkFrame(corpo, fg_color="transparent")
        cabecalho.pack(fill="x")
        ctk.CTkLabel(cabecalho, text="Horário", width=96, font=fonte(12, "bold"),
                     text_color=T.TEXTO_SUAVE, anchor="w").pack(side="right")
        ctk.CTkLabel(cabecalho, text="Nome da pausa", font=fonte(12, "bold"),
                     text_color=T.TEXTO_SUAVE, anchor="w").pack(side="left")
        self.entradas = {}
        self.entradas_nome = {}
        for chave, _padrao, _tipo, _titulo, nome_padrao, _msg in MODELOS:
            linha = ctk.CTkFrame(corpo, fg_color="transparent")
            linha.pack(fill="x", pady=5)
            entrada = ctk.CTkEntry(
                linha, width=96, height=40, font=fonte(15, "bold"), fg_color=T.SUPERFICIE,
                border_color=T.BORDA_FORTE, text_color=T.TEXTO)
            entrada.pack(side="right")
            entrada.insert(0, horarios.get(chave, HORARIOS_PADRAO[chave]))
            self.entradas[chave] = entrada
            nome = ctk.CTkEntry(
                linha, height=40, font=fonte(14), fg_color=T.SUPERFICIE,
                border_color=T.BORDA_FORTE, text_color=T.TEXTO)
            nome.pack(side="left", fill="x", expand=True, padx=(0, 12))
            nome.insert(0, nomes.get(chave) or nome_padrao)
            self.entradas_nome[chave] = nome

        self.chk_inicio = None
        if inicio_windows is None:
            alinhar_esquerda(ctk.CTkLabel(
                corpo, text="Iniciar com o Windows: disponível só no programa instalado (.exe).",
                font=fonte(12), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=410,
            )).pack(anchor="w", pady=(14, 0))
        else:
            self.chk_inicio = ctk.CTkCheckBox(
                corpo, text="Abrir o programa ao ligar o computador (minimizado)",
                font=fonte(14), text_color=T.TEXTO, fg_color=T.TEAL, hover_color=T.TEAL_ESCURO,
                border_color=T.BORDA_FORTE, checkmark_color=T.SOBRE_COR)
            (self.chk_inicio.select if inicio_windows else self.chk_inicio.deselect)()
            self.chk_inicio.pack(anchor="w", pady=(14, 0))
            alinhar_esquerda(ctk.CTkLabel(
                corpo, text="Os alertas só tocam com o programa aberto; assim ele já abre sozinho, "
                            "na barra de tarefas.", font=fonte(12), text_color=T.TEXTO_SUAVE,
                anchor="w", wraplength=410)).pack(anchor="w", pady=(2, 0))

        self.lbl_erro = ctk.CTkLabel(corpo, text="", font=fonte(13, "bold"),
                                     text_color=T.VERMELHO, anchor="w", wraplength=410)
        self.lbl_erro.pack(anchor="w", pady=(10, 0))

        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=30, pady=(10, 24))
        ctk.CTkButton(
            botoes, text="Salvar", width=110, height=42, font=fonte(14, "bold"),
            fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
            command=self._salvar).pack(side="right")
        ctk.CTkButton(
            botoes, text="Cancelar", width=110, height=42, font=fonte(14, "bold"),
            fg_color="transparent", text_color=T.TEXTO, border_width=2,
            border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
            command=self.destroy).pack(side="right", padx=(0, 10))
        ctk.CTkButton(
            botoes, text="Restaurar padrão", width=130, height=42, font=fonte(13, "bold"),
            fg_color="transparent", text_color=T.TEXTO_SUAVE, hover_color=T.FUNDO,
            command=self._restaurar).pack(side="left")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._salvar())
        self.after(150, self._focar)

    def _focar(self) -> None:
        try:
            self.lift()
            self.focus_force()
        except Exception:
            log.debug("Falha ignorada em _focar()", exc_info=True)

    def _restaurar(self) -> None:
        for chave, entrada in self.entradas.items():
            entrada.delete(0, "end")
            entrada.insert(0, HORARIOS_PADRAO[chave])
        for chave, entrada in self.entradas_nome.items():
            entrada.delete(0, "end")
            entrada.insert(0, NOMES_PADRAO[chave])
        self.lbl_erro.configure(text="")

    def _validar(self):
        """Retorna (horarios, nomes, None) ou (None, None, mensagem de erro)."""
        horarios, nomes = {}, {}
        for chave, _padrao, _tipo, _titulo, nome_padrao, _msg in MODELOS:
            nome = limpar_nome(self.entradas_nome[chave].get())
            if not nome:
                return None, None, f"Informe o nome da pausa das {self.entradas[chave].get().strip()}."
            nomes[chave] = nome
            hora = interpretar_horario(self.entradas[chave].get())
            if hora is None:
                return None, None, f"Horário inválido em \"{nome}\". Use o formato 14:40."
            horarios[chave] = hora.strftime("%H:%M")
        if len(set(horarios.values())) < len(horarios):
            return None, None, "Dois alertas estão no mesmo horário. Escolha horários diferentes."
        return horarios, nomes, None

    def _salvar(self) -> None:
        horarios, nomes, erro = self._validar()
        self.lbl_erro.configure(text=erro or "")
        if erro:
            return
        inicio = None if self.chk_inicio is None else bool(self.chk_inicio.get())
        self._ao_salvar(bool(self.chk_ativo.get()), horarios, inicio, nomes)
        self.destroy()


class PausasMixin:
    """Requer: self.prefs, self.toast, self.after, self._rodape_relogio."""

    # ==================================================================
    # Laço de verificação
    # ==================================================================
    def _iniciar_pausas(self) -> None:
        self._pausas_avisadas = set()   # (data, chave, "HH:MM") já avisados
        self._dialogo_pausa = None
        self._dialogo_retorno = None
        self._retornos_avisados = set()  # (data, id, "HH:MM") já avisados
        self._retornos_cache = (None, [])  # (minuto da consulta, itens de hoje com horário)
        self._dialogo_urgente = None
        self._dialogo_retorno_contato = None
        self._retornos_contatos_avisados = set()   # (data, id, "HH:MM") de Contatos ativos
        self._retornos_contatos_cache = (None, [])
        self._urgentes_avisados = {}       # id -> quando foi o último aviso de urgente parado
        self._urgentes_cache = (None, [])  # (minuto da consulta, urgentes pendentes)
        self._dialogo_horarios = None
        self._pausas = montar_pausas(self.prefs.horarios_pausa, self.prefs.nomes_pausa)
        self.after(INTERVALO_MS, self._ciclo_pausas)

    def _ciclo_pausas(self) -> None:
        try:
            agora = datetime.now()
            if self.prefs.alertas_pausa:
                pausa = pausa_devida(agora, self._pausas_avisadas, self._pausas)
                if pausa is not None:
                    # Marca antes de mostrar: se algo falhar, não repete a cada segundo.
                    marcar_avisada(self._pausas_avisadas, pausa, agora.date())
                    self._avisar_pausa(pausa)
            self._checar_retornos(agora)       # retorno agendado avisa SEMPRE (sino só vale p/ pausas)
            self._checar_retornos_contatos(agora)   # retorno de Contatos ativos (data + horário)
            self._checar_urgentes(agora)       # urgente parado: chave própria em Configurações > Recursos
        except Exception:
            log.debug("Falha no ciclo de alertas", exc_info=True)   # nunca para o laço
        self.after(INTERVALO_MS, self._ciclo_pausas)

    def _checar_retornos(self, agora) -> None:
        """Retorno marcado com horário: avisa na hora, sempre (independe do sino das pausas).
        A consulta ao banco é feita no máximo uma vez por minuto."""
        minuto = agora.strftime("%Y-%m-%d %H:%M")
        if self._retornos_cache[0] != minuto:
            try:
                itens = self.db.retornos_com_horario(agora.date().isoformat())
            except Exception:
                log.debug("Falha ao consultar retornos com horário", exc_info=True)
                itens = []
            self._retornos_cache = (minuto, itens)
        item = retorno_devido(agora, self._retornos_cache[1], self._retornos_avisados)
        if item is None:
            return
        marcar_retorno_avisado(self._retornos_avisados, item, agora.date())
        self._avisar_retorno(item)

    def _checar_retornos_contatos(self, agora) -> None:
        """Igual a _checar_retornos, para pacientes de Contatos ativos com retorno marcado."""
        minuto = agora.strftime("%Y-%m-%d %H:%M")
        if self._retornos_contatos_cache[0] != minuto:
            try:
                itens = self.db.retornos_contatos_com_horario(agora.date().isoformat())
            except Exception:
                log.debug("Falha ao consultar retornos de contatos", exc_info=True)
                itens = []
            self._retornos_contatos_cache = (minuto, itens)
        item = retorno_devido(agora, self._retornos_contatos_cache[1], self._retornos_contatos_avisados)
        if item is None:
            return
        marcar_retorno_avisado(self._retornos_contatos_avisados, item, agora.date())
        anterior = self._dialogo_retorno_contato
        if anterior is not None:
            try:
                anterior.destroy()
            except Exception:
                log.debug("Falha ao fechar o aviso de retorno de contato anterior", exc_info=True)
        try:
            self._dialogo_retorno_contato = DialogoRetorno(self, item, self._abrir_contato_do_alerta,
                                                           contato=True)
        except Exception:
            self._dialogo_retorno_contato = None
            self.toast.mostrar(f"{item[1]} — retornar contato: {item[2] or 'paciente'}", "aviso", 15000)
        self._bipar(BIPES)

    def _abrir_contato_do_alerta(self, contato_id) -> None:
        try:
            self.deiconify()
            self.lift()
            self.mostrar_pagina("contatos")
            self.atualizar_contatos(selecionar=contato_id)
        except Exception:
            log.debug("Falha ao abrir o paciente do alerta", exc_info=True)

    def _checar_urgentes(self, agora) -> None:
        """Urgente pendente além do tempo-limite: avisa (e lembra de novo a cada intervalo igual ao
        limite). Só com o recurso ligado; consulta o banco no máximo uma vez por minuto."""
        if not self.prefs.recurso(rec.ALERTA_URGENTE):
            return
        minuto = agora.strftime("%Y-%m-%d %H:%M")
        if self._urgentes_cache[0] != minuto:
            try:
                itens = self.db.listar(status=STATUS_PENDENTE, so_urgentes=True)
            except Exception:
                log.debug("Falha ao consultar urgentes pendentes", exc_info=True)
                itens = []
            self._urgentes_cache = (minuto, itens)
        else:
            return          # já verificado neste minuto
        devidos = rec.urgentes_para_avisar(self._urgentes_cache[1], agora,
                                           self.prefs.urgente_limite_horas, self._urgentes_avisados)
        if devidos:
            self._avisar_urgentes(devidos, agora)

    def _avisar_urgentes(self, registros, agora) -> None:
        anterior = self._dialogo_urgente
        if anterior is not None:
            try:
                anterior.destroy()
            except Exception:
                log.debug("Falha ao fechar o aviso de urgente anterior", exc_info=True)
        try:
            self._dialogo_urgente = DialogoUrgentes(self, registros, agora, self._abrir_do_alerta)
        except Exception:
            self._dialogo_urgente = None
            self.toast.mostrar(f"{len(registros)} solicitação(ões) urgente(s) pendente(s) além do "
                               f"limite de {self.prefs.urgente_limite_horas}h", "aviso", 15000)
        self._bipar(BIPES)

    def _avisar_retorno(self, item) -> None:
        anterior = self._dialogo_retorno
        if anterior is not None:
            try:
                anterior.destroy()
            except Exception:
                log.debug("Falha ao fechar o aviso de retorno anterior", exc_info=True)
        try:
            self._dialogo_retorno = DialogoRetorno(self, item, self._abrir_do_alerta)
        except Exception:
            self._dialogo_retorno = None
            self.toast.mostrar(f"{item[1]} — retorno agendado (solicitação nº {item[0]})",
                               "aviso", 15000)
        self._bipar(BIPES)

    def _abrir_do_alerta(self, registro_id) -> None:
        try:
            self.deiconify()
            self.lift()
            self.ver_detalhes(registro_id)
        except Exception:
            log.debug("Falha ao abrir a solicitação do alerta", exc_info=True)

    def _avisar_pausa(self, pausa) -> None:
        anterior = self._dialogo_pausa
        if anterior is not None:
            try:
                anterior.destroy()
            except Exception:
                log.warning("Falha ignorada em _avisar_pausa()", exc_info=True)
        try:
            self._dialogo_pausa = DialogoPausa(self, pausa)
        except Exception:
            self._dialogo_pausa = None
            self.toast.mostrar(f"{pausa.rotulo} — {pausa.titulo}", "aviso", 15000)
        self._bipar(BIPES)

    def _bipar(self, restantes: int) -> None:
        if restantes <= 0:
            return
        _tocar_sinal(self)
        self.after(INTERVALO_BIPES_MS, lambda: self._bipar(restantes - 1))

    # ==================================================================
    # Liga / desliga
    # ==================================================================
    def _icone_sino(self):
        return icone("bell" if self.prefs.alertas_pausa else "bell_off", T.NAV_TEXTO, 18)

    def _montar_botao_pausas(self, pai) -> None:
        """Botão de sino no canto do cartão do relógio (refeito junto com a barra lateral).

        A imagem vai no construtor, como nos demais botões de ícone da barra: um CTkButton
        criado sem imagem e com texto vazio não reserva espaço para ela, e o `configure`
        posterior deixava o botão vazio."""
        self._btn_pausas = ctk.CTkButton(
            pai, text="", width=34, height=30, image=self._icone_sino(),
            fg_color="transparent", border_width=1, border_color=T.NAV_LINHA,
            hover_color=T.NAVY_ATIVO, command=self.configurar_alertas_pausa)
        self._btn_pausas.place(relx=1.0, rely=0.5, anchor="e", x=-14)

    def _atualizar_botao_pausas(self) -> None:
        botao = getattr(self, "_btn_pausas", None)
        if botao is not None:
            botao.configure(image=self._icone_sino())

    def configurar_alertas_pausa(self) -> None:
        """Abre a janela com liga/desliga e os três horários."""
        aberto = self._dialogo_horarios
        if aberto is not None:
            try:
                if aberto.winfo_exists():
                    aberto.lift()
                    aberto.focus_force()
                    return
            except Exception:
                log.warning("Falha ignorada em configurar_alertas_pausa()", exc_info=True)
        inicio = inicializacao.ativo() if inicializacao.suportado() else None
        self._dialogo_horarios = DialogoHorariosPausa(
            self, self.prefs.alertas_pausa, self.prefs.horarios_pausa,
            self._aplicar_alertas_pausa, inicio, self.prefs.nomes_pausa)

    def _aplicar_alertas_pausa(self, ativo: bool, horarios: dict, inicio=None, nomes=None) -> None:
        self.prefs.alertas_pausa = ativo
        self.prefs.horarios_pausa = horarios
        if nomes is not None:
            self.prefs.nomes_pausa = nomes
        guardou = self.prefs.salvar()
        self._pausas = montar_pausas(self.prefs.horarios_pausa, self.prefs.nomes_pausa)
        self._atualizar_botao_pausas()
        if inicio is not None and inicio != inicializacao.ativo():
            try:
                (inicializacao.ativar if inicio else inicializacao.desativar)()
            except OSError as exc:
                self.toast.mostrar(f"Não foi possível alterar o início com o Windows: {exc}",
                                   "erro", 7000)
                return
        if not guardou:
            self.toast.mostrar("Alterado, mas não foi possível gravar em preferencias.json.",
                               "aviso", 6000)
        elif ativo:
            self.toast.mostrar("Alertas de pausa salvos: "
                               + "; ".join(f"{p.rotulo} {p.nome}" for p in self._pausas) + ".",
                               "sucesso", 5500)
        else:
            self.toast.mostrar("Horários salvos. Os alertas de pausa estão desativados.",
                               "aviso", 4500)

    def alternar_alertas_pausa(self) -> None:
        """Atalho Ctrl + L: liga/desliga sem abrir a janela."""
        self.prefs.alertas_pausa = not self.prefs.alertas_pausa
        self.prefs.salvar()
        self._atualizar_botao_pausas()
        if self.prefs.alertas_pausa:
            self.toast.mostrar("Alertas de pausa ativados ("
                               + ", ".join(p.rotulo for p in self._pausas) + ").", "sucesso", 3500)
        else:
            self.toast.mostrar("Alertas de pausa desativados.", "aviso", 3500)
