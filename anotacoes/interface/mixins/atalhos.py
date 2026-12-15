"""
atalhos.py
----------
Atalhos de teclado, "Desfazer" (Ctrl+Z) e "Refazer" (Ctrl+Y).

Fora dos campos de texto, Ctrl+Z desfaz as últimas ações do programa (mudar status, excluir e
editar) e Ctrl+Y as refaz. Dentro de um campo, os dois agem sobre a digitação daquele campo
(`HistoricoDeCampos`); Ctrl+A seleciona todo o texto do campo (no Windows o Tk não faz isso).
Não desfaz: criar registro (basta excluí-lo) e apagar definitivamente.
"""

import logging
import tkinter as tk

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.widgets import centralizar, fonte, tornar_modal

from anotacoes.nucleo.historico_campos import HistoricoDeCampos

log = logging.getLogger(__name__)

LIMITE_DESFAZER = 20

ATALHOS = (
    ("Ctrl + N", "Novo registro"),
    ("Ctrl + S", "Salvar o registro do formulário"),
    ("Ctrl + F", "Buscar no histórico"),
    ("Ctrl + E", "Exportar a lista para Excel (CSV)"),
    ("Ctrl + P", "Imprimir a lista"),
    ("Ctrl + Z", "Desfazer (num campo: a digitação; fora: status, exclusão ou edição)"),
    ("Ctrl + Y", "Refazer o que foi desfeito"),
    ("Ctrl + A", "Selecionar todo o texto do campo"),
    ("Ctrl + U", "Marcar ou tirar a urgência das solicitações selecionadas (Histórico)"),
    ("Ctrl + T", "Alternar entre tema claro e escuro"),
    ("Ctrl + L", "Ligar ou desligar os alertas de pausa"),
    ("Ctrl + B", "Bloquear o programa (quando há PIN)"),
    ("Ctrl + ,", "Abrir as Configurações"),
    ("F2", "Editar o registro selecionado"),
    ("Enter / duplo clique", "Abrir os detalhes do registro"),
    ("Delete", "Excluir (enviar para a lixeira)"),
    ("F1", "Mostrar esta lista"),
)


