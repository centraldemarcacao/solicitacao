"""
janela.py
---------
Janela principal do sistema de registro de solicitações (CustomTkinter).

Estrutura:
  - Barra lateral: marca, menu, relógio.
  - Novo registro: formulário com validação + resumo e últimos registros.
  - Histórico: indicadores, busca, filtro, tabela e ações
    (marcar como atendida/pendente, detalhes, editar, excluir).
  - Lixeira, Backup, edição, Resumo, alertas de pausa etc.: veja interface/mixins/.

Nome e logotipo: botão de lápis no menu lateral (veja mixins/identidade.py).
Cores e fonte: veja anotacoes/theme.py.
"""

import logging
import math
import os
import re
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.caminhos import localizar_arquivo
from anotacoes.interface.icons import icone
from anotacoes.interface.mixins.atalhos import AtalhosMixin
from anotacoes.interface.mixins.atualizacao import AtualizacaoMixin
from anotacoes.interface.mixins.bloqueio import BloqueioMixin
from anotacoes.interface.mixins.configuracoes import ConfiguracoesMixin
from anotacoes.interface.mixins.exportacao import ExportacaoMixin
from anotacoes.interface.mixins.identidade import IdentidadeMixin
from anotacoes.interface.mixins.modelos import ModelosMixin
from anotacoes.interface.mixins.paginas import PaginasExtrasMixin
from anotacoes.interface.mixins.painel import PainelMixin
from anotacoes.interface.mixins.contatos import ContatosMixin as ContatosAtivosMixin
from anotacoes.interface.mixins.pausas import PausasMixin
from anotacoes.interface.mixins.primeiro_uso import PrimeiroUsoMixin
from anotacoes.interface.mixins.resumo import ResumoMixin
from anotacoes.interface.anexos import GaleriaImagens, PainelAnexos
from anotacoes.interface.widgets import instalar_icone_padrao
from anotacoes.interface.widgets import (
    CaixaBusca,
    CartaoNumero,
    DialogoConfirmacao,
    DialogoPrazos,
    ItemMenu,
    ItemNavegacao,
    MenuPopup,
    Notificacao,
    SEPARADOR,
    Pilula,
    TabelaRegistros,
    alinhar_esquerda,
    centralizar,
    fonte,
    tornar_modal,
)
from anotacoes.nucleo import configuracao, inicializacao, lgpd, registro_log
from anotacoes.nucleo import anexos as na
from anotacoes.nucleo.anexos import ORIGEM_SOLICITACAO
from anotacoes.nucleo.database import (
    DIAS_LIXEIRA,
    MAX_DESCRICAO,
    PRIORIDADE_NORMAL,
    PRIORIDADE_URGENTE,
    STATUS_ATENDIDA,
    STATUS_PENDENTE,
    Database,
    caminho_banco,
    normalizar,
    validar_campos,
)
from anotacoes.nucleo.identidade import Identidade, titulo_completo
from anotacoes.nucleo.preferencias import Preferencias
from anotacoes.nucleo.prazos import MAX_PRAZOS, PRAZOS_PADRAO, interpretar_prazos, rotulo_prazo
from anotacoes.nucleo.anexos import formatar_tamanho
from anotacoes.nucleo.pausas import interpretar_horario
from anotacoes.nucleo.util import (
    DIAS,
    MESES,
    cores_status,
    data_curta,
    exibir_nome,
    formatar_data,
    formatar_contato,
    formatar_lembrete,
    inicio_do_periodo,
    interpretar_data,
    plural,
    resumir,
    rotulo_retorno,
    situacao_retorno,
)

log = logging.getLogger(__name__)

PAG_RESUMO = "resumo"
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


# ======================================================================
# Janela principal
# ======================================================================
COLUNAS_ORDENAVEIS = ("urgente", "data_hora", "nome", "contato", "descricao", "retorno", "status")


