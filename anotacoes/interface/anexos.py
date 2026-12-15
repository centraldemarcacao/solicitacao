"""
anexos.py (interface)
---------------------
Painel de IMAGENS ANEXADAS, usado no formulário de nova solicitação, na janela de edição e no caderno
de contatos ativos. Três jeitos de anexar, todos com VÁRIAS imagens de uma vez:

  - Adicionar   escolhe um ou mais arquivos (png, jpg, bmp, gif, webp, tif);
  - Colar       Ctrl+V com uma imagem copiada (print, "Copiar imagem" do navegador) ou arquivos
                copiados no Explorador de Arquivos;
  - Capturar    esconde o programa, fotografa a tela e deixa arrastar o mouse sobre a área desejada.

Modo "em espera" (formulários): as imagens só vão para o banco quando o registro é salvo
(`aplicar`); cancelar descarta. Modo "imediato" (caderno de contatos): grava e apaga na hora.
"""

import logging
import os
import tkinter as tk
import weakref
from tkinter import filedialog
from typing import Optional

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.icons import icone
from anotacoes.interface.widgets import centralizar, fonte, tornar_modal
from anotacoes.nucleo import anexos as na
from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo import arrastar_soltar as ad
from anotacoes.nucleo import area_transferencia as at

log = logging.getLogger(__name__)

LADO_MINIATURA = 48          # miniaturas pequenas: o painel não pode tomar o lugar da descrição
COLUNAS = 9
TIPOS_ARQUIVO = [("Imagens", " ".join(f"*{e}" for e in na.EXTENSOES)), ("Todos os arquivos", "*.*")]


def _distribuir_arquivos(topo, caminhos: list) -> None:
    """Entrega os arquivos soltos ao primeiro painel de imagens visível da janela."""
    try:
        for ref in list(getattr(topo, "_paineis_arrastar", [])):
            painel = ref()
            if painel is None:
                continue
            try:
                if painel.winfo_exists() and painel.winfo_viewable():
                    painel.receber_arquivos(caminhos)
                    return
            except Exception:
                continue
    except Exception:
        log.debug("Falha ao entregar arquivos arrastados", exc_info=True)


