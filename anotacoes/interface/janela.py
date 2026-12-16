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
import os
import re
import tkinter as tk
from datetime import date, datetime
from tkinter import messagebox

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.caminhos import localizar_arquivo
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
from anotacoes.interface.mixins.agenda import AgendaMixin
from anotacoes.interface.mixins.barra_lateral import BarraLateralMixin
from anotacoes.interface.mixins.historico import HistoricoMixin
from anotacoes.interface.mixins.formulario import FormularioMixin
from anotacoes.interface.widgets import instalar_icone_padrao
from anotacoes.interface.widgets import (
    Notificacao,
    fonte,
)
from anotacoes.nucleo import configuracao, inicializacao, registro_log
from anotacoes.nucleo.database import (
    Database,
    caminho_banco,
)
from anotacoes.nucleo.identidade import Identidade, titulo_completo
from anotacoes.nucleo.preferencias import Preferencias
from anotacoes.nucleo.anexos import formatar_tamanho
from anotacoes.nucleo.util import (
    DIAS,
    MESES,
)

from anotacoes.interface.constantes import (  # noqa: F401  (reexportados para quem importa de janela)
    PAG_RESUMO,
    PAG_AGENDA,
    PAG_NOVO,
    PAG_HIST,
    PAG_LIXO,
    PAG_CONTATOS,
    PAG_BACKUP,
    PAG_PAINEL,
    PAG_CONFIG,
    LARGURA_BASE,
    ALTURA_BASE,
    MINIMO_LARGURA,
    MINIMO_ALTURA,
    FILTROS_STATUS,
    PERIODOS,
    COLUNAS_ORDENAVEIS,
)

from anotacoes.nucleo.database import MAX_DESCRICAO, normalizar  # noqa: F401  (usados por testes via janela)

log = logging.getLogger(__name__)




# ======================================================================
# Janela principal
# ======================================================================


class App(FormularioMixin, HistoricoMixin, BarraLateralMixin, ResumoMixin, AtalhosMixin,
          ExportacaoMixin, AtualizacaoMixin, PainelMixin, IdentidadeMixin, PaginasExtrasMixin, PausasMixin, BloqueioMixin,
          ConfiguracoesMixin, ModelosMixin, PrimeiroUsoMixin, ContatosAtivosMixin, AgendaMixin, ctk.CTk):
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
            "cpf": self.ent_cpf.get(),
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
        for campo, valor in ((self.ent_contato, e["contato"]), (self.ent_cpf, e.get("cpf")),
                             (self.ent_nome, e["nome"]), (self.ent_retorno, e["retorno"])):
            if valor:
                campo.insert(0, valor)
        if e.get("hora"):
            self.ent_retorno.hora.insert(0, e["hora"])
        if e["descricao"]:
            self.txt_desc.insert("1.0", e["descricao"])
        self._zerar_desfazer_texto(self.txt_desc)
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
    # Área de conteúdo
    # ==================================================================
    def _montar_area(self) -> None:
        self.area = ctk.CTkFrame(self, fg_color=T.FUNDO, corner_radius=0)
        self.area.grid(row=0, column=1, sticky="nsew")

        self.paginas = {
            PAG_RESUMO: self._criar_pagina_resumo(self.area),
            PAG_AGENDA: self._criar_pagina_agenda(self.area),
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
        elif chave == PAG_AGENDA:
            self._agenda_dia = date.today()
            self.atualizar_agenda()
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
