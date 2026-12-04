"""
painel.py
---------
Página "Painel" (painel de controle): os NÚMEROS deste computador (cartões, % atendidas e
gráfico dos últimos 14 dias). Só contagens: nenhum nome, contato ou descrição aparece aqui.

Os dados ficam somente neste computador (não há nuvem nem contas de usuários).
"""

import logging
from datetime import datetime

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.widgets import CartaoNumero, Pilula, fonte

log = logging.getLogger(__name__)

DIAS_GRAFICO = 14
ALTURA_BARRAS = 110


class PainelMixin:
    """Requer: self.db, self._card, self._cabecalho, self._px."""

    # ==================================================================
    # Página
    # ==================================================================
    def _criar_pagina_painel(self, pai) -> ctk.CTkFrame:
        pagina = ctk.CTkFrame(pai, fg_color="transparent")
        self._cabecalho(pagina, "Painel de controle",
                        "Seus números, calculados neste computador.")
        card = self._card(pagina)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 30))

        topo = ctk.CTkFrame(card, fg_color="transparent")
        topo.pack(fill="x", padx=24, pady=(20, 6))
        self.pil_painel_papel = Pilula(topo, "Somente neste computador", T.TEAL_CLARO, T.TEXTO, 12)
        self.pil_painel_papel.pack(side="right")

        self._aba_meu = ctk.CTkFrame(card, fg_color="transparent")
        self._montar_aba_meu(self._aba_meu)
        self._aba_meu.pack(fill="both", expand=True, padx=24, pady=(6, 18))
        return pagina

    def abrir_painel(self) -> None:
        """Chamado ao abrir a página: recalcula os números."""
        self.atualizar_painel_local()

    # ==================================================================
    # Aba "Meu painel" (local)
    # ==================================================================
    def _montar_aba_meu(self, aba) -> None:
        self.lbl_painel_origem = ctk.CTkLabel(
            aba, text="Estes números são calculados neste computador e mostram apenas "
                      "contagens, nunca o texto dos atendimentos.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=780)
        self.lbl_painel_origem.pack(anchor="w", pady=(0, 10))

        grade = ctk.CTkFrame(aba, fg_color="transparent")
        grade.pack(fill="x")
        for i in range(3):
            grade.grid_columnconfigure(i, weight=1, uniform="painel")
        especificacoes = (
            ("total", "Registros", T.TEAL, T.TEAL_CLARO, "list"),
            ("pendentes", "Pendentes", T.AMBAR, T.AMBAR_CLARO, "clock"),
            ("atendidas", "Atendidas", T.VERDE, T.VERDE_CLARO, "check_circle"),
            ("urgentes", "Urgentes pendentes", T.VERMELHO, T.VERMELHO_CLARO, "warning"),
            ("retornos", "Retornos a fazer", T.AMBAR, T.AMBAR_CLARO, "bell"),
            ("hoje", "Registrados hoje", T.TEAL, T.TEAL_CLARO, "plus"),
        )
        self._painel_cartoes = {}
        for i, (chave, titulo, cor, tinte, nome_icone) in enumerate(especificacoes):
            cartao = CartaoNumero(grade, titulo, cor, tinte, nome_icone)
            cartao.grid(row=i // 3, column=i % 3, sticky="ew",
                        padx=(0 if i % 3 == 0 else 6, 0 if i % 3 == 2 else 6),
                        pady=(0 if i < 3 else 10, 0))
            self._painel_cartoes[chave] = cartao

        prog = ctk.CTkFrame(aba, fg_color="transparent")
        prog.pack(fill="x", pady=(16, 0))
        self.lbl_painel_prog = ctk.CTkLabel(prog, text="", font=fonte(13, "bold"),
                                            text_color=T.TEXTO, anchor="w")
        self.lbl_painel_prog.pack(anchor="w")
        self.barra_painel = ctk.CTkProgressBar(prog, height=12, corner_radius=6,
                                               fg_color=T.BORDA, progress_color=T.VERDE)
        self.barra_painel.pack(fill="x", pady=(6, 0))
        self.barra_painel.set(0)

        ctk.CTkLabel(aba, text=f"Registros por dia (últimos {DIAS_GRAFICO} dias)",
                     font=fonte(13, "bold"), text_color=T.TEXTO, anchor="w").pack(
            anchor="w", pady=(18, 4))
        self._painel_grafico = ctk.CTkFrame(aba, fg_color="transparent")
        self._painel_grafico.pack(fill="x")

    def atualizar_painel_local(self) -> None:
        """Recalcula os números deste computador (só contagens)."""
        if not hasattr(self, "_painel_cartoes"):
            return
        try:
            ind = self.db.indicadores(DIAS_GRAFICO)
            for chave, cartao in self._painel_cartoes.items():
                cartao.definir(ind[chave])
            total = ind["total"]
            pct = (ind["atendidas"] / total) if total else 0
            self.lbl_painel_prog.configure(
                text=f"{round(pct * 100)}% das solicitações já foram atendidas "
                     f"({ind['atendidas']} de {total})")
            self.barra_painel.set(pct)
            self._desenhar_grafico(ind["por_dia"])
        except Exception:
            log.warning("Falha ao atualizar o painel local", exc_info=True)

    def _desenhar_grafico(self, por_dia) -> None:
        for filho in self._painel_grafico.winfo_children():
            filho.destroy()
        maior = max((n for _d, n in por_dia), default=0) or 1
        hoje = datetime.now().strftime("%Y-%m-%d")
        for i, (dia, n) in enumerate(por_dia):
            self._painel_grafico.grid_columnconfigure(i, weight=1, uniform="barras")
            coluna = ctk.CTkFrame(self._painel_grafico, fg_color="transparent")
            coluna.grid(row=0, column=i, sticky="nsew", padx=2)
            ctk.CTkLabel(coluna, text=dia[8:10], font=fonte(11),
                         text_color=T.TEXTO_SUAVE).pack(side="bottom")
            altura = max(3, round(ALTURA_BARRAS * n / maior)) if n else 3
            ctk.CTkFrame(coluna, height=altura, corner_radius=4,
                         fg_color=T.TEAL if dia == hoje else (T.TEAL_BORDA if n else T.BORDA)
                         ).pack(side="bottom", fill="x", padx=4, pady=(0, 3))
            ctk.CTkLabel(coluna, text=str(n) if n else "", font=fonte(11, "bold"),
                         text_color=T.TEXTO).pack(side="bottom")
            ctk.CTkFrame(coluna, height=ALTURA_BARRAS - altura, fg_color="transparent").pack(
                side="top")