class PainelAnexos(ctk.CTkFrame):
    """Cabeçalho com os três botões + grade de miniaturas (clique abre; × remove)."""

    def __init__(self, pai, app, origem: str, origem_id: Optional[int] = None,
                 imediato: bool = False, aviso: str = "", ao_mudar=None, colunas: int = COLUNAS):
        super().__init__(pai, fg_color="transparent")
        self.app = app
        self.origem = origem
        self.origem_id = origem_id
        self.imediato = imediato
        self.itens: list = []           # dict: id (None = ainda não gravada), imagem, thumb
        self._removidos: list = []      # ids a apagar ao aplicar (modo em espera)
        self._ocupado = False
        self.colunas = colunas
        self._resumido = False          # janela baixa: esconde as miniaturas, mantém os botões
        self.ao_mudar = ao_mudar        # chamado depois que a lista muda (o pai reajusta a altura)

        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x")
        self.lbl_titulo = ctk.CTkLabel(topo, text="", font=fonte(13, "bold"),
                                       text_color=T.TEXTO, anchor="w")
        self.lbl_titulo.pack(side="left")
        self.btn_capturar = self._botao(topo, "Capturar tela", "crop", self.capturar)
        self.btn_adicionar = self._botao(topo, "Adicionar imagens", "image", self.escolher_arquivos)
        # Colar não tem botão: Ctrl+V continua funcionando (veja `_ao_colar`); `colar()` segue disponível.
        for b in (self.btn_capturar, self.btn_adicionar):
            b.pack(side="right", padx=(6, 0))

        self.grade = ctk.CTkFrame(self, fg_color="transparent")
        self.lbl_aviso = ctk.CTkLabel(self, text=aviso, font=fonte(11), text_color=T.TEXTO_SUAVE,
                                      anchor="w", wraplength=520)
        if aviso:
            self.lbl_aviso.pack(fill="x", pady=(4, 0))
        self._atualizar_titulo()

        try:
            self.winfo_toplevel().bind("<Control-v>", self._ao_colar, add="+")
        except Exception:
            log.debug("Atalho Ctrl+V das imagens indisponível", exc_info=True)
        self.after(300, self._registrar_arrastar)      # a janela já existe de verdade

    @staticmethod
    def _botao(pai, texto, nome_icone, comando):
        return ctk.CTkButton(
            pai, text=texto, height=30, corner_radius=8, font=fonte(12, "bold"),
            image=icone(nome_icone, T.TEAL, 16), compound="left",
            fg_color=T.TEAL_CLARO, hover_color=T.TEAL_BORDA, text_color=T.TEAL,
            command=comando)

    # ------------------------------------------------------------------
    # Estado
    # ------------------------------------------------------------------
    def tem_itens(self) -> bool:
        return bool(self.itens)

    def total(self) -> int:
        return len(self.itens)

    def _atualizar_titulo(self) -> None:
        extra = "  •  miniaturas ocultas (janela baixa)" if self._resumido and self.itens else ""
        self.lbl_titulo.configure(text=f"Imagens ({len(self.itens)}/{na.MAX_ANEXOS}){extra}")

    def _avisar(self, texto: str, tipo: str = "aviso") -> None:
        try:
            self.app.toast.mostrar(texto, tipo, 5000)
        except Exception:
            log.warning(texto)

    def carregar(self, origem_id: Optional[int], forcar: bool = False) -> None:
        """Mostra as imagens já gravadas do item (None: painel vazio). No modo imediato o painel
        já está em dia com o banco, então recarregar o mesmo item só acontece com `forcar`."""
        if self.imediato and not forcar and origem_id is not None and origem_id == self.origem_id:
            return
        self.origem_id = origem_id
        self._removidos = []
        self.itens = []
        if origem_id is not None:
            for aid, nome, _quando, formato, larg, alt, _tam in self.app.db.listar_anexos(
                    self.origem, origem_id):
                achado = self.app.db.obter_anexo(aid)
                if achado:
                    self.itens.append(self._novo_item(
                        aid, na.Imagem(nome, formato, larg, alt, achado[2])))
        self._desenhar()

    def limpar(self) -> None:
        self.itens, self._removidos, self.origem_id = [], [], None
        self._desenhar()

    def estado(self) -> list:
        """Imagens ainda não gravadas (para não perdê-las ao trocar o tema do programa)."""
        return [i["imagem"] for i in self.itens if i["id"] is None]

    def restaurar(self, imagens: list) -> None:
        for img in imagens:
            self.itens.append(self._novo_item(None, img))
        self._desenhar()

    def _novo_item(self, aid, imagem) -> dict:
        thumb = None
        try:
            pil = na.miniatura(imagem.dados, LADO_MINIATURA)
            thumb = ctk.CTkImage(light_image=pil, size=pil.size)
        except Exception:
            log.debug("Miniatura indisponível", exc_info=True)
        return {"id": aid, "imagem": imagem, "thumb": thumb}

    # ------------------------------------------------------------------
    # Entrada de imagens
    # ------------------------------------------------------------------
    def adicionar(self, fontes: list) -> int:
        """Adiciona arquivos (caminhos) ou imagens do Pillow. Devolve quantas entraram; os
        problemas (arquivo inválido, limite de imagens) viram um único aviso."""
        problemas, entraram = [], 0
        for fonte_img in fontes:
            if len(self.itens) >= na.MAX_ANEXOS:
                problemas.append(f"Limite de {na.MAX_ANEXOS} imagens por item.")
                break
            try:
                imagem = na.preparar_imagem(fonte_img)
                aid = None
                if self.imediato and self.origem_id is not None:
                    aid = self.app.db.adicionar_anexo(self.origem, self.origem_id, imagem)
                self.itens.append(self._novo_item(aid, imagem))
                entraram += 1
            except ValueError as exc:
                problemas.append(str(exc))
            except Exception as exc:
                log.warning("Falha ao anexar imagem", exc_info=True)
                problemas.append(f"Não foi possível anexar: {exc}")
        self._desenhar()
        if problemas:
            self._avisar(" ".join(dict.fromkeys(problemas)), "aviso")
        elif entraram:
            self._avisar(f"{entraram} imagem(ns) anexada(s)." if entraram > 1
                         else "Imagem anexada.", "sucesso")
        return entraram

    def escolher_arquivos(self) -> None:
        if not self._pode_anexar():
            return
        caminhos = filedialog.askopenfilenames(title="Escolher imagens", filetypes=TIPOS_ARQUIVO)
        if caminhos:
            self.adicionar(list(caminhos))

    def colar(self) -> None:
        if not self._pode_anexar():
            return
        fontes = at.ler_imagens()
        if fontes:
            self.adicionar(fontes)
        else:
            self._avisar("Não há imagem na área de transferência. Copie uma imagem ou "
                         "arquivos de imagem e tente de novo.")

    def _registrar_arrastar(self) -> None:
        """Arrastar arquivos do Explorador para a janela (Windows). Cada janela aceita arquivos
        uma única vez; os painéis dela ficam numa lista e o que estiver visível recebe."""
        try:
            if not ad.disponivel() or not self.winfo_exists():
                return
            if not self.app.prefs.recurso(rec.ARRASTAR_SOLTAR):
                return
            topo = self.winfo_toplevel()
            lista = getattr(topo, "_paineis_arrastar", None)
            if lista is None:
                ok = ad.aceitar_arquivos(
                    ad.hwnds_da_janela(topo),
                    lambda caminhos, t=topo: t.after(10, lambda: _distribuir_arquivos(t, caminhos)))
                if not ok:
                    return
                lista = topo._paineis_arrastar = []
            if all(ref() is not self for ref in lista):
                lista.append(weakref.ref(self))
        except Exception:
            log.debug("Arrastar e soltar indisponível neste painel", exc_info=True)

    def receber_arquivos(self, caminhos: list) -> int:
        """Arquivos soltos na janela: só imagens entram; pastas e outros tipos geram aviso."""
        if not self.app.prefs.recurso(rec.ARRASTAR_SOLTAR):
            return 0            # recurso desligado em Configurações > Recursos
        if self.app.esta_bloqueado() or not self._pode_anexar():
            return 0
        arquivos = [c for c in caminhos if os.path.isfile(c)]
        if not arquivos:
            self._avisar("Arraste arquivos de imagem (pastas não são aceitas).")
            return 0
        return self.adicionar(arquivos)

    def _pode_anexar(self) -> bool:
        if self.imediato and self.origem_id is None:
            self._avisar("Escolha um paciente primeiro.")
            return False
        return True

    @staticmethod
    def _campo_de_texto(widget) -> bool:
        return isinstance(widget, (tk.Entry, tk.Text))

    def _tem_texto_na_area(self) -> bool:
        try:
            return bool(self.clipboard_get())
        except Exception:
            return False

    def _ao_colar(self, _evento=None):
        """Ctrl+V em qualquer lugar da janela: se a área de transferência tem imagem, anexa.
        Texto continua sendo colado normalmente nos campos (sem "break")."""
        try:
            if (not self.winfo_exists() or not self.winfo_ismapped()
                    or self.app.esta_bloqueado()):
                return None
            if self.imediato and self.origem_id is None:
                return None
            try:
                foco = self.focus_get()
            except Exception:
                foco = None
            if self._campo_de_texto(foco) and self._tem_texto_na_area():
                return None
            fontes = at.ler_imagens()
            if not fontes:
                return None
            self.adicionar(fontes)
            return "break"
        except Exception:
            log.debug("Ctrl+V de imagem ignorado", exc_info=True)
            return None

    # ------------------------------------------------------------------
    # Captura de tela
    # ------------------------------------------------------------------
    def capturar(self) -> None:
        """Esconde o programa, fotografa a tela e deixa escolher a área."""
        if not self._pode_anexar() or self._ocupado:
            return
        self._ocupado = True
        janela = self.winfo_toplevel()
        escondidas = []         # (janela, transparência anterior)
        for j in dict.fromkeys((self.app, janela)):
            try:
                # Uma janela modal (grab) escondida continuaria "dona" do mouse e do teclado: o
                # seletor de área não receberia cliques nem Esc. Solta o grab antes de esconder.
                j.grab_release()
            except Exception:
                pass
            item = self._esconder(j)
            if item:
                escondidas.append(item)

        def retomar():
            self._ocupado = False
            for item in escondidas:
                self._reexibir(item)

            def devolver_foco():
                try:
                    janela.lift()
                    janela.focus_force()
                    if janela is not self.app:
                        janela.grab_set()           # volta a ser modal (já visível de novo)
                except Exception:
                    log.debug("Foco após a captura", exc_info=True)
            try:
                self.app.after(200, devolver_foco)
            except Exception:
                devolver_foco()

        def concluir(recorte):
            retomar()
            if recorte is not None:
                self.adicionar([recorte])

        def fotografar():
            try:
                tela = at.capturar_tela()
            except Exception as exc:
                log.warning("Captura de tela falhou", exc_info=True)
                retomar()
                self._avisar(str(exc), "erro")
                return
            try:
                SeletorDeArea(self.app, tela, concluir)
            except Exception as exc:
                log.warning("Seletor de área falhou", exc_info=True)
                retomar()
                self._avisar(f"Não foi possível abrir a captura de tela: {exc}", "erro")

        # pequena espera para a janela sumir da tela antes da foto
        self.app.after(450, fotografar)

    @staticmethod
    def _esconder(j):
        """Deixa a janela INVISÍVEL sem tirá-la da barra de tarefas (transparência total): o botão e
        o ícone do aplicativo continuam exatamente os mesmos. Só se o sistema não permitir isso é
        que a janela é minimizada para fora da tela (withdraw)."""
        try:
            if str(j.state()) == "withdrawn":
                return None
        except Exception:
            return None
        try:
            anterior = float(j.attributes("-alpha"))
            j.attributes("-alpha", 0.0)
            return (j, "alpha", anterior)
        except Exception:
            try:
                j.withdraw()
                return (j, "withdraw", 1.0)
            except Exception:
                log.debug("Não foi possível esconder a janela", exc_info=True)
                return None

    @staticmethod
    def _reexibir(item) -> None:
        j, modo, anterior = item
        try:
            if modo == "alpha":
                j.attributes("-alpha", anterior)
            else:
                j.deiconify()
        except Exception:
            log.debug("Não foi possível reexibir a janela", exc_info=True)

    # ------------------------------------------------------------------
    # Remoção e gravação
    # ------------------------------------------------------------------
    def _remover(self, item: dict) -> None:
        if item not in self.itens:
            return
        if item["id"] is not None:
            if self.imediato:
                try:
                    self.app.db.excluir_anexo(item["id"])
                except Exception as exc:
                    self._avisar(f"Não foi possível remover: {exc}", "erro")
                    return
            else:
                self._removidos.append(item["id"])
        self.itens.remove(item)
        self._desenhar()

    def aplicar(self, origem_id: int) -> list:
        """Modo em espera: grava as novas imagens e apaga as removidas. Devolve os problemas
        (lista vazia = tudo certo)."""
        problemas = []
        for aid in self._removidos:
            try:
                self.app.db.excluir_anexo(aid)
            except Exception as exc:
                problemas.append(str(exc))
        self._removidos = []
        for item in self.itens:
            if item["id"] is None:
                try:
                    item["id"] = self.app.db.adicionar_anexo(self.origem, origem_id, item["imagem"])
                except Exception as exc:
                    problemas.append(str(exc))
        self.origem_id = origem_id
        return problemas

    # ------------------------------------------------------------------
    # Desenho
    # ------------------------------------------------------------------
    def resumir(self, resumido: bool) -> None:
        """Esconde (ou mostra) as miniaturas; os botões e o contador continuam."""
        if resumido != self._resumido:
            self._resumido = resumido
            self._desenhar(notificar=False)

    def _desenhar(self, notificar: bool = True) -> None:
        self._atualizar_titulo()
        for filho in list(self.grade.winfo_children()):
            filho.destroy()
        if not self.itens or self._resumido:
            self.grade.pack_forget()
        else:
            self._desenhar_grade()
        if notificar and self.ao_mudar:
            try:
                self.ao_mudar()
            except Exception:
                log.debug("Reajuste de altura falhou", exc_info=True)

    def _desenhar_grade(self) -> None:
        if self.lbl_aviso.winfo_ismapped():
            self.grade.pack(fill="x", pady=(6, 0), before=self.lbl_aviso)
        else:
            self.grade.pack(fill="x", pady=(6, 0))
        for i, item in enumerate(self.itens):
            celula = ctk.CTkFrame(self.grade, fg_color=T.SUPERFICIE, corner_radius=8,
                                  border_width=1, border_color=T.BORDA)
            celula.grid(row=i // self.colunas, column=i % self.colunas, padx=(0, 6), pady=(0, 6), sticky="n")
            ctk.CTkButton(
                celula, text="" if item["thumb"] else "Img", image=item["thumb"],
                width=LADO_MINIATURA, height=LADO_MINIATURA, corner_radius=6,
                fg_color="transparent", hover_color=T.TEAL_CLARO, text_color=T.TEXTO,
                command=lambda it=item: self.ver(it),
            ).pack(padx=3, pady=3)
            # "×" por cima do canto da miniatura: não aumenta a altura do painel
            ctk.CTkButton(
                celula, text="×", width=18, height=18, corner_radius=9, font=fonte(12, "bold"),
                fg_color=T.VERMELHO, hover_color=T.VERMELHO, text_color=T.SOBRE_COR,
                command=lambda it=item: self._remover(it),
            ).place(relx=1.0, x=-2, y=2, anchor="ne")

    def ver(self, item: dict) -> None:
        VisualizadorImagem(self.app, item["imagem"].nome, item["imagem"].dados)


class GaleriaImagens(ctk.CTkFrame):
    """Só para ver: miniaturas das imagens de um item (clique amplia). Não edita nada."""

    LADO = 64
    COLUNAS = 8

    def __init__(self, pai, janela, imagens: list):
        """`imagens`: lista de `anexos.Imagem`. `janela` é quem abre o visualizador."""
        super().__init__(pai, fg_color="transparent")
        ctk.CTkLabel(self, text=f"IMAGENS ANEXADAS ({len(imagens)})", font=fonte(11, "bold"),
                     text_color=T.TEXTO_SUAVE, anchor="w").pack(anchor="w", pady=(0, 6))
        grade = ctk.CTkFrame(self, fg_color="transparent")
        grade.pack(fill="x")
        self._fotos = []                  # mantém as miniaturas vivas
        for i, imagem in enumerate(imagens):
            thumb = None
            try:
                pil = na.miniatura(imagem.dados, self.LADO)
                thumb = ctk.CTkImage(light_image=pil, size=pil.size)
                self._fotos.append(thumb)
            except Exception:
                log.debug("Miniatura indisponível", exc_info=True)
            ctk.CTkButton(
                grade, text="" if thumb else "Imagem", image=thumb, width=self.LADO + 8,
                height=self.LADO + 8, corner_radius=8, fg_color=T.SUPERFICIE,
                hover_color=T.TEAL_CLARO, border_width=1, border_color=T.BORDA,
                text_color=T.TEXTO,
                command=lambda im=imagem: VisualizadorImagem(janela, im.nome, im.dados),
            ).grid(row=i // self.COLUNAS, column=i % self.COLUNAS, padx=(0, 6), pady=(0, 6))


class VisualizadorImagem(ctk.CTkToplevel):
    """Mostra a imagem ampliada (cabe na tela) e permite salvar uma cópia."""

    def __init__(self, app, nome: str, dados: bytes):
        super().__init__(app, fg_color=T.CARD)
        self.title(nome or "Imagem")
        self.nome, self.dados = nome or "imagem", dados
        pil = na.abrir_para_exibir(dados)
        larg, alt = pil.size
        escala = min(1.0, app.winfo_screenwidth() * 0.8 / larg, app.winfo_screenheight() * 0.7 / alt)
        tam = (max(1, int(larg * escala)), max(1, int(alt * escala)))
        self._img = ctk.CTkImage(light_image=pil.convert("RGBA"), size=tam)
        ctk.CTkLabel(self, text="", image=self._img).pack(padx=20, pady=(20, 8))
        barra = ctk.CTkFrame(self, fg_color="transparent")
        barra.pack(fill="x", padx=20, pady=(0, 18))
        ctk.CTkLabel(barra, text=f"{self.nome}  •  {larg} × {alt} px", font=fonte(12),
                     text_color=T.TEXTO_SUAVE).pack(side="left")
        ctk.CTkButton(barra, text="Fechar", width=90, height=34, corner_radius=8,
                      fg_color="transparent", text_color=T.TEXTO_SUAVE, border_width=2,
                      border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
                      command=self.destroy).pack(side="right")
        ctk.CTkButton(barra, text="Salvar cópia…", width=130, height=34, corner_radius=8,
                      fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
                      command=self.salvar_copia).pack(side="right", padx=8)
        centralizar(self, app, tam[0] + 40, tam[1] + 110)
        tornar_modal(self, app)

    def salvar_copia(self) -> None:
        extensao = ".png" if self.dados[:4] == b"\x89PNG" else ".jpg"
        base = self.nome.rsplit(".", 1)[0] or "imagem"
        caminho = filedialog.asksaveasfilename(
            parent=self, title="Salvar imagem", defaultextension=extensao,
            initialfile=base + extensao, filetypes=[("Imagem", f"*{extensao}")])
        if not caminho:
            return
        try:
            with open(caminho, "wb") as arq:
                arq.write(self.dados)
        except OSError as exc:
            log.warning("Falha ao salvar a imagem: %s", exc)


class SeletorDeArea(tk.Toplevel):
    """Tela cheia escurecida sobre a foto da tela: arraste para escolher a área.
    Esc ou botão direito cancelam; Enter ou duplo clique usam a tela inteira."""

    MINIMO = 8

    def __init__(self, app, imagem, ao_concluir):
        super().__init__(app)
        from PIL import ImageEnhance, ImageTk
        self._imagem, self._ao_concluir, self._feito = imagem, ao_concluir, False
        self._ini: Optional[tuple] = None
        self._ret = None
        largura, altura = self.winfo_screenwidth(), self.winfo_screenheight()
        self._fx, self._fy = imagem.width / largura, imagem.height / altura
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.geometry(f"{largura}x{altura}+0+0")
        escura = ImageEnhance.Brightness(imagem.resize((largura, altura))).enhance(0.5)
        self._foto = ImageTk.PhotoImage(escura)
        self.canvas = tk.Canvas(self, width=largura, height=altura, highlightthickness=0,
                                cursor="crosshair", bg="black")
        self.canvas.pack()
        self.canvas.create_image(0, 0, anchor="nw", image=self._foto)
        self.canvas.create_text(
            largura // 2, 36, fill="white", font=(T.FONTE, 16, "bold"),
            text="Arraste para escolher a área  •  Enter: tela inteira  •  Esc: cancelar")
        self.canvas.bind("<ButtonPress-1>", self._apertou)
        self.canvas.bind("<B1-Motion>", self._moveu)
        self.canvas.bind("<ButtonRelease-1>", self._soltou)
        self.canvas.bind("<Double-Button-1>", lambda _e: self._concluir(None))
        self.canvas.bind("<Button-3>", lambda _e: self._cancelar())
        for alvo in (self, self.canvas):
            alvo.bind("<Escape>", lambda _e: self._cancelar())
            alvo.bind("<Return>", lambda _e: self._concluir(None))
        self.update_idletasks()
        self.lift()
        self.focus_force()
        self.canvas.focus_set()
        try:
            self.grab_set()                 # o mouse e o teclado são só desta janela
        except tk.TclError:
            self.after(150, self._tentar_grab)
        self._timer = self.after(90_000, self._cancelar)  # rede de segurança: nunca deixa a tela presa

    def _soltar(self) -> None:
        for acao in (lambda: self.after_cancel(self._timer), self.grab_release):
            try:
                acao()
            except (tk.TclError, AttributeError):
                pass

    def _tentar_grab(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            log.debug("grab do seletor indisponível", exc_info=True)

    def _apertou(self, e) -> None:
        self._ini = (e.x, e.y)

    def _moveu(self, e) -> None:
        if not self._ini:
            return
        if self._ret:
            self.canvas.delete(self._ret)
        self._ret = self.canvas.create_rectangle(
            self._ini[0], self._ini[1], e.x, e.y, outline="#2DD4BF", width=2)

    def _soltou(self, e) -> None:
        if not self._ini:
            return
        x0, y0 = self._ini
        self._ini = None
        if abs(e.x - x0) < self.MINIMO or abs(e.y - y0) < self.MINIMO:
            return                      # só um clique: continua esperando a seleção
        self._concluir((min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y)))

    def _concluir(self, caixa) -> None:
        if self._feito:
            return
        self._feito = True
        self._soltar()
        recorte = self._imagem
        if caixa is not None:
            x0, y0, x1, y1 = caixa
            recorte = self._imagem.crop((int(x0 * self._fx), int(y0 * self._fy),
                                         int(x1 * self._fx), int(y1 * self._fy)))
        self.destroy()
        self._ao_concluir(recorte)

    def _cancelar(self) -> None:
        if self._feito:
            return
        self._feito = True
        self._soltar()
        self.destroy()
        self._ao_concluir(None)
