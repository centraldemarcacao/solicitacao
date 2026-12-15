"""
modelos.py
----------
Modelos de descrição no formulário "Novo registro": balões compactos com frases prontas e a janela
para editá-los. Regras em nucleo/modelos.py.

Requer em App: self.prefs, self.txt_desc, self.toast, self._texto, self._atualizar_contador,
self._frm_modelos (criado em _montar_formulario).
"""

import logging
import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.icons import icone
from anotacoes.interface.widgets import FluxoBotoes, alinhar_esquerda, centralizar, fonte
from anotacoes.nucleo import modelos as regras
from anotacoes.nucleo import recursos as rec

log = logging.getLogger(__name__)

ALTURA_CHIP = 26         # balões dos modelos: compactos e todos do mesmo tamanho
FONTE_CHIP = 12
ALTURA_TEXTO = 58        # caixa de texto de cada modelo no editor (duas a três linhas)
MARGEM_CHIP = 28         # espaço lateral dentro do balão (somado à largura do texto)


class DialogoCamposModelo(ctk.CTkToplevel):
    """Pergunta o valor de cada {campo} do modelo antes de inserir. `ao_confirmar(valores)`."""

    def __init__(self, pai, titulo: str, campos: list, ao_confirmar) -> None:
        super().__init__(pai, fg_color=T.CARD)
        self._ao_confirmar = ao_confirmar
        self._campos = campos
        self.title(titulo)
        self.resizable(False, False)
        centralizar(self, pai, 460, 190 + 74 * len(campos))
        self.transient(pai)
        ctk.CTkFrame(self, fg_color=T.TEAL, height=6, corner_radius=0).pack(fill="x")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=28, pady=(18, 0))
        ctk.CTkLabel(corpo, text=titulo, font=fonte(18, "bold"), text_color=T.TEXTO,
                     anchor="w").pack(anchor="w")
        alinhar_esquerda(ctk.CTkLabel(
            corpo, text="Preencha os campos (pode deixar em branco).", font=fonte(13),
            text_color=T.TEXTO_SUAVE, anchor="w")).pack(anchor="w", pady=(2, 8))
        self._entradas = {}
        for campo in campos:
            alinhar_esquerda(ctk.CTkLabel(
                corpo, text=campo[:1].upper() + campo[1:], font=fonte(13, "bold"),
                text_color=T.TEXTO, anchor="w")).pack(anchor="w", pady=(6, 2))
            ent = ctk.CTkEntry(corpo, height=36, font=fonte(14), fg_color=T.SUPERFICIE,
                               border_color=T.BORDA_FORTE, text_color=T.TEXTO)
            ent.pack(fill="x")
            inicial = regras.valor_inicial(campo)
            if inicial:
                ent.insert(0, inicial)
            ent.bind("<Return>", lambda _e: self._confirmar())
            self._entradas[campo] = ent
        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=28, pady=18)
        ctk.CTkButton(botoes, text="Copiar", width=110, height=40, font=fonte(14, "bold"),
                      fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
                      command=self._confirmar).pack(side="right")
        ctk.CTkButton(botoes, text="Cancelar", width=110, height=40, font=fonte(14, "bold"),
                      fg_color="transparent", text_color=T.TEXTO, border_width=2,
                      border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
                      command=self.destroy).pack(side="right", padx=(0, 10))
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            primeiro = next(iter(self._entradas.values()))
            self.after(80, primeiro.focus_set)
        except Exception:
            log.debug("Falha ignorada ao focar o primeiro campo", exc_info=True)

    def valores(self) -> dict:
        return {campo: ent.get().strip() for campo, ent in self._entradas.items()}

    def _confirmar(self) -> None:
        valores = self.valores()
        self.destroy()
        self._ao_confirmar(valores)


