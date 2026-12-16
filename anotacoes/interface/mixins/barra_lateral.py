"""
barra_lateral.py
----------------
Barra lateral: marca (nome e logotipo), menu, relógio e rodapé.
"""

import logging

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.caminhos import localizar_arquivo
from anotacoes.interface.icons import icone
from anotacoes.interface.widgets import (
    ItemNavegacao,
    alinhar_esquerda,
    fonte,
)

from anotacoes.interface.constantes import (
    PAG_RESUMO,
    PAG_AGENDA,
    PAG_NOVO,
    PAG_HIST,
    PAG_LIXO,
    PAG_CONTATOS,
    PAG_PAINEL,
    PAG_CONFIG,
)


log = logging.getLogger(__name__)


class BarraLateralMixin:
    """Barra lateral: marca (nome e logotipo), menu, relógio e rodapé."""

    # ==================================================================
    # Barra lateral
    # ==================================================================
    def _montar_barra_lateral(self) -> None:
        barra = ctk.CTkFrame(self, width=272, fg_color=T.NAVY, corner_radius=0)
        barra.grid(row=0, column=0, sticky="nsew")
        barra.pack_propagate(False)
        self.barra_lateral = barra

        # --- Marca ---------------------------------------------------
        self._marca = None
        self._separador_marca = None
        self._montar_marca(barra)
        self._separador_marca = ctk.CTkFrame(barra, height=1, fg_color=T.NAV_LINHA,
                                             corner_radius=0)
        self._separador_marca.pack(fill="x", padx=22, pady=(14, 12))

        # --- Menu ----------------------------------------------------
        ctk.CTkLabel(
            barra, text="MENU", font=fonte(11, "bold"),
            text_color=T.NAV_SUAVE, anchor="w",
        ).pack(fill="x", padx=28, pady=(0, 8))

        self.nav = {}
        for chave, texto, nome_icone in (
            (PAG_RESUMO, "Resumo do dia", "clipboard"),
            (PAG_AGENDA, "Agenda do dia", "calendar"),
            (PAG_NOVO, "Novo registro", "plus"),
            (PAG_HIST, "Histórico", "list"),
            (PAG_CONTATOS, "Contatos ativos", "phone"),
            (PAG_LIXO, "Lixeira", "trash"),
            (PAG_PAINEL, "Painel", "grid"),
        ):
            item = ItemNavegacao(barra, texto, nome_icone,
                                 lambda c=chave: self.mostrar_pagina(c))
            item.pack(fill="x", padx=(8, 0), pady=2)
            self.nav[chave] = item

        # --- Rodapé (empilhado de baixo para cima) -------------------
        # Em janelas baixas, o relógio e o botão somem primeiro: o menu
        # (inclusive "Backup") nunca fica escondido.
        self._rodape_versao = ctk.CTkLabel(
            barra, text=f"Dados salvos neste computador  •  v{T.VERSAO}",
            font=fonte(11), text_color=T.NAV_SUAVE, wraplength=220, anchor="w",
        )
        self._rodape_botao = ctk.CTkFrame(barra, fg_color="transparent")
        # Quatro botões na linha do rodapé: os de ícone ficam um pouco menores (34 px).
        ctk.CTkButton(
            self._rodape_botao, text="", width=34, height=30,
            image=icone("gear", T.NAV_TEXTO, 18),
            fg_color="transparent", border_width=1, border_color=T.NAV_LINHA,
            hover_color=T.NAVY_HOVER, command=lambda: self.mostrar_pagina(PAG_CONFIG),
        ).pack(side="right", padx=(6, 0))
        self._btn_tema = ctk.CTkButton(
            self._rodape_botao, text="", width=34, height=30,
            image=icone("moon" if T.TEMA_ATUAL == "claro" else "sun", T.NAV_TEXTO, 18),
            fg_color="transparent", border_width=1, border_color=T.NAV_LINHA,
            hover_color=T.NAVY_HOVER, command=self.alternar_tema,
        )
        self._btn_tema.pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            self._rodape_botao, text="", width=34, height=30,
            image=icone("edit", T.NAV_TEXTO, 18),
            fg_color="transparent", border_width=1, border_color=T.NAV_LINHA,
            hover_color=T.NAVY_HOVER, command=self.personalizar_identidade,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            self._rodape_botao, text="Atualizações", height=30,
            font=fonte(12, "bold"), fg_color="transparent", text_color=T.NAV_TEXTO,
            border_width=1, border_color=T.NAV_LINHA, hover_color=T.NAVY_HOVER,
            command=self.verificar_atualizacao_manual,
        ).pack(side="left", fill="x", expand=True)
        self._rodape_relogio = ctk.CTkFrame(barra, fg_color=T.NAVY_HOVER, corner_radius=14)
        self.lbl_hora = ctk.CTkLabel(
            self._rodape_relogio, text="--:--", font=fonte(26, "bold"),
            text_color=T.BRANCO, anchor="w",
        )
        self.lbl_hora.pack(anchor="w", padx=18, pady=(8, 0))
        self.lbl_data = ctk.CTkLabel(
            self._rodape_relogio, text="", font=fonte(12), text_color=T.NAV_SUAVE, anchor="w",
        )
        self.lbl_data.pack(anchor="w", padx=18, pady=(0, 8))
        self._montar_botao_pausas(self._rodape_relogio)
        self._barra_lateral = barra
        self._rodape_nivel = None
        self._ajustar_rodape(None)
        barra.bind("<Configure>", self._ajustar_rodape)

    def _ajustar_rodape(self, evento) -> None:
        """Decide o que cabe no rodapé conforme a altura disponível."""
        altura = getattr(evento, "height", 0) if evento is not None else 0
        if altura:
            logico = altura / (self._dpi * self._fator_escala)
            # (um item a mais no menu desde a v2.6: +46 px)
            nivel = 2 if logico >= 736 else 1 if logico >= 656 else 0
        else:
            nivel = 2
        if nivel == self._rodape_nivel:
            return
        self._rodape_nivel = nivel
        for item in (self._rodape_versao, self._rodape_botao, self._rodape_relogio):
            item.pack_forget()
        self._rodape_versao.pack(side="bottom", anchor="w", padx=24, pady=(0, 14))
        if nivel >= 1:
            self._rodape_botao.pack(side="bottom", fill="x", padx=22, pady=(0, 10))
        if nivel >= 2:
            self._rodape_relogio.pack(side="bottom", fill="x", padx=22, pady=(0, 12))

    def _montar_marca(self, barra) -> None:
        """Logo + nome + subtítulo no topo da barra lateral (refeito ao personalizar)."""
        marca = ctk.CTkFrame(barra, fg_color="transparent")
        extra = {"before": self._separador_marca} if getattr(self, "_separador_marca", None) else {}
        marca.pack(fill="x", padx=22, pady=(22, 4), **extra)
        self._marca = marca
        self._montar_logo(marca)
        textos = ctk.CTkFrame(marca, fg_color="transparent")
        textos.pack(side="left", padx=(12, 0))
        self.lbl_marca_nome = ctk.CTkLabel(
            textos, text=T.NOME_INSTITUICAO, font=fonte(16, "bold"),
            text_color=T.BRANCO, anchor="w", wraplength=170,
        )
        alinhar_esquerda(self.lbl_marca_nome).pack(anchor="w")
        self.lbl_marca_sub = ctk.CTkLabel(
            textos, text=T.SUBTITULO, font=fonte(12),
            text_color=T.NAV_SUAVE, anchor="w", wraplength=170,
        )
        if T.SUBTITULO:
            self.lbl_marca_sub.pack(anchor="w")

    def _montar_logo(self, pai) -> None:
        """Logo personalizado (dados/) ou logo.png do pacote, sobre placa branca;
        senão, a marca própria."""
        caminho = self._identidade.caminho_logo() or localizar_arquivo("logo.png")
        if caminho:
            try:
                from PIL import Image

                img = Image.open(caminho)
                altura = 40
                largura = max(1, int(img.width * altura / img.height))
                logo = ctk.CTkImage(light_image=img, size=(largura, altura))
                placa = ctk.CTkFrame(pai, fg_color=T.BRANCO, corner_radius=10)
                placa.pack(side="left")
                ctk.CTkLabel(placa, text="", image=logo).pack(padx=8, pady=6)
                return
            except Exception:
                pass  # arquivo inválido: usa a marca própria
        ctk.CTkLabel(pai, text="", image=icone("logo", T.BRANCO, 48)).pack(side="left")