class App(ResumoMixin, AtalhosMixin, ExportacaoMixin, AtualizacaoMixin,
          PainelMixin, IdentidadeMixin, PaginasExtrasMixin, PausasMixin, BloqueioMixin,
          ConfiguracoesMixin, ModelosMixin, PrimeiroUsoMixin, ContatosAtivosMixin, ctk.CTk):
    def __init__(self, minimizado: bool = False) -> None:
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        super().__init__()

        # Em telas pequenas (ou com escala 125%/150% do Windows) reduz a
        # interface inteira, para que nada fique cortado ao maximizar.
        self._dpi = self._detectar_dpi()
        self._fator_escala = self._ajustar_escala_a_tela()

        self._minimizado = minimizado   # aberto pelo início automático do Windows
        self.title(titulo_completo())
        self.geometry(f"{LARGURA_BASE}x{ALTURA_BASE}")
        self.minsize(MINIMO_LARGURA, MINIMO_ALTURA)
        self.configure(fg_color=T.FUNDO)

        self._com_erro = set()      # campos do formulário com erro
        self._rotulos_erro = {}     # campo -> rótulo da mensagem de erro
        self._total_exibido = 0
        self._registros_exibidos = []
        self._ordem = ("data_hora", True)   # (coluna, decrescente)
        self._horas_retorno = {}            # {id: "HH:MM"} dos retornos com horário
        self._total_lixeira = 0

        try:
            caminho_db = caminho_banco()
            registro_log.configurar(os.path.dirname(caminho_db))
            # Preferências (tema, janela, ordenação, filtros, privacidade): ao lado do banco.
            self.prefs = Preferencias(os.path.join(os.path.dirname(caminho_db),
                                                   "preferencias.json"))
            travada = configuracao.anonimizacao_travada()
            self.db = Database(
                caminho_db, modo_descricao=self.prefs.lgpd_modo_descricao,
                anonimizar=self.prefs.lgpd_anonimizar if travada is None else travada)
        except Exception as exc:
            log.error("Não foi possível abrir o banco de dados", exc_info=True)
            messagebox.showerror(
                "Não foi possível iniciar",
                "O banco de dados não pôde ser aberto ou criado.\n\n"
                f"Detalhe: {exc}\n\n"
                "Verifique se a pasta do programa permite gravação.",
            )
            self.destroy()
            raise SystemExit(1)

        self._tratar_integridade_do_banco()

        # Identidade (nome, subtítulo, logo, ícone) personalizada neste computador.
        self._identidade = Identidade(os.path.dirname(self.db.caminho))
        self._identidade.aplicar()
        self.title(titulo_completo())
        self._aplicar_icone_janela()

        T.aplicar_tema(self.prefs.get("tema", "claro"))
        self.configure(fg_color=T.FUNDO)
        self._restaurar_janela()
        ordem = self.prefs.get("ordem")
        if (isinstance(ordem, list) and len(ordem) == 2
                and ordem[0] in COLUNAS_ORDENAVEIS and isinstance(ordem[1], bool)):
            self._ordem = (ordem[0], ordem[1])

        self.report_callback_exception = self._erro_inesperado
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)

        # PIN e criptografia dos backups: lidos antes do backup de abertura, que é
        # adiado (se criptografado) até o desbloqueio.
        self._iniciar_seguranca()

        # Rotina de abertura: limpa a lixeira antiga e garante o backup do dia.
        aviso_inicial, tipo_aviso = None, "erro"
        try:
            self.db.limpar_lixeira_antiga()
            self.db.sanitizar_backups()      # LGPD: backups antigos sem dados de atendidos
            self.db.backup_automatico()
            usado = self.db.tamanho_backups()
            if usado > 0.8 * self.db.limite_backups_bytes:
                tipo_aviso = "aviso"
                aviso_inicial = (
                    f"Os backups já ocupam {formatar_tamanho(usado)}. Os mais antigos serão "
                    "apagados sozinhos ao passar do limite; copie a pasta de backups se quiser guardá-los.")
        except Exception as exc:
            aviso_inicial = f"Não foi possível criar o backup automático: {exc}"

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._construir_interface()
        self._restaurar_filtros()
        self._iniciar_atalhos()
        self.mostrar_pagina(PAG_RESUMO if self._ha_algo_para_ver_seguro() else PAG_NOVO)
        self.atualizar_tudo()
        self._atualizar_relogio()
        if aviso_inicial:
            self.toast.mostrar(aviso_inicial, tipo_aviso, 8000)
        self._iniciar_atualizacao()
        self._iniciar_pausas()
        self._iniciar_bloqueio()
        inicializacao.corrigir_caminho()
        if minimizado:
            self.after(300, self.iconify)
        self._iniciar_primeiro_uso(minimizado)

    # ==================================================================
    # Escala e tamanho da janela
    # ==================================================================
    def _detectar_dpi(self) -> float:
        """Escala do Windows (1.0 = 100%, 1.25 = 125%, 1.5 = 150%...)."""
        try:
            return float(self._get_window_scaling())
        except Exception:
            return max(1.0, self.winfo_fpixels("1i") / 96.0)

    def _ajustar_escala_a_tela(self) -> float:
        """Reduz toda a interface (textos incluídos, de forma proporcional)
        quando o tamanho de projeto não cabe na tela. Retorna o fator usado."""
        largura = self.winfo_screenwidth() / self._dpi
        altura = (self.winfo_screenheight() - 90) / self._dpi  # barra de tarefas + título
        fator = min(1.0, largura / (LARGURA_BASE + 40), altura / ALTURA_BASE)
        fator = max(0.7, round(fator, 2))
        if fator < 0.99:
            ctk.set_widget_scaling(fator)
            ctk.set_window_scaling(fator)
            return fator
        return 1.0

    def _px(self, logico: float) -> int:
        """Converte um tamanho lógico em pixels reais (para widgets ttk, que o
        CustomTkinter não escala sozinho)."""
        return max(1, round(logico * self._dpi * self._fator_escala))

    # ==================================================================
    # Construção da interface, tema e preferências
    # ==================================================================
    def _construir_interface(self) -> None:
        """Monta barra lateral e páginas (também usada ao trocar de tema)."""
        self._com_erro = set()
        self._rotulos_erro = {}
        self._rodape_nivel = None
        self._montar_barra_lateral()
        self._montar_area()

    def _tratar_integridade_do_banco(self) -> None:
        """Se o banco falhou na checagem de integridade ao abrir, oferece restaurar o backup
        íntegro mais recente (o arquivo danificado é guardado ao lado, nunca apagado)."""
        problema = self.db.problema_integridade
        if not problema:
            return
        resposta = messagebox.askyesno(
            "Banco de dados com problema",
            "O programa encontrou um problema no arquivo de dados:\n\n"
            f"{problema[:300]}\n\n"
            "Deseja restaurar agora o backup íntegro mais recente?\n"
            "O arquivo atual será guardado ao lado, sem ser apagado, para análise.\n\n"
            "Os registros feitos depois desse backup não serão recuperados.")
        if resposta:
            try:
                usado = self.db.restaurar_ultimo_backup_valido()
                messagebox.showinfo("Backup restaurado",
                                    f"Dados restaurados a partir de {usado}.")
                return
            except ValueError as exc:
                log.error("Restauração automática falhou: %s", exc)
                messagebox.showerror("Não foi possível restaurar", str(exc))
        if self.db.banco_ilegivel:
            messagebox.showerror(
                "Banco de dados ilegível",
                "O arquivo de dados não pode ser aberto. Feche o programa, restaure um "
                "backup na pasta de backups ou peça ajuda à TI.")
            self.destroy()
            raise SystemExit(1)

    def _ha_algo_para_ver_seguro(self) -> bool:
        try:
            return self.ha_algo_para_ver()
        except Exception:
            log.warning("Falha ao verificar o resumo do dia", exc_info=True)
            return False

    def _restaurar_janela(self) -> None:
        """Reabre no tamanho e na posição da última vez (se ainda couberem na tela)."""
        info = self.prefs.get("janela")
        if not isinstance(info, dict):
            return
        try:
            largura = int(info["w"])
            altura = int(info["h"])
            tela_l = self.winfo_screenwidth() / self._dpi
            tela_a = self.winfo_screenheight() / self._dpi
            largura = max(MINIMO_LARGURA, min(largura, int(tela_l)))
            altura = max(MINIMO_ALTURA, min(altura, int(tela_a)))
            posicao = ""
            x, y = info.get("x"), info.get("y")
            if isinstance(x, int) and isinstance(y, int):
                # vale qualquer ponto da área virtual (vários monitores, inclusive negativos)
                try:
                    vx, vy = self.winfo_vrootx(), self.winfo_vrooty()
                    vw, vh = self.winfo_vrootwidth(), self.winfo_vrootheight()
                except Exception:
                    vx, vy = 0, 0
                    vw, vh = self.winfo_screenwidth(), self.winfo_screenheight()
                if vw <= 0 or vh <= 0:
                    vw, vh = self.winfo_screenwidth(), self.winfo_screenheight()
                if vx - 8 <= x <= vx + vw - 200 and vy <= y <= vy + vh - 150:
                    posicao = f"+{x}+{y}"
            self.geometry(f"{largura}x{altura}{posicao}")
            if info.get("max") and not self._minimizado:
                self.after(80, lambda: self.state("zoomed"))
        except Exception:
            pass  # preferência inválida: mantém o tamanho padrão

    def _restaurar_filtros(self) -> None:
        status = self.prefs.get("filtro_status")
        periodo = self.prefs.get("filtro_periodo")
        if status in FILTROS_STATUS:
            self.filtro_status.set(status)
        if periodo in PERIODOS:
            self.filtro_periodo.set(periodo)
        self.tabela.definir_ordenacao(*self._ordem)

    def _salvar_preferencias(self) -> None:
        """Grava tema, janela, ordenação e filtros (falhas são ignoradas)."""
        try:
            maximizada = self.state() == "zoomed"
            if maximizada:
                self.state("normal")   # lê o tamanho "normal", não o da tela cheia
                self.update_idletasks()
            m = re.match(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", self.wm_geometry())
            janela = {"max": maximizada}
            if m:
                escala = self._detectar_dpi()
                janela.update(w=round(int(m.group(1)) / escala),
                              h=round(int(m.group(2)) / escala),
                              x=int(m.group(3)), y=int(m.group(4)))
            self.prefs.definir(
                tema=T.TEMA_ATUAL, janela=janela, ordem=list(self._ordem),
                filtro_status=self.filtro_status.get(),
                filtro_periodo=self.filtro_periodo.get())
            self.prefs.salvar()
        except Exception:
            log.warning("Falha ignorada em _salvar_preferencias()", exc_info=True)

    def alternar_tema(self) -> None:
        """Pede a troca entre tema claro e escuro.

        A troca roda um instante depois (e ignora cliques repetidos enquanto
        acontece): destruir o botão dentro do próprio clique, ou reconstruir a
        tela duas vezes seguidas, deixava a janela vazia."""
        if getattr(self, "_trocando_tema", False):
            return
        self._trocando_tema = True
        self.after(180, self._trocar_tema_agora)

    def _trocar_tema_agora(self) -> None:
        try:
            novo = "escuro" if T.TEMA_ATUAL == "claro" else "claro"
            try:
                estado = self._capturar_estado()
            except Exception:
                estado = None
            self._reconstruir_tudo(novo)
            if estado:
                self._restaurar_estado(estado)
            else:
                self.mostrar_pagina(PAG_NOVO)
                self.atualizar_tudo()
            self.prefs.definir(tema=novo)
            self.prefs.salvar()
            self.toast.mostrar(f"Tema {novo} ativado.", "info", 2500)
        except Exception as exc:
            self._recuperar_interface(exc)
        finally:
            self.after(500, lambda: setattr(self, "_trocando_tema", False))

    def _reconstruir_tudo(self, tema: str) -> None:
        """Remove toda a interface atual e monta de novo no tema indicado."""
        tarefa = getattr(getattr(self, "toast", None), "_tarefa", None)
        if tarefa is not None:
            try:
                self.after_cancel(tarefa)
            except Exception:
                log.debug("Falha ignorada em _reconstruir_tudo()", exc_info=True)
        for filho in list(self.winfo_children()):
            if isinstance(filho, (ctk.CTkToplevel, tk.Toplevel)):
                continue   # janelas abertas (diálogos) não fazem parte da tela principal
            try:
                filho.destroy()
            except Exception:
                log.debug("Falha ignorada em _reconstruir_tudo()", exc_info=True)
        T.aplicar_tema(tema)
        self.configure(fg_color=T.FUNDO)
        self._construir_interface()

    def _recuperar_interface(self, exc) -> None:
        """Se a troca de tema falhar, volta ao tema claro; no pior caso pede para reabrir."""
        log.error("Falha ao trocar o tema", exc_info=(type(exc), exc, exc.__traceback__))
        try:
            self._reconstruir_tudo("claro")
            self.mostrar_pagina(PAG_NOVO)
            self.atualizar_tudo()
            self.prefs.definir(tema="claro")
            self.prefs.salvar()
            self.toast.mostrar("Não foi possível trocar o tema. Voltei ao tema claro.",
                               "erro", 6000)
        except Exception:
            self.prefs.definir(tema="claro")
            self.prefs.salvar()
            messagebox.showerror(
                "Tema", "Não foi possível redesenhar a janela.\n"
                        "Feche e abra o programa novamente.")

    def _capturar_estado(self) -> dict:
        """Guarda o que o usuário estava fazendo (página, filtros, formulário)."""
        pagina = next((k for k, p in self.paginas.items() if p.winfo_ismapped()), PAG_NOVO)
        return {
            "pagina": pagina,
            "busca": self.busca.get(),
            "status": self.filtro_status.get(),
            "periodo": self.filtro_periodo.get(),
            "contato": self.ent_contato.get(),
            "nome": self.ent_nome.get(),
            "descricao": self.txt_desc.get("1.0", "end").strip(),
            "retorno": self.ent_retorno.get(),
            "hora": self.ent_retorno.hora.get(),
            "urgente": bool(self.chk_urgente.get()),
            "anexos": self.painel_anexos.estado(),
        }

    def _restaurar_estado(self, e: dict) -> None:
        self.filtro_status.set(e["status"])
        self.filtro_periodo.set(e["periodo"])
        if e["busca"]:
            self.busca.entry.insert(0, e["busca"])
        self.tabela.definir_ordenacao(*self._ordem)
        for campo, valor in ((self.ent_contato, e["contato"]), (self.ent_nome, e["nome"]),
                             (self.ent_retorno, e["retorno"])):
            if valor:
                campo.insert(0, valor)
        if e.get("hora"):
            self.ent_retorno.hora.insert(0, e["hora"])
        if e["descricao"]:
            self.txt_desc.insert("1.0", e["descricao"])
        if e["urgente"]:
            self.chk_urgente.select()
        self.painel_anexos.restaurar(e.get("anexos", []))
        self._atualizar_contador()
        self.mostrar_pagina(e["pagina"])
        self.atualizar_tudo()

    def _aplicar_icone_janela(self) -> None:
        """Ícone da janela e da barra de tarefas: SEMPRE o icone.ico do aplicativo. A personalização
        (Personalizar) troca só o logo da barra lateral, nunca este ícone."""
        caminho = localizar_arquivo("icone.ico")
        if not caminho:
            return

        def aplicar():
            try:
                self.iconbitmap(caminho)
            except Exception:
                pass  # ícone indisponível neste sistema: segue sem ele

        aplicar()
        self.after(300, aplicar)   # o CustomTkinter pode recolocar o ícone padrão ao abrir
        instalar_icone_padrao(caminho)   # e as janelas filhas usam o mesmo ícone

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

    # ==================================================================
    # Área de conteúdo
    # ==================================================================
    def _montar_area(self) -> None:
        self.area = ctk.CTkFrame(self, fg_color=T.FUNDO, corner_radius=0)
        self.area.grid(row=0, column=1, sticky="nsew")

        self.paginas = {
            PAG_RESUMO: self._criar_pagina_resumo(self.area),
            PAG_NOVO: self._criar_pagina_novo(self.area),
            PAG_HIST: self._criar_pagina_historico(self.area),
            PAG_CONTATOS: self._criar_pagina_contatos(self.area),
            PAG_LIXO: self._criar_pagina_lixeira(self.area),
            PAG_PAINEL: self._criar_pagina_painel(self.area),
            PAG_CONFIG: self._criar_pagina_config(self.area),
        }
        self.toast = Notificacao(self.area)

    def mostrar_pagina(self, chave: str) -> None:
        if chave == PAG_BACKUP:                   # é uma aba de Configurações
            self.mostrar_pagina(PAG_CONFIG)
            self.abrir_aba_config("Backup")
            return
        for k, pagina in self.paginas.items():
            if k == chave:
                pagina.pack(fill="both", expand=True)
            else:
                pagina.pack_forget()
        for k, item in self.nav.items():
            item.marcar(k == chave)
        if chave == PAG_NOVO:
            self._garantir_altura_do_formulario()
        if chave == PAG_RESUMO:
            self.atualizar_resumo()
        elif chave == PAG_HIST:
            self.atualizar_historico()
        elif chave == PAG_CONTATOS:
            self.atualizar_contatos()
        elif chave == PAG_LIXO:
            self.atualizar_lixeira()
        elif chave == PAG_PAINEL:
            self.abrir_painel()
        elif chave == PAG_CONFIG:
            self.atualizar_config()
        else:
            self.ent_contato.focus_set()

    def _ajustar_formulario_a_anexos(self) -> None:
        """Imagens anexadas aumentam o formulário: remede a altura e, se nem com a janela do tamanho
        da tela couber a caixa da descrição, esconde as miniaturas (a descrição vem sempre primeiro)."""
        painel = getattr(self, "painel_anexos", None)
        if painel is None:
            return
        painel.resumir(False)
        if self._garantir_altura_do_formulario():
            painel.resumir(True)
            self._garantir_altura_do_formulario()

    def _garantir_altura_do_formulario(self) -> bool:
        """A janela não pode ficar mais baixa do que o necessário para mostrar TODO o
        formulário (incluindo a caixa da descrição). Mede a altura pedida pela página (qualquer fonte,
        escala ou DPI) e sobe o tamanho mínimo da janela se preciso."""
        try:
            self.update_idletasks()
            escala = float(self._get_window_scaling()) or 1.0
            necessaria = math.ceil(self.paginas[PAG_NOVO].winfo_reqheight() / escala)
            limite_tela = int(self.winfo_screenheight() / escala)
            minimo = min(max(MINIMO_ALTURA, necessaria), max(MINIMO_ALTURA, limite_tela))
            self.minsize(MINIMO_LARGURA, minimo)
            return necessaria > max(MINIMO_ALTURA, limite_tela)    # não cabe nem na tela inteira
        except Exception:
            log.debug("Não foi possível medir a altura do formulário", exc_info=True)
            return False

    @staticmethod
    def _card(pai) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            pai, fg_color=T.CARD, corner_radius=16,
            border_width=1, border_color=T.BORDA,
        )

    def _corpo_pagina(self, pagina, incorporada: bool, titulo: str, subtitulo: str):
        """Corpo de uma página: título + cartão; dentro de uma aba, só o espaço de trabalho."""
        if incorporada:
            corpo = ctk.CTkFrame(pagina, fg_color="transparent")
            corpo.pack(fill="both", expand=True)
            return corpo
        self._cabecalho(pagina, titulo, subtitulo)
        card = self._card(pagina)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 30))
        return card

    @staticmethod
    def _cabecalho(pai, titulo: str, subtitulo: str) -> None:
        quadro = ctk.CTkFrame(pai, fg_color="transparent")
        quadro.pack(fill="x", padx=34, pady=(30, 18))
        ctk.CTkLabel(
            quadro, text=titulo, font=fonte(28, "bold"),
            text_color=T.TEXTO, anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            quadro, text=subtitulo, font=fonte(14),
            text_color=T.TEXTO_SUAVE, anchor="w",
        ).pack(anchor="w", pady=(2, 0))

    # ==================================================================
    # Página 1 — Novo registro
    # ==================================================================
    def _criar_pagina_novo(self, pai) -> ctk.CTkFrame:
        pagina = ctk.CTkFrame(pai, fg_color="transparent")
        self._cabecalho(
            pagina, "Novo registro",
            "Registre rapidamente uma solicitação.",
        )

        corpo = ctk.CTkFrame(pagina, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=34, pady=(0, 30))
        corpo.grid_columnconfigure(0, weight=3)
        corpo.grid_columnconfigure(1, weight=2, minsize=330)
        corpo.grid_rowconfigure(0, weight=1)

        formulario = self._card(corpo)
        formulario.grid(row=0, column=0, sticky="nsew", padx=(0, 22))
        lateral = ctk.CTkFrame(corpo, fg_color="transparent")
        lateral.grid(row=0, column=1, sticky="nsew")

        self._montar_formulario(formulario)
        self._montar_lateral(lateral)
        return pagina

    # --- Formulário ---------------------------------------------------
    def _montar_formulario(self, card) -> None:
        f = ctk.CTkFrame(card, fg_color="transparent")
        f.pack(fill="both", expand=True, padx=34, pady=28)

        ctk.CTkLabel(
            f, text="Dados da solicitação", font=fonte(20, "bold"),
            text_color=T.TEXTO, anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            f, text="Todos os campos são opcionais. Evite digitar CPF e outros dados pessoais.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w",
        ).pack(anchor="w", pady=(2, 16))

        # Contato (máscara de telefone ao sair do campo; avisa se parecer CPF)
        self._rotulo(f, "Contato")
        self.ent_contato = self._entrada(f, "Ex.: (84) 99999-0000")
        self.ent_contato.pack(fill="x", pady=(6, 0))
        self.err_contato = self._rotulo_erro(f)
        self._registrar_campo(self.ent_contato, self.err_contato)
        self._ligar_contato(self.ent_contato)

        # Nome (e marcação de urgência na mesma linha do rótulo)
        linha_nome = ctk.CTkFrame(f, fg_color="transparent")
        linha_nome.pack(fill="x")
        self._rotulo(linha_nome, "Nome", lado="left")
        self.chk_urgente = self._caixa_urgente(linha_nome)
        self.chk_urgente.pack(side="right")
        self.ent_nome = self._entrada(f, "Ex.: Maria da Silva")
        self.ent_nome.pack(fill="x", pady=(6, 0))
        self.err_nome = self._rotulo_erro(f)
        self._registrar_campo(self.ent_nome, self.err_nome)

        # Descrição
        linha = ctk.CTkFrame(f, fg_color="transparent")
        linha.pack(fill="x")
        self._rotulo(linha, "Anotações Copiáveis", lado="left")
        self.lbl_contador = ctk.CTkLabel(
            linha, text=f"0 / {MAX_DESCRICAO}", font=fonte(12),
            text_color=T.TEXTO_SUAVE,
        )
        self.lbl_contador.pack(side="right")
        self.lbl_aviso_desc = self._criar_aviso_dados(linha)
        self._frm_modelos = ctk.CTkFrame(f, fg_color="transparent")
        self._frm_modelos.pack(fill="x", pady=(6, 0))
        self._montar_modelos()

        # Botões e erro da descrição ficam presos à base do cartão: em janelas
        # baixas, quem encolhe é a caixa de texto (e nada some).
        botoes = ctk.CTkFrame(f, fg_color="transparent")
        botoes.pack(side="bottom", fill="x", pady=(6, 0))
        # (de baixo para cima: botões, erro do retorno, linha do retorno, erro da descrição)
        self.err_retorno = self._rotulo_erro(f, lado="bottom")
        linha_retorno, self.ent_retorno = self._campo_retorno(f)
        linha_retorno.pack(side="bottom", fill="x", pady=(0, 0))
        self._registrar_campo(self.ent_retorno, self.err_retorno)
        self._ligar_mascara_data(self.ent_retorno)
        self.painel_anexos = PainelAnexos(
            f, self, ORIGEM_SOLICITACAO, ao_mudar=self._ajustar_formulario_a_anexos,
            aviso=("Ao marcar como atendida, as imagens são apagadas junto com os dados do "
                   "paciente (LGPD)." if self.db.anonimizar else ""))
        self.painel_anexos.pack(side="bottom", fill="x", pady=(8, 0))
        self.err_desc = self._rotulo_erro(f, lado="bottom")

        self.txt_desc = ctk.CTkTextbox(
            f, height=110, font=fonte(15), wrap="word",
            border_width=2, border_color=T.BORDA, corner_radius=10,
            fg_color=T.SUPERFICIE, text_color=T.TEXTO,
        )
        self.txt_desc.pack(fill="both", expand=True, pady=(6, 0))
        self._registrar_campo(self.txt_desc, self.err_desc)
        self.txt_desc.bind("<KeyRelease>", lambda _e: self._atualizar_contador())
        self.ent_nome.bind("<KeyRelease>", lambda _e: self._avisar_dados_pessoais(
            self.txt_desc, self.ent_nome, self.ent_contato, self.lbl_aviso_desc), add="+")
        # Ordem do Tab: Contato > Nome > Descrição > Retornar em
        self._encadear_tab([self.ent_contato, self.ent_nome, self.txt_desc, self.ent_retorno])

        ctk.CTkButton(
            botoes, text="Salvar registro", height=48, width=200, corner_radius=10,
            image=icone("check", T.SOBRE_COR, 20), compound="left",
            font=fonte(16, "bold"), fg_color=T.VERDE, hover_color=T.VERDE_HOVER, text_color=T.SOBRE_COR,
            command=self.salvar_registro,
        ).pack(side="left")
        ctk.CTkButton(
            botoes, text="Limpar campos", height=48, width=160, corner_radius=10,
            font=fonte(15), fg_color="transparent", text_color=T.TEXTO_SUAVE,
            border_width=2, border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
            command=self.limpar_formulario,
        ).pack(side="left", padx=12)
        ctk.CTkLabel(
            botoes, text="Ctrl + S: salvar  •  F1: atalhos", font=fonte(12),
            text_color=T.TEXTO_SUAVE,
        ).pack(side="right")

    @staticmethod
    def _encadear_tab(campos) -> None:
        """Define a ordem do Tab / Shift+Tab entre os campos (e volta ao primeiro no fim).
        Sem isso, o Tk segue a ordem de criação dos widgets, que não é a da tela."""
        def ir_para(destino):
            destino.focus_set()
            return "break"
        total = len(campos)
        for i, campo in enumerate(campos):
            proximo, anterior = campos[(i + 1) % total], campos[(i - 1) % total]
            campo.bind("<Tab>", lambda _e, d=proximo: ir_para(d))
            for tecla in ("<Shift-Tab>", "<ISO_Left_Tab>"):
                try:
                    campo.bind(tecla, lambda _e, d=anterior: ir_para(d))
                except Exception:
                    pass  # nome de tecla não existe neste sistema

    @staticmethod
    def _caixa_urgente(pai) -> ctk.CTkCheckBox:
        return ctk.CTkCheckBox(
            pai, text="Urgente", font=fonte(13, "bold"), text_color=T.TEXTO,
            fg_color=T.VERMELHO, hover_color=T.VERMELHO_HOVER,
            border_color=T.BORDA_FORTE, checkmark_color=T.SOBRE_COR,
            checkbox_width=22, checkbox_height=22, corner_radius=6, border_width=2,
        )

    def _campo_retorno(self, pai):
        """Linha 'Retornar em' (opcional): data e atalhos. Retorna (linha, entrada)."""
        linha = ctk.CTkFrame(pai, fg_color="transparent")
        ctk.CTkLabel(
            linha, text="Retornar em", font=fonte(14, "bold"),
            text_color=T.TEXTO, anchor="w",
        ).pack(side="left", padx=(0, 10))
        entrada = ctk.CTkEntry(
            linha, width=130, height=38, font=fonte(14), placeholder_text="dd/mm/aaaa",
            placeholder_text_color=T.PLACEHOLDER, corner_radius=10, border_width=2,
            border_color=T.BORDA, fg_color=T.SUPERFICIE, text_color=T.TEXTO,
        )
        entrada.pack(side="left")
        hora = ctk.CTkEntry(
            linha, width=70, height=38, font=fonte(14), placeholder_text="hh:mm",
            placeholder_text_color=T.PLACEHOLDER, corner_radius=10, border_width=2,
            border_color=T.BORDA, fg_color=T.SUPERFICIE, text_color=T.TEXTO,
        )
        hora.pack(side="left", padx=(6, 0))
        entrada.hora = hora          # o horário acompanha a data
        self._ligar_mascara_hora(hora)
        atalhos = ctk.CTkFrame(linha, fg_color="transparent")
        atalhos.pack(side="left")
        self._montar_atalhos_retorno(atalhos, entrada)
        self._caixas_retorno = [c for c in getattr(self, "_caixas_retorno", []) if self._existe(c[0])]
        self._caixas_retorno.append((atalhos, entrada))
        ctk.CTkButton(
            linha, text="Limpar", width=64, height=32, corner_radius=8,
            font=fonte(12, "bold"), fg_color="transparent", text_color=T.TEXTO_SUAVE,
            hover_color=T.FUNDO,
            command=lambda e=entrada: self._definir_retorno(e, None),
        ).pack(side="left", padx=(4, 0))
        ctk.CTkButton(
            linha, text="", width=32, height=32, corner_radius=8, image=icone("edit", T.TEXTO_SUAVE, 14),
            fg_color="transparent", hover_color=T.FUNDO, command=self.editar_prazos_retorno,
        ).pack(side="left", padx=(2, 0))
        return linha, entrada

    @staticmethod
    def _existe(widget) -> bool:
        try:
            return bool(widget.winfo_exists())
        except Exception:
            return False

    def _montar_atalhos_retorno(self, caixa, entrada) -> None:
        """Botões 'Amanhã', '3 dias'... conforme os prazos configurados."""
        for filho in caixa.winfo_children():
            filho.destroy()
        for dias in self.prefs.prazos_retorno:
            texto = rotulo_prazo(dias)
            ctk.CTkButton(
                caixa, text=texto, width=max(64, 9 * len(texto) + 16), height=32, corner_radius=8,
                font=fonte(12, "bold"), fg_color=T.TEAL_CLARO, text_color=T.TEAL_ESCURO,
                hover_color=T.TEAL_BORDA,
                command=lambda d=dias, e=entrada: self._definir_retorno(e, d),
            ).pack(side="left", padx=(8, 0))

    def editar_prazos_retorno(self) -> None:
        """Janela para mudar os atalhos de retorno (ex.: Amanhã, 3 dias, 7 dias)."""
        DialogoPrazos(self, self.prefs.prazos_retorno, interpretar_prazos, self._salvar_prazos,
                      list(PRAZOS_PADRAO), MAX_PRAZOS, rotulo_prazo)

    def _salvar_prazos(self, dias: list) -> None:
        self.prefs.prazos_retorno = dias
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar os prazos (pasta sem permissão?).",
                               "erro", 6000)
        self._caixas_retorno = [c for c in self._caixas_retorno if self._existe(c[0])]
        for caixa, entrada in self._caixas_retorno:
            self._montar_atalhos_retorno(caixa, entrada)
        self.toast.mostrar("Prazos de retorno salvos: "
                           + ", ".join(rotulo_prazo(d) for d in self.prefs.prazos_retorno) + ".",
                           "sucesso", 3500)

    @staticmethod
    def _definir_retorno(entrada, dias) -> None:
        entrada.delete(0, "end")
        if dias is not None:
            entrada.insert(0, (date.today() + timedelta(days=dias)).strftime("%d/%m/%Y"))
        else:                                   # "Limpar" apaga também o horário
            hora = getattr(entrada, "hora", None)
            if hora is not None:
                hora.delete(0, "end")

    @staticmethod
    def _mascarar_hora(texto: str) -> str:
        """1430 -> 14:30 (só quando são apenas números; qualquer outra coisa fica como está)."""
        n = texto.replace(":", "")
        if not texto or not n.isdigit() or len(n) > 4:
            return texto
        return n[:2] + (":" + n[2:] if len(n) > 2 else "")

    @classmethod
    def _ligar_mascara_hora(cls, entrada) -> None:
        """Digitando só números, coloca os dois pontos: 1430 -> 14:30."""
        def aplicar(_evento=None):
            texto = entrada.get()
            novo = cls._mascarar_hora(texto)
            if novo != texto:
                entrada.delete(0, "end")
                entrada.insert(0, novo)
        entrada.bind("<KeyRelease>", aplicar, add="+")

    @staticmethod
    def _ler_retorno(entrada, permitir_passado: bool = False):
        """(data ISO ou None, 'HH:MM' ou None) dos campos de retorno. ValueError com a mensagem
        para a pessoa; horário sem data é erro (não há dia para avisar)."""
        data = interpretar_data(entrada.get(), permitir_passado=permitir_passado)
        campo = getattr(entrada, "hora", None)
        texto = campo.get().strip() if campo is not None else ""
        if not texto:
            return data, None
        hora = interpretar_horario(texto)
        if hora is None:
            raise ValueError("Horário inválido. Use o formato 14:30.")
        if not data:
            raise ValueError("Informe a data do retorno para usar o horário.")
        return data, hora.strftime("%H:%M")

    @staticmethod
    def _ligar_mascara_data(entrada) -> None:
        """Digitando só números, coloca as barras sozinho: 10112026 -> 10/11/2026."""
        def aplicar(_evento=None):
            texto = entrada.get()
            if not texto or not texto.replace("/", "").isdigit() or len(texto) > 10:
                return
            n = texto.replace("/", "")
            novo = n[:2] + ("/" + n[2:4] if len(n) > 2 else "") + ("/" + n[4:8] if len(n) > 4 else "")
            if novo != texto:
                entrada.delete(0, "end")
                entrada.insert(0, novo)
        entrada.bind("<KeyRelease>", aplicar, add="+")

    @staticmethod
    def _rotulo(pai, texto: str, lado: str = "top") -> None:
        rotulo = ctk.CTkLabel(
            pai, text=texto, font=fonte(14, "bold"),
            text_color=T.TEXTO, anchor="w",
        )
        if lado == "left":
            rotulo.pack(side="left")
        else:
            rotulo.pack(anchor="w")

    @staticmethod
    def _entrada(pai, dica: str) -> ctk.CTkEntry:
        return ctk.CTkEntry(
            pai, height=46, font=fonte(15), placeholder_text=dica,
            placeholder_text_color=T.PLACEHOLDER, corner_radius=10,
            border_width=2, border_color=T.BORDA,
            fg_color=T.SUPERFICIE, text_color=T.TEXTO,
        )

    @staticmethod
    def _rotulo_erro(pai, lado: str = "top") -> ctk.CTkLabel:
        """Mensagem de erro com altura reservada (o layout não 'pula')."""
        rotulo = ctk.CTkLabel(
            pai, text="", height=22, font=fonte(12, "bold"),
            text_color=T.VERMELHO, anchor="w",
        )
        rotulo.pack(side=lado, fill="x", pady=(2, 6))
        return rotulo

    # --- Foco, erros e contador ---------------------------------------
    def _registrar_campo(self, campo, rotulo) -> None:
        self._rotulos_erro[campo] = rotulo
        campo.bind("<FocusIn>", lambda _e, c=campo: c.configure(border_color=T.TEAL))
        campo.bind(
            "<FocusOut>",
            lambda _e, c=campo: c.configure(
                border_color=T.VERMELHO if c in self._com_erro else T.BORDA
            ),
        )
        campo.bind("<KeyRelease>", lambda _e, c=campo: self._digitando(c))

    @staticmethod
    def _texto(campo) -> str:
        if isinstance(campo, ctk.CTkTextbox):
            return campo.get("1.0", "end").strip()
        return campo.get().strip()

    def _digitando(self, campo) -> None:
        """Ao digitar num campo com erro, remove o alerta."""
        if campo in self._com_erro and self._texto(campo):
            self._limpar_erro(campo)

    def _marcar_erro(self, campo, mensagem: str) -> None:
        self._com_erro.add(campo)
        campo.configure(border_color=T.VERMELHO)
        self._rotulos_erro[campo].configure(text=mensagem)

    def _limpar_erro(self, campo) -> None:
        self._com_erro.discard(campo)
        campo.configure(border_color=T.TEAL)
        self._rotulos_erro[campo].configure(text="")

    def _limpar_todos_erros(self) -> None:
        for campo in list(self._rotulos_erro):
            self._com_erro.discard(campo)
            campo.configure(border_color=T.BORDA)
            self._rotulos_erro[campo].configure(text="")

    def _ligar_contato(self, entrada) -> None:
        """Ao sair do campo Contato: máscara de telefone e aviso se o texto parecer um CPF."""
        def ao_sair(_evento=None):
            texto = entrada.get().strip()
            novo = formatar_contato(texto)
            if novo != texto:
                entrada.delete(0, "end")
                entrada.insert(0, novo)
            if lgpd.tem_cpf(novo):
                self.toast.mostrar("O contato parece um CPF. Evite registrar CPF: use telefone, "
                                   "ramal ou e-mail.", "aviso", 6000)
        entrada.bind("<FocusOut>", ao_sair, add="+")

    @staticmethod
    def _criar_aviso_dados(linha):
        """Rótulo do aviso de dados pessoais: fica numa linha própria, abaixo do título do
        campo, com quebra de linha acompanhando a largura (em janela estreita não corta)."""
        rotulo = ctk.CTkLabel(linha.master, text="", font=fonte(12, "bold"),
                              text_color=T.AMBAR, anchor="w", wraplength=400)
        rotulo._linha_ref = linha

        def ajustar(evento=None):
            try:
                largura = int(getattr(evento, "width", 0) or linha.winfo_width())
                if largura > 60:
                    rotulo.configure(wraplength=largura - 8)
            except Exception:
                pass
        linha.bind("<Configure>", ajustar, add="+")
        return rotulo

    @staticmethod
    def _definir_aviso_dados(rotulo, texto: str) -> None:
        """Mostra o aviso (abaixo do título) ou o esconde por completo quando vazio."""
        try:
            if texto:
                rotulo.configure(text=texto)
                if not rotulo.winfo_ismapped():
                    rotulo.pack(fill="x", after=rotulo._linha_ref, pady=(2, 0))
            else:
                rotulo.configure(text="")
                rotulo.pack_forget()
        except Exception:
            log.debug("Falha ao atualizar o aviso de dados pessoais", exc_info=True)

    def _avisar_dados_pessoais(self, txt, ent_nome, ent_contato, rotulo) -> None:
        """Aviso (sem bloquear) quando a descrição parece ter dado pessoal."""
        achados = lgpd.detectar_dados_pessoais(
            self._texto(txt), (self._texto(ent_nome), self._texto(ent_contato)))
        if not achados:
            self._definir_aviso_dados(rotulo, "")
            return
        quais = ", ".join(achados[:-1]) + (" e " if len(achados) > 1 else "") + achados[-1]
        self._definir_aviso_dados(
            rotulo, f"Atenção: possível {quais} na descrição. "
            + ("Será removido ao atender." if self.db.anonimizar
               else "Evite digitar dados pessoais aqui."))

    def _atualizar_contador(self) -> None:
        tamanho = len(self._texto(self.txt_desc))
        self.lbl_contador.configure(
            text=f"{tamanho} / {MAX_DESCRICAO}",
            text_color=T.VERMELHO if tamanho > MAX_DESCRICAO else T.TEXTO_SUAVE,
        )
        self._digitando(self.txt_desc)
        self._avisar_dados_pessoais(self.txt_desc, self.ent_nome, self.ent_contato,
                                    self.lbl_aviso_desc)
        self._ajustar_altura_descricao()

    ALTURA_DESC_MIN, ALTURA_DESC_MAX = 110, 360

    def _ajustar_altura_descricao(self) -> None:
        """A caixa de "Anotações Copiáveis" cresce com o texto (linhas visíveis, já com a
        quebra automática), até um limite; a janela sobe junto se estiver no tamanho mínimo."""
        try:
            caixa = self.txt_desc
            interno = getattr(caixa, "_textbox", caixa)
            contagem = interno.count("1.0", "end", "displaylines")
            linhas = max(1, int(contagem[0] if contagem else 1))
            try:
                escala = float(self._get_window_scaling()) or 1.0
                altura_linha = fonte(15).metrics("linespace") / escala
            except Exception:
                altura_linha = 22
            alvo = int(min(self.ALTURA_DESC_MAX, max(self.ALTURA_DESC_MIN,
                                                    linhas * altura_linha + 30)))
            if abs(alvo - getattr(self, "_altura_desc", 0)) >= 4:
                self._altura_desc = alvo
                caixa.configure(height=alvo)
                self.after(40, self._garantir_altura_do_formulario)
        except Exception:
            log.debug("Não foi possível ajustar a altura da descrição", exc_info=True)

    def _atalho_salvar(self) -> None:
        if self.paginas[PAG_NOVO].winfo_ismapped():
            self.salvar_registro()

    # --- Ações do formulário ------------------------------------------
    def salvar_registro(self) -> None:
        nome = self._texto(self.ent_nome)
        contato = self._texto(self.ent_contato)
        descricao = self._texto(self.txt_desc)

        self._limpar_todos_erros()
        erros = validar_campos(nome, contato, descricao)
        lembrete = hora_retorno = None
        if not (nome or contato or descricao or self.painel_anexos.tem_itens()):
            self.toast.mostrar("Preencha ao menos um campo para salvar.", "aviso")
            self.ent_contato.focus_set()
            return
        try:
            lembrete, hora_retorno = self._ler_retorno(self.ent_retorno)
        except ValueError as exc:
            erros["retorno"] = str(exc)
        if erros:
            campos = {"contato": self.ent_contato, "nome": self.ent_nome,
                      "descricao": self.txt_desc, "retorno": self.ent_retorno}
            primeiro = None
            for chave in ("contato", "nome", "descricao", "retorno"):
                if chave in erros:
                    self._marcar_erro(campos[chave], erros[chave])
                    primeiro = primeiro or campos[chave]
            primeiro.focus_set()
            self.toast.mostrar("Corrija os campos destacados.", "erro")
            return

        try:
            novo_id = self.db.inserir(
                nome, contato, descricao, lembrete, self._prioridade_do_formulario(),
                lembrete_hora=hora_retorno)
        except Exception as exc:
            self.toast.mostrar(f"Não foi possível salvar: {exc}", "erro", 6000)
            return
        problemas = self.painel_anexos.aplicar(novo_id)

        self.limpar_formulario()
        self.atualizar_tudo()
        if problemas:
            self.toast.mostrar("Registro salvo, mas nem todas as imagens foram anexadas: "
                               + problemas[0], "aviso", 6000)
        else:
            self.toast.mostrar("Registro salvo com sucesso.", "sucesso")
        self.ent_contato.focus_set()

    def _prioridade_do_formulario(self) -> str:
        return PRIORIDADE_URGENTE if self.chk_urgente.get() else PRIORIDADE_NORMAL

    def limpar_formulario(self) -> None:
        self.chk_urgente.deselect()
        self.ent_contato.delete(0, "end")
        self.ent_nome.delete(0, "end")
        self.ent_retorno.delete(0, "end")
        self.ent_retorno.hora.delete(0, "end")
        self.txt_desc.delete("1.0", "end")
        self.painel_anexos.limpar()
        self._limpar_todos_erros()
        self._atualizar_contador()
        self._definir_aviso_dados(self.lbl_aviso_desc, "")

    # --- Coluna lateral: resumo e últimos registros -------------------
    def _montar_lateral(self, lateral) -> None:
        resumo = self._card(lateral)
        resumo.pack(fill="x")
        r = ctk.CTkFrame(resumo, fg_color="transparent")
        r.pack(fill="x", padx=26, pady=22)
        ctk.CTkLabel(
            r, text="Resumo", font=fonte(17, "bold"),
            text_color=T.TEXTO, anchor="w",
        ).pack(anchor="w", pady=(0, 10))
        self.res_hoje = self._linha_resumo(r, "Registradas hoje", T.TEAL)
        self.res_pend = self._linha_resumo(r, "Pendentes", T.AMBAR)
        self.res_aten = self._linha_resumo(r, "Atendidas", T.VERDE)
        self.res_retornos = self._linha_resumo(r, "Retornos a fazer", T.VERMELHO)
        self.res_urgentes = self._linha_resumo(r, "Urgentes pendentes", T.AMBAR)

        recentes = self._card(lateral)
        recentes.pack(fill="both", expand=True, pady=(22, 0))
        interno = ctk.CTkFrame(recentes, fg_color="transparent")
        interno.pack(fill="both", expand=True, padx=26, pady=22)
        ctk.CTkLabel(
            interno, text="Últimos registros", font=fonte(17, "bold"),
            text_color=T.TEXTO, anchor="w",
        ).pack(anchor="w", pady=(0, 8))
        self.lista_recentes = ctk.CTkFrame(interno, fg_color="transparent")
        self.lista_recentes.pack(fill="both", expand=True)

    @staticmethod
    def _linha_resumo(pai, texto: str, cor: str) -> ctk.CTkLabel:
        linha = ctk.CTkFrame(pai, fg_color="transparent")
        linha.pack(fill="x", pady=4)
        ctk.CTkFrame(linha, width=10, height=10, corner_radius=5, fg_color=cor).pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkLabel(
            linha, text=texto, font=fonte(14), text_color=T.TEXTO_SUAVE, anchor="w",
        ).pack(side="left")
        numero = ctk.CTkLabel(
            linha, text="0", font=fonte(22, "bold"), text_color=T.TEXTO,
        )
        numero.pack(side="right")
        return numero

    def atualizar_lateral(self) -> None:
        contagem = self.db.contar_por_status()
        self.res_hoje.configure(text=str(self.db.contar_hoje()))
        self.res_pend.configure(text=str(contagem[STATUS_PENDENTE]))
        self.res_aten.configure(text=str(contagem[STATUS_ATENDIDA]))
        self.res_retornos.configure(text=str(self.db.contar_retornos()))
        self.res_urgentes.configure(text=str(self.db.contar_urgentes()))

        for filho in self.lista_recentes.winfo_children():
            filho.destroy()

        registros = self.db.listar(limite=5)
        if not registros:
            ctk.CTkLabel(
                self.lista_recentes, text="Nenhuma solicitação registrada ainda.",
                font=fonte(14), text_color=T.TEXTO_SUAVE, anchor="w",
            ).pack(anchor="w", pady=10)
            return

        for _rid, data_hora, nome, _contato, descricao, status, _lemb, _prio in registros:
            fundo, cor_texto = cores_status(status)
            linha = ctk.CTkFrame(self.lista_recentes, fg_color="transparent")
            linha.pack(fill="x", pady=6)
            ctk.CTkFrame(
                linha, width=10, height=10, corner_radius=5, fg_color=cor_texto
            ).pack(side="left", padx=(0, 12), anchor="n", pady=6)
            textos = ctk.CTkFrame(linha, fg_color="transparent")
            textos.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                textos, text=resumir(exibir_nome(nome), 30), font=fonte(14, "bold"),
                text_color=T.TEXTO, anchor="w",
            ).pack(anchor="w")
            ctk.CTkLabel(
                textos, text=f"{data_curta(data_hora)}  •  {resumir(descricao, 32)}",
                font=fonte(12), text_color=T.TEXTO_SUAVE, anchor="w",
            ).pack(anchor="w")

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
    def _tag_registro(status: str, lembrete) -> str:
        """Cor da linha: vermelha clara = retorno hoje/atrasado; senão, pelo status."""
        if situacao_retorno(lembrete, status) in ("hoje", "atrasado"):
            return "vencida"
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
        return sorted(registros, key=chaves[coluna], reverse=decrescente)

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

        self.tabela.preencher([
            (str(rid), ("URG" if prio == PRIORIDADE_URGENTE else "",
                        formatar_data(data_hora), exibir_nome(nome), contato,
                        " ".join(descricao.split()), rotulo_retorno(lemb, st, hora=self._horas_retorno.get(rid)),
                        st),
             self._tag_registro(st, lemb))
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
            Pilula(interno, "Urgente", T.VERMELHO_CLARO, T.VERMELHO).pack(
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

    # ==================================================================
    # Utilidades
    # ==================================================================
    def _atualizar_relogio(self) -> None:
        agora = datetime.now()
        self.lbl_hora.configure(text=agora.strftime("%H:%M"))
        self.lbl_data.configure(
            text=f"{DIAS[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]}"
        )
        self.after(20000, self._atualizar_relogio)

    def _ao_fechar(self) -> None:
        """Ao fechar a janela, atualiza o backup do dia."""
        self._salvar_preferencias()
        try:
            self.db.backup_automatico(sobrescrever=True)
        except Exception:
            pass  # não impede o programa de fechar
        self.destroy()

    def _erro_inesperado(self, exc, valor, tb) -> None:
        """Erros não tratados: grava em erros.log e avisa sem fechar o programa."""
        log.error("Erro inesperado", exc_info=(exc, valor, tb))
        try:
            self.toast.mostrar(
                "Ocorreu um erro inesperado. Detalhes gravados em erros.log.", "erro", 7000
            )
        except Exception:
            log.warning("Falha ignorada em _erro_inesperado()", exc_info=True)
