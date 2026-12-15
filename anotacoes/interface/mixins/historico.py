"""
historico.py
------------
Página "Histórico": tabela, filtros, ordenação, mudança de status, exclusão e janela de detalhes.
"""

import logging
from datetime import datetime

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.icons import icone
from anotacoes.interface.anexos import GaleriaImagens
from anotacoes.interface.widgets import (
    CaixaBusca,
    CartaoNumero,
    DialogoConfirmacao,
    ItemMenu,
    MenuPopup,
    SEPARADOR,
    Pilula,
    TabelaRegistros,
    alinhar_esquerda,
    centralizar,
    fonte,
    tornar_modal,
)
from anotacoes.nucleo import anexos as na
from anotacoes.nucleo.anexos import ORIGEM_SOLICITACAO
from anotacoes.nucleo.database import (
    DIAS_LIXEIRA,
    PRIORIDADE_URGENTE,
    STATUS_ATENDIDA,
    STATUS_PENDENTE,
    normalizar,
)
from anotacoes.nucleo.util import (
    cores_status,
    exibir_nome,
    formatar_data,
    formatar_lembrete,
    inicio_do_periodo,
    plural,
    rotulo_retorno,
    situacao_retorno,
)

from anotacoes.interface.constantes import (
    FILTROS_STATUS,
    PERIODOS,
)


from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.cpf import formatar_cpf

log = logging.getLogger(__name__)