class AtalhosMixin:
    """Requer: self.mostrar_pagina, self.ent_contato, self.busca, self.toast, self.db,
    self.atualizar_tudo, self.exportar_csv, self.imprimir_lista, self.alternar_tema,
    self.alternar_alertas_pausa, self.esta_bloqueado, self.bloquear."""

    def _iniciar_atalhos(self) -> None:
        self._pilha_desfazer = []
        self._pilha_refazer = []
        self._historico_campos = HistoricoDeCampos()
        self._atalhos_de_campo()
        for tecla, acao in (
            ("n", self._atalho_novo), ("f", self._atalho_buscar),
            ("e", self._atalho_exportar), ("p", self._atalho_imprimir),
            ("z", self._atalho_desfazer), ("y", self._atalho_refazer),
            ("u", self._atalho_urgente),
            ("t", lambda: self.alternar_tema()),
            ("l", lambda: self.alternar_alertas_pausa()),
            ("b", lambda: self.bloquear()),
            ("comma", lambda: self.mostrar_pagina("config")),
            ("s", self._atalho_salvar),
        ):
            # Letras valem com e sem Caps Lock; nomes de tecla ("comma") só em minúsculas:
            # o Tk rejeita "COMMA" e o programa nem abria.
            for variante in ((tecla, tecla.upper()) if len(tecla) == 1 else (tecla,)):
                self.bind(f"<Control-{variante}>", lambda _e, a=acao: (self._atalho(a), "break")[1])
        self.bind("<F1>", lambda _e: self._atalho(self.mostrar_atalhos))

    def _atalho(self, acao) -> None:
        """Executa um atalho, exceto com o programa bloqueado (nada de exportar ou abrir
        telas por trás da tela de PIN)."""
        if not self.esta_bloqueado():
            acao()

    # --- Navegação por teclado -------------------------------------------
    def _atalho_novo(self) -> None:
        self.mostrar_pagina("novo")
        self.ent_contato.focus_set()

    def _atalho_buscar(self) -> None:
        self.mostrar_pagina("historico")
        self.busca.entry.focus_set()

    def _atalho_exportar(self) -> None:
        self.mostrar_pagina("historico")
        self.exportar_csv()

    def _atalho_urgente(self) -> None:
        # Num campo de texto não faz nada (Ctrl+U não é usado para editar); no Histórico alterna.
        if self.paginas.get("historico") is not None and self.paginas["historico"].winfo_ismapped():
            self.alternar_urgente()

    def _atalho_imprimir(self) -> None:
        self.mostrar_pagina("historico")
        self.imprimir_lista()

    def _atalho_desfazer(self) -> None:
        # Dentro de um campo de texto, Ctrl+Z desfaz a digitação (veja _atalhos_de_campo).
        foco = self.focus_get()
        if isinstance(foco, (tk.Entry, tk.Text)):
            return
        self.desfazer()

    def _atalho_refazer(self) -> None:
        foco = self.focus_get()
        if isinstance(foco, (tk.Entry, tk.Text)):
            return
        self.refazer()

    @staticmethod
    def _zerar_desfazer_texto(caixa) -> None:
        """Depois de preencher/limpar uma caixa de texto por código, Ctrl+Z não deve 'desfazer' isso."""
        try:
            caixa.edit_reset()
        except Exception:
            log.debug("edit_reset indisponível", exc_info=True)

    def _atalhos_de_campo(self) -> None:
        """Ctrl+A, Ctrl+Z e Ctrl+Y dentro de qualquer campo (Entry e Text) do programa, janelas
        extras incluídas: ligados à CLASSE do widget, valem em todos."""
        h = self._historico_campos

        def selecionar_tudo_entry(e):
            try:
                e.widget.select_range(0, "end")
                e.widget.icursor("end")
            except Exception:
                return None
            return "break"

        def selecionar_tudo_texto(e):
            try:
                e.widget.tag_add("sel", "1.0", "end-1c")
                e.widget.mark_set("insert", "end-1c")
            except Exception:
                return None
            return "break"

        def registrar(e):
            try:
                h.registrar(e.widget)
            except Exception:
                log.debug("Histórico do campo ignorado", exc_info=True)

        def mover(passo):
            def acao(e):
                try:
                    h.mover(e.widget, passo)
                except Exception:
                    log.debug("Desfazer no campo ignorado", exc_info=True)
                return "break"
            return acao

        for letra in ("a", "A"):
            self.bind_class("Entry", f"<Control-{letra}>", selecionar_tudo_entry)
            self.bind_class("Text", f"<Control-{letra}>", selecionar_tudo_texto)
        for letra in ("z", "Z"):
            self.bind_class("Entry", f"<Control-{letra}>", mover(-1))
        for letra in ("y", "Y"):
            self.bind_class("Entry", f"<Control-{letra}>", mover(+1))
        for evento in ("<KeyRelease>", "<<Paste>>", "<<Cut>>", "<ButtonRelease-1>"):
            self.bind_class("Entry", evento, registrar, add="+")

    # --- Desfazer ---------------------------------------------------------
    def registrar_desfazer(self, tipo: str, dados, descricao: str) -> None:
        self._pilha_desfazer.append((tipo, dados, descricao))
        del self._pilha_desfazer[:-LIMITE_DESFAZER]
        self._pilha_refazer.clear()                 # ação nova: o "refazer" antigo perde o sentido

    def esquecer_desfazer(self, ids) -> None:
        """Tira das pilhas de desfazer/refazer tudo o que se refere a estes registros. Usado
        quando eles são anonimizados (LGPD): as pilhas guardam nome, contato e CPF antigos na
        memória, e desfazer/refazer traria o paciente de volta."""
        ids = set(int(i) for i in ids)
        for pilha in (self._pilha_desfazer, self._pilha_refazer):
            restante = []
            for tipo, dados, descricao in pilha:
                if tipo == "edicao" and dados.get("id") in ids:
                    continue
                if tipo == "status":
                    dados = {rid: st for rid, st in dados.items() if rid not in ids}
                    if not dados:
                        continue
                if tipo in ("excluir", "excluir_de_novo"):
                    dados = [rid for rid in dados if int(rid) not in ids]
                    if not dados:
                        continue
                restante.append((tipo, dados, descricao))
            pilha[:] = restante

    def _estado_atual_para(self, tipo: str, dados):
        """O inverso de uma ação, lido ANTES de aplicá-la (para poder refazê-la/desfazê-la)."""
        if tipo == "status":
            return {rid: (self.db.obter_detalhado(rid) or {}).get("status")
                    for rid in dados if self.db.obter_detalhado(rid)}
        if tipo == "edicao":
            atual = self.db.obter_detalhado(dados["id"])
            if not atual:
                return None
            return {"id": atual["id"], "nome": atual["nome"], "contato": atual["contato"] or "",
                    "descricao": atual["descricao"], "lembrete": atual["lembrete"],
                    "lembrete_hora": atual.get("lembrete_hora"), "cpf": atual.get("cpf"),
                    "prioridade": atual["prioridade"]}
        return list(dados)                          # excluir / excluir_de_novo: só os ids

    def _aplicar_acao(self, tipo: str, dados) -> None:
        if tipo == "status":
            for rid, status in dados.items():
                self.db.atualizar_status(rid, status)
        elif tipo == "excluir":                     # desfazer uma exclusão = restaurar
            self.db.restaurar(dados)
        elif tipo == "excluir_de_novo":             # refazer a exclusão = enviar à lixeira
            self.db.excluir_varios(dados)
        elif tipo == "edicao":
            self.db.atualizar(
                dados["id"], dados["nome"], dados["contato"], dados["descricao"],
                dados["lembrete"], dados["prioridade"],
                lembrete_hora=dados.get("lembrete_hora"), cpf=dados.get("cpf"))

    def _percorrer(self, origem: list, destino: list, verbo: str) -> bool:
        if not origem:
            self.toast.mostrar(f"Não há nada para {verbo}.", "aviso")
            return False
        tipo, dados, descricao = origem.pop()
        inverso_tipo = {"excluir": "excluir_de_novo", "excluir_de_novo": "excluir"}.get(tipo, tipo)
        try:
            inverso = self._estado_atual_para(tipo, dados)
            self._aplicar_acao(tipo, dados)
        except Exception as exc:
            self.toast.mostrar(f"Não foi possível {verbo}: {exc}", "erro", 6000)
            return False
        if inverso:
            destino.append((inverso_tipo, inverso, descricao))
            del destino[:-LIMITE_DESFAZER]
        if tipo == "status" and self.db.anonimizar:
            # voltar a "Atendida" anonimiza de novo: nada disso pode ficar na memória
            self.esquecer_desfazer([rid for rid, st in dados.items() if st == "Atendida"])
        self.atualizar_tudo()
        self.toast.mostrar(f"{'Desfeito' if verbo == 'desfazer' else 'Refeito'}: {descricao}.", "info")
        return True

    def desfazer(self) -> bool:
        return self._percorrer(self._pilha_desfazer, self._pilha_refazer, "desfazer")

    def refazer(self) -> bool:
        return self._percorrer(self._pilha_refazer, self._pilha_desfazer, "refazer")

    # --- Janela de ajuda ----------------------------------------------------
    def mostrar_atalhos(self) -> None:
        janela = ctk.CTkToplevel(self, fg_color=T.CARD)
        janela.title("Atalhos de teclado")
        janela.resizable(False, False)
        centralizar(janela, self, 560, 120 + 36 * len(ATALHOS))
        ctk.CTkLabel(janela, text="Atalhos de teclado", font=fonte(20, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w", padx=28, pady=(24, 12))
        grade = ctk.CTkFrame(janela, fg_color="transparent")
        grade.pack(fill="x", padx=28)
        for linha, (tecla, texto) in enumerate(ATALHOS):
            ctk.CTkLabel(grade, text=tecla, font=fonte(13, "bold"), text_color=T.TEAL,
                         anchor="w", width=170).grid(row=linha, column=0, sticky="w", pady=4)
            ctk.CTkLabel(grade, text=texto, font=fonte(14), text_color=T.TEXTO,
                         anchor="w").grid(row=linha, column=1, sticky="w", pady=4)
        botoes = ctk.CTkFrame(janela, fg_color="transparent")
        botoes.pack(side="bottom", fill="x", padx=28, pady=(0, 20))
        ctk.CTkButton(
            botoes, text="Fechar", width=110, height=40, corner_radius=10,
            font=fonte(14, "bold"), fg_color="transparent", text_color=T.TEXTO,
            border_width=2, border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
            command=janela.destroy,
        ).pack(side="right")
        tornar_modal(janela, self)