class DialogoModelos(ctk.CTkToplevel):
    """Editar, adicionar e remover modelos. `ao_salvar(lista)`."""

    def __init__(self, pai, modelos: list, ao_salvar) -> None:
        super().__init__(pai, fg_color=T.CARD)
        self._ao_salvar = ao_salvar
        self.title("Modelos de anotação")
        self.resizable(False, False)
        centralizar(self, pai, 640, 620)
        self.transient(pai)

        ctk.CTkFrame(self, fg_color=T.TEAL, height=6, corner_radius=0).pack(fill="x")
        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=28, pady=(8, 22), side="bottom")
        ctk.CTkButton(botoes, text="Salvar", width=110, height=42, font=fonte(14, "bold"),
                      fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
                      command=self._salvar).pack(side="right")
        ctk.CTkButton(botoes, text="Cancelar", width=110, height=42, font=fonte(14, "bold"),
                      fg_color="transparent", text_color=T.TEXTO, border_width=2,
                      border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
                      command=self.destroy).pack(side="right", padx=(0, 10))
        ctk.CTkButton(botoes, text="Restaurar padrão", width=140, height=42, font=fonte(13, "bold"),
                      fg_color="transparent", text_color=T.TEXTO_SUAVE, hover_color=T.FUNDO,
                      command=self._restaurar).pack(side="left")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=28, pady=(20, 0))
        ctk.CTkLabel(corpo, text="Modelos de anotação", font=fonte(19, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w")
        alinhar_esquerda(ctk.CTkLabel(
            corpo, text=f"Frases prontas para os pedidos mais comuns (até {regras.MAX_MODELOS}). "
                        "Aparecem como balões no formulário (um clique copia o texto); arraste-os lá para mudar a ordem. "
                        "Use Enter para quebrar a linha. Escreva {nome} (entre chaves) onde "
                        "quiser um espaço para preencher: ao clicar no balão, o programa pergunta e copia.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=570,
        )).pack(anchor="w", pady=(4, 10))

        rolavel = getattr(ctk, "CTkScrollableFrame", None)
        if rolavel is not None:
            self._quadro = rolavel(corpo, fg_color="transparent", height=self._altura_quadro())
            self._quadro.pack(fill="both", expand=True)
        else:
            self._quadro = ctk.CTkFrame(corpo, fg_color="transparent")
            self._quadro.pack(fill="x")
        self._linhas = []
        for m in modelos:
            self._nova_linha(m["titulo"], m["texto"])

        self.btn_novo = ctk.CTkButton(
            corpo, text="+ Adicionar modelo", height=34, width=170, font=fonte(13, "bold"),
            fg_color="transparent", text_color=T.TEAL, border_width=2, border_color=T.TEAL,
            hover_color=T.TEAL_CLARO, command=self._adicionar)
        self.btn_novo.pack(anchor="w", pady=(10, 0))
        self.lbl_erro = ctk.CTkLabel(corpo, text="", font=fonte(13, "bold"),
                                     text_color=T.VERMELHO, anchor="w", wraplength=570)
        self.lbl_erro.pack(anchor="w", pady=(8, 0))

        self.bind("<Escape>", lambda _e: self.destroy())
        self._atualizar_botao_novo()
        self._ajustar_altura()

    def _altura_quadro(self) -> int:
        """Altura da lista de modelos: cabe na tela (a lista rola se passar)."""
        try:
            return max(200, min(430, self.winfo_screenheight() - 420))
        except Exception:
            return 300

    def _ajustar_altura(self) -> None:
        """A janela cresce com o número de modelos (cada texto ocupa algumas linhas), até o limite da tela."""
        try:
            alvo = min(330 + (ALTURA_TEXTO + 8) * len(self._linhas), self.winfo_screenheight() - 90)
            self.geometry(f"640x{max(420, int(alvo))}")
        except Exception:
            log.debug("Não foi possível ajustar a altura da janela de modelos", exc_info=True)

    # --- linhas ---------------------------------------------------------
    def _nova_linha(self, titulo: str = "", texto: str = "") -> None:
        linha = ctk.CTkFrame(self._quadro, fg_color="transparent")
        linha.pack(fill="x", pady=3)
        ent_t = ctk.CTkEntry(linha, width=150, height=38, font=fonte(14), fg_color=T.SUPERFICIE,
                             border_color=T.BORDA_FORTE, text_color=T.TEXTO,
                             placeholder_text="Título", placeholder_text_color=T.PLACEHOLDER)
        ent_t.pack(side="left")
        ent_x = ctk.CTkTextbox(linha, height=ALTURA_TEXTO, font=fonte(14), wrap="word",
                               fg_color=T.SUPERFICIE, border_width=2, border_color=T.BORDA_FORTE,
                               text_color=T.TEXTO)
        ent_x.pack(side="left", fill="x", expand=True, padx=8)
        botao = ctk.CTkButton(linha, text="×", width=38, height=38, font=fonte(16, "bold"),
                              fg_color="transparent", text_color=T.VERMELHO,
                              border_width=2, border_color=T.BORDA_FORTE, hover_color=T.FUNDO)
        botao.pack(side="right", anchor="n")
        if titulo:
            ent_t.insert(0, titulo)
        if texto:
            ent_x.insert("1.0", regras.quebrar_campos(texto))
        ent_x.bind("<KeyRelease>", lambda _e, x=ent_x: self._crescer_caixa(x), add="+")
        self._crescer_caixa(ent_x)
        item = (linha, ent_t, ent_x)
        botao.configure(command=lambda i=item: self._remover(i))
        self._linhas.append(item)

    def _crescer_caixa(self, caixa) -> None:
        """A caixa do modelo cresce com o texto (até 7 linhas; depois rola)."""
        try:
            interno = getattr(caixa, "_textbox", caixa)
            contagem = interno.count("1.0", "end", "displaylines")
            linhas = max(1, int(contagem[0] if contagem else 1))
            alvo = max(ALTURA_TEXTO, min(linhas, 7) * 22 + 24)
            if abs(alvo - getattr(caixa, "_altura_modelo", 0)) >= 4:
                caixa._altura_modelo = alvo
                caixa.configure(height=alvo)
        except Exception:
            log.debug("Não foi possível ajustar a caixa do modelo", exc_info=True)

    def _valores(self) -> list:
        return [{"titulo": t.get(), "texto": x.get("1.0", "end").strip()} for _l, t, x in self._linhas]

    def _recriar(self, modelos: list) -> None:
        for linha, _t, _x in self._linhas:
            linha.destroy()
        self._linhas = []
        for m in modelos:
            self._nova_linha(m["titulo"], m["texto"])
        self._atualizar_botao_novo()
        self._ajustar_altura()

    def _atualizar_botao_novo(self) -> None:
        self.btn_novo.configure(
            state="normal" if len(self._linhas) < regras.MAX_MODELOS else "disabled")

    def _adicionar(self) -> None:
        if len(self._linhas) < regras.MAX_MODELOS:
            self._nova_linha()
            self._atualizar_botao_novo()
            self._ajustar_altura()

    def _remover(self, item) -> None:
        if item in self._linhas:
            self._linhas.remove(item)
            item[0].destroy()
            self._atualizar_botao_novo()
            self._ajustar_altura()

    def _restaurar(self) -> None:
        self._recriar(regras.padrao())
        self.lbl_erro.configure(text="")

    def _salvar(self) -> None:
        brutos = self._valores()
        preenchidos = [m for m in brutos if m["titulo"].strip() or m["texto"].strip()]
        for m in preenchidos:
            if not m["titulo"].strip() or not m["texto"].strip():
                self.lbl_erro.configure(text="Preencha o título e o texto de cada modelo "
                                             "(ou remova a linha).")
                return
        longo = next((m["titulo"] for m in preenchidos if len(m["texto"]) > regras.MAX_TEXTO), None)
        if longo is not None:
            self.lbl_erro.configure(text=f"O modelo \"{longo.strip()}\" passa de {regras.MAX_TEXTO} "
                                         "caracteres. Encurte o texto para salvar.")
            return
        validos = regras.validar_modelos(preenchidos)
        if len(validos) < len(preenchidos):
            self.lbl_erro.configure(text="Há títulos repetidos. Use um título diferente em cada modelo.")
            return
        self._ao_salvar(validos)
        self.destroy()


class ModelosMixin:
    @staticmethod
    def _largura_texto(texto: str, peso: str = "bold") -> int:
        """Largura (em unidades lógicas) do texto na fonte dos balões."""
        try:
            return int(fonte(FONTE_CHIP, peso).measure(texto))
        except Exception:
            log.debug("Não foi possível medir o texto do balão", exc_info=True)
            return len(texto) * 8

    def _montar_modelos(self) -> None:
        """(Re)cria os balões de modelo dentro de self._frm_modelos: uma só faixa de balões
        compactos, que quebra de linha conforme a largura da janela."""
        for filho in self._frm_modelos.winfo_children():
            filho.destroy()
        if not self.prefs.recurso(rec.MODELOS_BALOES):      # recurso desligado: sem faixa de balões
            self._fluxo_modelos = None
            self._linhas_de_modelos_mudaram()
            return
        fluxo = FluxoBotoes(self._frm_modelos, espaco=6, ao_mudar_linhas=self._linhas_de_modelos_mudaram,
                            ao_reordenar=self._reordenar_modelos)
        fluxo.pack(fill="x")
        self._fluxo_modelos = fluxo
        for indice, m in enumerate(self.prefs.modelos_descricao):
            chip, partes = self._criar_chip(fluxo, m["titulo"])
            fluxo.adicionar(chip, movel=True, chave=indice, partes=partes,
                            ao_clicar=lambda t=m["texto"], n=m["titulo"]: self._usar_modelo(t, n))
        fluxo.adicionar(ctk.CTkButton(
            fluxo, text="Editar", height=ALTURA_CHIP, corner_radius=ALTURA_CHIP // 2,
            width=self._largura_texto("Editar", "normal") + MARGEM_CHIP + 16,
            image=icone("edit", T.TEXTO_SUAVE, 14), compound="left",
            font=fonte(FONTE_CHIP), fg_color="transparent", text_color=T.TEXTO_SUAVE,
            hover_color=T.FUNDO, border_width=1, border_color=T.BORDA_FORTE,
            command=self.gerenciar_modelos))

    def _criar_chip(self, pai, titulo: str):
        """Balão de modelo: quadro arredondado + rótulo. Não é um CTkButton porque ele dispara
        no clique inicial e não daria para distinguir clique de arrasto (mover o balão)."""
        chip = ctk.CTkFrame(
            pai, height=ALTURA_CHIP, corner_radius=ALTURA_CHIP // 2, fg_color=T.TEAL_CLARO,
            border_width=1, border_color=T.TEAL_BORDA,
            width=max(48, self._largura_texto(titulo) + MARGEM_CHIP))
        chip.pack_propagate(False)
        chip.titulo = titulo
        rotulo = ctk.CTkLabel(chip, text=titulo, font=fonte(FONTE_CHIP, "bold"),
                              text_color=T.TEAL_ESCURO, fg_color="transparent")
        rotulo.place(relx=0.5, rely=0.5, anchor="center")
        for parte in (chip, rotulo):
            parte.bind("<Enter>", lambda _e, c=chip: c.configure(fg_color=T.TEAL_BORDA))
            parte.bind("<Leave>", lambda _e, c=chip: c.configure(fg_color=T.TEAL_CLARO))
        return chip, (rotulo,)

    def _reordenar_modelos(self, ordem: list) -> None:
        """Chamado ao soltar um balão arrastado: grava a nova ordem dos modelos."""
        atuais = self.prefs.modelos_descricao
        if sorted(ordem) != list(range(len(atuais))) or ordem == list(range(len(atuais))):
            return
        self.prefs.modelos_descricao = [atuais[i] for i in ordem]
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar a nova ordem dos modelos.", "erro", 5000)
        self.after(1, self._montar_modelos)      # recria com os índices atualizados

    def _linhas_de_modelos_mudaram(self) -> None:
        """Mais ou menos linhas de balões mudam a altura do formulário: reconfere o mínimo."""
        ajustar = getattr(self, "_garantir_altura_do_formulario", None)
        if ajustar is not None:
            self.after(60, ajustar)

    def _usar_modelo(self, texto: str, titulo: str = "Modelo") -> None:
        """Clique no balão: COPIA o texto (já com os {campos} preenchidos) para a área de
        transferência, pronto para colar em outro programa. Não mexe na caixa de anotações."""
        campos = regras.campos_do_modelo(texto)
        if campos:
            DialogoCamposModelo(
                self, titulo, campos,
                lambda valores: self._copiar_modelo(regras.preencher_modelo(texto, valores), titulo))
            return
        self._copiar_modelo(texto, titulo)

    def _copiar_modelo(self, texto: str, titulo: str = "Modelo") -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(texto)
            self.update_idletasks()
        except Exception:
            log.warning("Não foi possível copiar o modelo", exc_info=True)
            self.toast.mostrar("Não foi possível copiar para a área de transferência.", "erro")
            return
        self.toast.mostrar(f"Copiado: {titulo}. É só colar onde precisar (Ctrl+V).", "sucesso", 2500)

    def gerenciar_modelos(self) -> None:
        DialogoModelos(self, self.prefs.modelos_descricao, self._salvar_modelos)

    def _salvar_modelos(self, modelos: list) -> None:
        self.prefs.modelos_descricao = modelos
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar os modelos (pasta sem permissão?).",
                               "erro", 6000)
        self._montar_modelos()
        self.toast.mostrar("Modelos salvos.", "sucesso", 2500)