class HistoricoMixin:
    """Página "Histórico": tabela, filtros, ordenação, mudança de status, exclusão e janela de detalhes."""

    # ==================================================================
    # Página 2 — Histórico
    # ==================================================================
    def _criar_pagina_historico(self, pai) -> ctk.CTkFrame:
        pagina = ctk.CTkFrame(pai, fg_color="transparent")
        self._cabecalho(
            pagina, "Histórico de registros",
            "Consulte, filtre, ordene, edite e exporte as solicitações registradas.",
        )

        # --- Indicadores ---------------------------------------------
        cartoes = ctk.CTkFrame(pagina, fg_color="transparent")
        cartoes.pack(fill="x", padx=34, pady=(0, 18))
        for i in range(4):
            cartoes.grid_columnconfigure(i, weight=1, uniform="cartao")
        self.cartao_total = CartaoNumero(cartoes, "Total de registros", T.TEAL, T.TEAL_CLARO, "list")
        self.cartao_pend = CartaoNumero(cartoes, "Pendentes", T.AMBAR, T.AMBAR_CLARO, "clock")
        self.cartao_aten = CartaoNumero(cartoes, "Atendidas", T.VERDE, T.VERDE_CLARO, "check")
        self.cartao_ret = CartaoNumero(cartoes, "Retornos a fazer", T.VERMELHO, T.VERMELHO_CLARO, "warning")
        self.cartao_total.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.cartao_pend.grid(row=0, column=1, sticky="ew", padx=8)
        self.cartao_aten.grid(row=0, column=2, sticky="ew", padx=8)
        self.cartao_ret.grid(row=0, column=3, sticky="ew", padx=(8, 0))

        # --- Cartão da tabela ----------------------------------------
        card = self._card(pagina)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 30))

        linha1 = ctk.CTkFrame(card, fg_color="transparent")
        linha1.pack(fill="x", padx=22, pady=(20, 12))
        self.busca = CaixaBusca(linha1, "Buscar por nome, contato ou descrição...",
                                self.atualizar_historico, largura=250)
        self.busca.pack(side="left")
        self.filtro_status = ctk.CTkSegmentedButton(
            linha1, values=list(FILTROS_STATUS), height=40, font=fonte(12, "bold"),
            selected_color=T.SEG_SELECIONADO, selected_hover_color=T.SEG_SELECIONADO,
            unselected_color=T.TEAL_CLARO, unselected_hover_color=T.TEAL_BORDA,
            text_color=T.TEXTO, fg_color=T.TEAL_CLARO,
            command=lambda _valor: self.atualizar_historico(),
        )
        self.filtro_status.set("Todos")
        self.filtro_status.pack(side="right")
        self.filtro_periodo = ctk.CTkOptionMenu(
            linha1, values=list(PERIODOS), width=140, height=40, font=fonte(13),
            dropdown_font=fonte(13), fg_color=T.TEAL_CLARO, text_color=T.TEXTO,
            button_color=T.TEAL, button_hover_color=T.TEAL_ESCURO,
            dropdown_fg_color=T.SUPERFICIE, dropdown_text_color=T.TEXTO,
            dropdown_hover_color=T.TEAL_CLARO,
            command=lambda _valor: self.atualizar_historico(),
        )
        self.filtro_periodo.set(PERIODOS[0])
        self.filtro_periodo.pack(side="right", padx=(0, 10))

        # Ações. Os botões da direita são empacotados primeiro: nunca ficam escondidos.
        # Larguras fixas (sem elas o CustomTkinter usa 140 px por botão).
        linha2 = ctk.CTkFrame(card, fg_color="transparent")
        linha2.pack(fill="x", padx=22, pady=(0, 14))
        ctk.CTkButton(
            linha2, text="Excluir", height=40, width=104, corner_radius=10,
            image=icone("trash", T.VERMELHO, 18), compound="left",
            font=fonte(13, "bold"), fg_color="transparent", text_color=T.VERMELHO,
            border_width=2, border_color=T.VERMELHO, hover_color=T.VERMELHO_CLARO,
            command=self.excluir_selecionados,
        ).pack(side="right")
        self.btn_exportar = ctk.CTkButton(
            linha2, text="Exportar", height=40, width=118, corner_radius=10,
            image=icone("download", T.TEAL, 18), compound="left",
            font=fonte(13, "bold"), fg_color="transparent", text_color=T.TEAL,
            border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
            command=self._abrir_menu_exportar,
        )
        self.btn_exportar.pack(side="right", padx=(0, 8))
        ctk.CTkButton(
            linha2, text="Atendida", height=40, width=118, corner_radius=10,
            image=icone("check", T.SOBRE_COR, 18), compound="left",
            font=fonte(13, "bold"), fg_color=T.VERDE, hover_color=T.VERDE_HOVER, text_color=T.SOBRE_COR,
            command=lambda: self.alterar_status(STATUS_ATENDIDA),
        ).pack(side="left")
        ctk.CTkButton(
            linha2, text="Pendente", height=40, width=118, corner_radius=10,
            image=icone("clock", T.SOBRE_COR, 18), compound="left",
            font=fonte(13, "bold"), fg_color=T.AMBAR, hover_color=T.AMBAR_HOVER, text_color=T.SOBRE_COR,
            command=lambda: self.alterar_status(STATUS_PENDENTE),
        ).pack(side="left", padx=(8, 0))
        ctk.CTkButton(
            linha2, text="Detalhes", height=40, width=118, corner_radius=10,
            image=icone("eye", T.TEAL, 18), compound="left",
            font=fonte(13, "bold"), fg_color="transparent", text_color=T.TEAL,
            border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
            command=self.ver_detalhes,
        ).pack(side="left", padx=(20, 0))
        ctk.CTkButton(
            linha2, text="Editar", height=40, width=100, corner_radius=10,
            image=icone("edit", T.TEAL, 18), compound="left",
            font=fonte(13, "bold"), fg_color="transparent", text_color=T.TEAL,
            border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
            command=self.editar_registro,
        ).pack(side="left", padx=(8, 0))

        # Rodapé preso à base do cartão: em janelas baixas, quem encolhe é a tabela.
        rodape = ctk.CTkFrame(card, fg_color="transparent")
        rodape.pack(side="bottom", fill="x", padx=24, pady=(0, 16))
        self.lbl_contagem = ctk.CTkLabel(
            rodape, text="", font=fonte(12, "bold"),
            text_color=T.TEXTO_SUAVE, anchor="w",
        )
        self.lbl_contagem.pack(side="left")
        ctk.CTkLabel(
            rodape,
            text="Duplo clique: detalhes  •  F2: editar  •  Delete: excluir  •  Clique no título: ordenar",
            font=fonte(12), text_color=T.TEXTO_SUAVE, anchor="e",
        ).pack(side="right")

        self.tabela = TabelaRegistros(
            card,
            [("urgente", "Urg.", 50, False), ("data_hora", "Data/Hora", 135, False),
             ("nome", "Nome", 160, False),
             ("contato", "Contato", 130, False), ("descricao", "Descrição", 220, True),
             ("retorno", "Retorno", 150, False), ("status", "Status", 95, False)],
            self._px,
            ao_selecionar=self._atualizar_rodape,
            ao_duplo_clique=lambda _iid: self.ver_detalhes(),
            ao_ordenar=self._ordenar_por,
        )
        self.tabela.pack(fill="both", expand=True, padx=22, pady=(0, 12))
        self._configurar_interacoes_tabela()
        self.tabela.definir_ordenacao(*self._ordem)
        return pagina

    def _configurar_interacoes_tabela(self) -> None:
        arvore = self.tabela.tree
        arvore.bind("<Return>", lambda _e: self.ver_detalhes())
        arvore.bind("<F2>", lambda _e: self.editar_registro())
        arvore.bind("<Delete>", lambda _e: self.excluir_selecionados())
        arvore.bind("<Button-3>", self._abrir_menu_contexto)

    def _itens_menu_contexto(self) -> list:
        """Opções do clique direito na tabela (montadas a cada abertura: seguem o tema)."""
        return [
            ItemMenu("Ver detalhes", self.ver_detalhes, "eye", "Enter"),
            ItemMenu("Editar", self.editar_registro, "edit", "F2"),
            ItemMenu("Marcar / tirar urgente", self.alternar_urgente, "warning", "Ctrl+U"),
            SEPARADOR,
            ItemMenu("Marcar como atendida",
                     lambda: self.alterar_status(STATUS_ATENDIDA), "check_circle"),
            ItemMenu("Marcar como pendente",
                     lambda: self.alterar_status(STATUS_PENDENTE), "clock"),
            SEPARADOR,
            ItemMenu("Excluir", self.excluir_selecionados, "trash", "Del", perigo=True),
        ]

    # --- Atualização da tabela e indicadores ---------------------------
    @staticmethod
    def _tag_registro(status: str, lembrete, urgente: bool = False) -> str:
        """Cor da linha: vermelha clara = retorno hoje/atrasado; laranja = urgente pendente
        (com o recurso ligado); senão, pelo status."""
        if situacao_retorno(lembrete, status) in ("hoje", "atrasado"):
            return "vencida"
        if urgente and status == STATUS_PENDENTE:
            return "urgente"
        return "atendida" if status == STATUS_ATENDIDA else "pendente"

    def _ordenar_por(self, coluna: str) -> None:
        """Clique no título: ordena; novo clique na mesma coluna inverte."""
        atual, decrescente = self._ordem
        if coluna == atual:
            decrescente = not decrescente
        else:
            decrescente = coluna in ("data_hora", "urgente")   # recentes / urgentes primeiro
        self._ordem = (coluna, decrescente)
        self.atualizar_historico()

    def _ordenar_registros(self, registros: list) -> list:
        coluna, decrescente = self._ordem
        if coluna == "retorno":   # sem retorno sempre no fim, em qualquer sentido
            horas = self._horas_retorno
            com = sorted((r for r in registros if r[6]),
                         key=lambda r: (r[6], horas.get(r[0], "24:00")), reverse=decrescente)
            return com + [r for r in registros if not r[6]]
        chaves = {
            "data_hora": lambda r: r[1], "urgente": lambda r: r[7] == PRIORIDADE_URGENTE,
            "nome": lambda r: normalizar(r[2]),
            "contato": lambda r: normalizar(r[3]),
            "descricao": lambda r: normalizar(r[4]), "status": lambda r: r[5],
        }
        ordenados = sorted(registros, key=chaves[coluna], reverse=decrescente)
        if coluna != "urgente" and self.prefs.recurso(rec.URGENTES_NO_TOPO):
            # recurso "Urgentes no topo": pendentes urgentes primeiro (ordem anterior mantida)
            def urgente_pendente(r):
                return r[7] == PRIORIDADE_URGENTE and r[5] == STATUS_PENDENTE
            ordenados = ([r for r in ordenados if urgente_pendente(r)]
                         + [r for r in ordenados if not urgente_pendente(r)])
        return ordenados

    def _filtros_atuais(self):
        """(texto, status, só retornos, data inicial, só urgentes) escolhidos na tela."""
        status, so_retornos, so_urgentes = FILTROS_STATUS[self.filtro_status.get()]
        return (self.busca.get(), status, so_retornos,
                inicio_do_periodo(self.filtro_periodo.get()), so_urgentes)

    def _descricao_filtro(self) -> str:
        texto, status, so_retornos, _desde, so_urgentes = self._filtros_atuais()
        partes = [self.filtro_periodo.get()]
        if so_retornos:
            partes.append("retornos de hoje ou atrasados")
        elif so_urgentes:
            partes.append("urgentes pendentes")
        elif status:
            partes.append(status.lower() + "s")
        if texto:
            partes.append(f"busca: “{texto}”")
        return "Filtro: " + ", ".join(partes)

    def atualizar_historico(self) -> None:
        if not hasattr(self, "tabela"):
            return  # interface ainda em construção

        texto, status, so_retornos, desde, so_urgentes = self._filtros_atuais()
        self._horas_retorno = self.db.horas_de_retorno()
        registros = self._ordenar_registros(
            self.db.listar(texto, status, desde=desde, so_retornos=so_retornos,
                           so_urgentes=so_urgentes))
        self._registros_exibidos = registros
        destacar_urgentes = self.prefs.recurso(rec.URGENTES_NO_TOPO)

        self.tabela.preencher([
            (str(rid), ("URG" if prio == PRIORIDADE_URGENTE else "",
                        formatar_data(data_hora), exibir_nome(nome), contato,
                        " ".join(descricao.split()), rotulo_retorno(lemb, st, hora=self._horas_retorno.get(rid)),
                        st),
             self._tag_registro(st, lemb, destacar_urgentes and prio == PRIORIDADE_URGENTE))
            for rid, data_hora, nome, contato, descricao, st, lemb, prio in registros
        ])
        self.tabela.definir_ordenacao(*self._ordem)

        self._total_exibido = len(registros)
        filtrando = texto or status or so_retornos or desde or so_urgentes
        if registros:
            self.tabela.esconder_vazio()
        elif filtrando:
            self.tabela.mostrar_vazio("Nenhum registro encontrado",
                                      "Tente outra busca, filtro ou período.")
        else:
            self.tabela.mostrar_vazio("Nenhuma solicitação registrada ainda",
                                      "Use “Novo registro” no menu para criar a primeira.")

        contagem = self.db.contar_por_status()
        pend, aten = contagem[STATUS_PENDENTE], contagem[STATUS_ATENDIDA]
        self.cartao_total.definir(pend + aten)
        self.cartao_pend.definir(pend)
        self.cartao_aten.definir(aten)
        self.cartao_ret.definir(self.db.contar_retornos())
        self._atualizar_rodape()

    def _abrir_menu_exportar(self) -> None:
        itens = [
            ItemMenu("Exportar para Excel (CSV)", self.exportar_csv, "download", "Ctrl+E"),
            ItemMenu("Imprimir lista", self.imprimir_lista, "clipboard", "Ctrl+P"),
        ]
        # abre logo abaixo do botão, com a borda direita alinhada à dele
        x = self.btn_exportar.winfo_rootx() + self.btn_exportar.winfo_width()
        y = self.btn_exportar.winfo_rooty() + self.btn_exportar.winfo_height() + 4
        MenuPopup.abrir(self, x, y, itens, largura=250, ancora="dir")

    def _atualizar_rodape(self) -> None:
        texto = plural(self._total_exibido, "registro exibido", "registros exibidos")
        selecionados = len(self.tabela.selecionados())
        if selecionados:
            texto += f"   •   {plural(selecionados, 'selecionado', 'selecionados')}"
        self.lbl_contagem.configure(text=texto)

    def atualizar_tudo(self) -> None:
        self.atualizar_historico()
        self.atualizar_lateral()
        self.atualizar_lixeira()
        self.atualizar_resumo()
        self.atualizar_painel_local()
        self.atualizar_contatos()

    # --- Ações sobre registros ------------------------------------------
    def _ids_selecionados(self) -> list:
        return [int(i) for i in self.tabela.selecionados()]

    def alternar_urgente(self) -> None:
        """Marca como urgente (ou tira a urgência) das pendentes selecionadas, com um clique ou
        Ctrl + U. Se todas as selecionadas já são urgentes, tira; senão, marca."""
        ids = self._ids_selecionados()
        if not ids:
            self.toast.mostrar("Selecione ao menos um registro na tabela.", "aviso")
            return
        regs = [r for r in (self.db.obter(i) for i in ids) if r]
        pendentes = [r for r in regs if r[5] == STATUS_PENDENTE]
        if not pendentes:
            self.toast.mostrar("Só solicitações pendentes podem ser marcadas como urgentes.", "aviso")
            return
        tirar = all(r[7] == PRIORIDADE_URGENTE for r in pendentes)
        novo = "Normal" if tirar else PRIORIDADE_URGENTE
        try:
            mudou = self.db.definir_prioridade([r[0] for r in pendentes], novo)
        except Exception:
            log.warning("Falha ao mudar a urgência", exc_info=True)
            self.toast.mostrar("Não foi possível mudar a urgência.", "erro")
            return
        self._atualizar_apos_urgencia()
        self.toast.mostrar(
            (f"{plural(mudou, 'solicitação deixou', 'solicitações deixaram')} de ser urgente."
             if tirar else
             f"{plural(mudou, 'solicitação marcada', 'solicitações marcadas')} como urgente."),
            "sucesso")

    def _atualizar_apos_urgencia(self) -> None:
        for atualizar in ("atualizar_historico", "atualizar_resumo", "atualizar_painel_local",
                           "atualizar_lateral"):
            try:
                getattr(self, atualizar)()
            except Exception:
                log.debug("Falha ao atualizar a tela após mudar a urgência", exc_info=True)

    def _definir_status(self, ids: list, novo_status: str) -> None:
        atendida = novo_status == STATUS_ATENDIDA
        # só o que realmente muda de status (e ainda existe)
        anteriores = {}
        for rid in ids:
            antigo = self.db.obter(rid)
            if antigo and antigo[5] != novo_status:
                anteriores[rid] = antigo[5]
        if not anteriores:
            self.toast.mostrar(
                "Esse registro já está " + ("atendido." if atendida else "pendente.")
                if len(ids) == 1 else
                "Os registros selecionados já estão " + ("atendidos." if atendida else "pendentes."),
                "aviso")
            return
        alvos = list(anteriores)
        anonimiza = atendida and self.db.anonimizar
        if anonimiza:
            if not self._confirmar_anonimizacao(len(alvos)):
                return
        elif self._algum_anonimizado(alvos) and not self._confirmar_reabertura(len(alvos)):
            return

        if anonimiza:
            # Anonimizar não tem volta: nada de Ctrl + Z que "restaure" o paciente, e o que
            # a pilha de desfazer guarda na memória sobre esses registros é esquecido.
            self.esquecer_desfazer(alvos)
        else:
            self.registrar_desfazer(
                "status", anteriores,
                "mudança de status" if len(anteriores) == 1 else "mudança de status em lote")
        try:
            self.db.atualizar_status_varios(alvos, novo_status)
        except Exception as exc:
            log.error("Falha ao alterar o status", exc_info=True)
            self.toast.mostrar(f"Não foi possível alterar o status: {exc}", "erro", 6000)
            self.atualizar_tudo()
            return
        self.atualizar_tudo()
        if anonimiza:
            texto = (f"{plural(len(alvos), 'registro atendido', 'registros atendidos')} e "
                     f"anonimizado{'s' if len(alvos) > 1 else ''} (LGPD).")
        elif atendida:
            texto = f"{plural(len(alvos), 'registro atendido', 'registros atendidos')}."
        elif len(alvos) == 1:
            texto = "Registro marcado como pendente."
        else:
            texto = f"{len(alvos)} registros marcados como pendentes."
        self.toast.mostrar(texto, "sucesso" if atendida else "aviso", 5000 if atendida else 3500)

    def _algum_anonimizado(self, ids) -> bool:
        for rid in ids:
            detalhe = self.db.obter_detalhado(rid)
            if detalhe and detalhe.get("anonimizado_em"):
                return True
        return False

    def _confirmar_anonimizacao(self, quantidade: int) -> bool:
        """Aviso antes de marcar como Atendida: a anonimização (LGPD) é definitiva."""
        return DialogoConfirmacao.perguntar(
            self, "Marcar como atendida?",
            plural(quantidade, "solicitação selecionada", "solicitações selecionadas"),
            "Por segurança (LGPD), nome, contato, dados pessoais da descrição e imagens anexadas "
            "serão apagados de forma definitiva, inclusive dos backups. Isso não pode ser desfeito.",
            "Atender e anonimizar",
            nome_icone="check_circle", cor=T.VERDE, cor_hover=T.VERDE_HOVER,
            cor_clara=T.VERDE_CLARO)

    def _confirmar_reabertura(self, quantidade: int) -> bool:
        return DialogoConfirmacao.perguntar(
            self, "Reabrir como pendente?",
            plural(quantidade, "registro anonimizado", "registros anonimizados"),
            "Nome e contato já foram apagados e não voltam. O registro fica pendente como "
            "“Paciente anonimizado”: use Editar para informar os dados de novo.",
            "Reabrir", nome_icone="clock", cor=T.AMBAR, cor_hover=T.AMBAR_HOVER,
            cor_clara=T.AMBAR_CLARO)

    def alterar_status(self, novo_status: str) -> None:
        ids = self._ids_selecionados()
        if not ids:
            self.toast.mostrar("Selecione ao menos um registro na tabela.", "aviso")
            return
        self._definir_status(ids, novo_status)

    def excluir_selecionados(self) -> None:
        """Move os registros selecionados para a lixeira (após confirmação)."""
        ids = self._ids_selecionados()
        if not ids:
            self.toast.mostrar("Selecione ao menos um registro para excluir.", "aviso")
            return

        if len(ids) == 1:
            reg = self.db.obter(ids[0])
            destaque = reg[2] if reg else "Registro selecionado"
            titulo = "Excluir solicitação?"
        else:
            destaque = f"{len(ids)} solicitações selecionadas"
            titulo = "Excluir solicitações?"

        confirmou = DialogoConfirmacao.perguntar(
            self, titulo, destaque,
            f"Os registros vão para a Lixeira e podem ser restaurados em até "
            f"{DIAS_LIXEIRA} dias.",
            "Excluir",
            nome_icone="trash", cor=T.AMBAR, cor_hover=T.AMBAR_HOVER,
            cor_clara=T.AMBAR_CLARO,
        )
        if not confirmou:
            return

        try:
            movidos = self.db.excluir_varios(ids)
        except Exception as exc:
            self.toast.mostrar(f"Não foi possível excluir: {exc}", "erro", 6000)
            return

        self.registrar_desfazer("excluir", ids, "exclusão")
        self.atualizar_tudo()
        self.toast.mostrar(
            f"{plural(movidos, 'registro movido', 'registros movidos')} para a lixeira. "
            "Ctrl + Z desfaz.", "aviso", 5000)

    def _abrir_menu_contexto(self, evento) -> None:
        arvore = self.tabela.tree
        iid = arvore.identify_row(evento.y)
        if not iid:
            return
        if iid not in arvore.selection():
            arvore.selection_set(iid)
        total = len(arvore.selection())
        MenuPopup.abrir(
            self, evento.x_root, evento.y_root, self._itens_menu_contexto(),
            titulo=plural(total, "registro selecionado", "registros selecionados"))

    @staticmethod
    def _texto_retorno(reg: dict) -> str:
        if not reg["lembrete"]:
            return "Não marcado"
        data = formatar_lembrete(reg["lembrete"])
        if reg.get("lembrete_hora"):
            data += f" às {reg['lembrete_hora']}"
        situacao = situacao_retorno(reg["lembrete"], reg["status"])
        if situacao == "atrasado":
            return f"{data} (atrasado)"
        return f"{data} (hoje)" if situacao == "hoje" else data

    # --- Janela de detalhes ---------------------------------------------
    def ver_detalhes(self, registro_id=None) -> None:
        ids = [registro_id] if registro_id else self._ids_selecionados()
        if not ids:
            self.toast.mostrar("Selecione um registro para ver os detalhes.", "aviso")
            return
        reg = self.db.obter_detalhado(ids[0])
        if not reg:
            return
        rid, status = reg["id"], reg["status"]

        janela = ctk.CTkToplevel(self, fg_color=T.FUNDO)
        janela.title(f"Solicitação nº {rid}")
        janela.resizable(False, False)
        imagens = []
        for aid, *_ in self.db.listar_anexos(ORIGEM_SOLICITACAO, rid):
            achado = self.db.obter_anexo(aid)
            if achado:
                imagens.append(na.Imagem(achado[0], achado[1], 0, 0, achado[2]))
        linhas_img = -(-len(imagens) // GaleriaImagens.COLUNAS)
        centralizar(janela, self, 640, 600 + (60 + 72 * linhas_img if imagens else 0))

        banda = ctk.CTkFrame(janela, fg_color=T.NAVY, corner_radius=0)
        banda.pack(fill="x")
        interno = ctk.CTkFrame(banda, fg_color="transparent")
        interno.pack(fill="x", padx=28, pady=(22, 20))
        fundo, cor_texto = cores_status(status)
        Pilula(interno, status, fundo, cor_texto).pack(side="right", anchor="n")
        if reg["prioridade"] == PRIORIDADE_URGENTE:
            texto_urgente = "Urgente"
            if reg["status"] == STATUS_PENDENTE and self.prefs.recurso(rec.TEMPO_URGENTE):
                tempo = rec.tempo_decorrido(reg["data_hora"], datetime.now())
                if tempo is not None:
                    texto_urgente = f"Urgente há {rec.rotulo_tempo(tempo)}"
            Pilula(interno, texto_urgente, T.VERMELHO_CLARO, T.VERMELHO).pack(
                side="right", anchor="n", padx=(0, 8))
        alinhar_esquerda(ctk.CTkLabel(
            interno, text=exibir_nome(reg["nome"]), font=fonte(22, "bold"), text_color=T.BRANCO,
            anchor="w", wraplength=440,
        )).pack(side="left", anchor="w")
        ctk.CTkFrame(janela, fg_color=T.TEAL_ACENTO, height=4, corner_radius=0).pack(fill="x")

        # Botões presos à base: em telas baixas quem encolhe é a descrição.
        botoes = ctk.CTkFrame(janela, fg_color="transparent")
        botoes.pack(side="bottom", fill="x", padx=28, pady=(0, 24))

        meta = ctk.CTkFrame(janela, fg_color="transparent")
        meta.pack(fill="x", padx=28, pady=(20, 4))
        for i in range(3):
            meta.grid_columnconfigure(i, weight=1, uniform="meta")
        for coluna, (titulo, valor) in enumerate((
            ("DATA E HORA", formatar_data(reg["data_hora"])),
            ("CONTATO", reg["contato"] or "Não informado"),
            ("RETORNO", self._texto_retorno(reg)),
        )):
            bloco = ctk.CTkFrame(meta, fg_color="transparent")
            bloco.grid(row=0, column=coluna, sticky="w")
            ctk.CTkLabel(bloco, text=titulo, font=fonte(11, "bold"),
                         text_color=T.TEXTO_SUAVE, anchor="w").pack(anchor="w")
            alinhar_esquerda(ctk.CTkLabel(
                bloco, text=valor, font=fonte(14, "bold"), text_color=T.TEXTO,
                anchor="w", wraplength=170,
            )).pack(anchor="w")

        if reg.get("cpf"):
            bloco = ctk.CTkFrame(meta, fg_color="transparent")
            bloco.grid(row=1, column=0, sticky="w", pady=(10, 0))
            ctk.CTkLabel(bloco, text="CPF", font=fonte(11, "bold"),
                         text_color=T.TEXTO_SUAVE, anchor="w").pack(anchor="w")
            ctk.CTkLabel(bloco, text=formatar_cpf(reg["cpf"]), font=fonte(14, "bold"),
                         text_color=T.TEXTO, anchor="w").pack(anchor="w")

        if imagens:     # logo acima dos botões; em telas baixas quem encolhe é a descrição
            GaleriaImagens(janela, janela, imagens).pack(
                side="bottom", fill="x", padx=28, pady=(0, 12))

        titulo_desc = ctk.CTkFrame(janela, fg_color="transparent")
        titulo_desc.pack(fill="x", padx=28, pady=(16, 6))
        ctk.CTkLabel(
            titulo_desc, text="ANOTAÇÕES COPIÁVEIS", font=fonte(11, "bold"),
            text_color=T.TEXTO_SUAVE, anchor="w",
        ).pack(side="left")
        if reg.get("anonimizado_em"):
            ctk.CTkLabel(
                titulo_desc, text=f"Anonimizado em {formatar_data(reg['anonimizado_em'])} (LGPD)",
                font=fonte(12), text_color=T.TEXTO_SUAVE, anchor="e",
            ).pack(side="right")
        elif reg["editado_em"]:
            ctk.CTkLabel(
                titulo_desc, text=f"Editado em {formatar_data(reg['editado_em'])}",
                font=fonte(12), text_color=T.TEXTO_SUAVE, anchor="e",
            ).pack(side="right")

        caixa = ctk.CTkTextbox(
            janela, font=fonte(15), fg_color=T.SUPERFICIE, text_color=T.TEXTO,
            border_width=1, border_color=T.BORDA, corner_radius=10, wrap="word",
        )
        caixa.pack(fill="both", expand=True, padx=28, pady=(0, 16))
        caixa.insert("1.0", reg["descricao"])
        caixa.configure(state="disabled")

        novo = STATUS_PENDENTE if status == STATUS_ATENDIDA else STATUS_ATENDIDA
        ctk.CTkButton(
            botoes, height=42, corner_radius=10, font=fonte(14, "bold"),
            text="Marcar como pendente" if novo == STATUS_PENDENTE else "Marcar como atendida",
            image=icone("clock" if novo == STATUS_PENDENTE else "check", T.SOBRE_COR, 18),
            compound="left",
            fg_color=T.AMBAR if novo == STATUS_PENDENTE else T.VERDE, text_color=T.SOBRE_COR,
            hover_color=T.AMBAR_HOVER if novo == STATUS_PENDENTE else T.VERDE_HOVER,
            command=lambda: (janela.destroy(), self._definir_status([rid], novo)),
        ).pack(side="left")
        if status != STATUS_ATENDIDA:       # atendido = anonimizado: não se edita
            ctk.CTkButton(
                botoes, text="Editar", height=42, width=110, corner_radius=10,
                image=icone("edit", T.TEAL, 18), compound="left",
                font=fonte(14, "bold"), fg_color="transparent", text_color=T.TEAL,
                border_width=2, border_color=T.TEAL, hover_color=T.TEAL_CLARO,
                command=lambda: (janela.destroy(), self.editar_registro(rid)),
            ).pack(side="left", padx=(10, 0))
        ctk.CTkButton(
            botoes, text="Fechar", width=110, height=42, corner_radius=10,
            font=fonte(14, "bold"), fg_color="transparent", text_color=T.TEXTO,
            border_width=2, border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
            command=janela.destroy,
        ).pack(side="right")

        tornar_modal(janela, self)
