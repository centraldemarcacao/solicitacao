"""
contatos.py
-----------
Página "Contatos ativos": caderno das ligações e mensagens de WhatsApp com os pacientes em
acompanhamento. Lista de pacientes à esquerda (nome, convênio, tipo de consulta); à direita, a ficha
do paciente escolhido (CPF mascarado, telefone, convênio, tipo de consulta, observação) e, em abas,
o histórico de contatos (quando, tipo, observação) ou as imagens anexadas.

Os dados ficam só neste computador e NÃO são anonimizados (veja nucleo/contatos.py).
"""

import logging
from datetime import datetime

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.anexos import PainelAnexos
from anotacoes.interface.widgets import (
    CaixaBusca,
    DialogoConfirmacao,
    TabelaRegistros,
    alinhar_esquerda,
    centralizar,
    fonte,
    tornar_modal,
)
from anotacoes.nucleo import anexos as na
from anotacoes.nucleo import contatos as nc
from anotacoes.nucleo.database import STATUS_PENDENTE
from anotacoes.nucleo.util import (formatar_cpf, formatar_lembrete, mascarar_cpf, plural,
                                   rotulo_retorno, situacao_retorno)

log = logging.getLogger(__name__)

FORMATO_TELA = "%d/%m/%Y %H:%M"
SEM_TIPO = "Nenhum"                     # opção do seletor de tipo de consulta (campo opcional)
ABA_HISTORICO, ABA_IMAGENS = "Histórico", "Imagens"


def quando_para_tela(quando: str) -> str:
    """'2026-12-04 08:01:14' -> '04/12/2026 08:01' (texto estranho volta como está)."""
    try:
        return datetime.strptime(quando, nc.FORMATO_QUANDO).strftime(FORMATO_TELA)
    except (TypeError, ValueError):
        return quando or ""


def interpretar_quando(texto: str) -> str:
    """'04/12/2026 08:01' (ou só a data, ou vazio = agora) -> '2026-12-04 08:01:00'.
    Levanta ValueError com mensagem em português."""
    texto = " ".join((texto or "").split())
    if not texto:
        return datetime.now().strftime(nc.FORMATO_QUANDO)
    for formato in (FORMATO_TELA, "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato).strftime(nc.FORMATO_QUANDO)
        except ValueError:
            continue
    raise ValueError("Use data e hora assim: 04/12/2026 08:30.")


class ContatosMixin:
    """Requer: self.db, self.toast, self._card, self._cabecalho, self._px, self._ligar_contato."""

    # ==================================================================
    # Página
    # ==================================================================
    def _criar_pagina_contatos(self, pai) -> ctk.CTkFrame:
        pagina = ctk.CTkFrame(pai, fg_color="transparent")
        self._cabecalho(pagina, "Contatos ativos",
                        "Ligações e mensagens de WhatsApp com os pacientes em acompanhamento.")
        card = self._card(pagina)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 30))
        corpo = ctk.CTkFrame(card, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=22, pady=20)
        corpo.grid_columnconfigure(0, weight=2, uniform="contatos")
        corpo.grid_columnconfigure(1, weight=3, uniform="contatos")
        corpo.grid_rowconfigure(0, weight=1)

        # --- esquerda: busca + lista -------------------------------------
        esquerda = ctk.CTkFrame(corpo, fg_color="transparent")
        esquerda.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        barra = ctk.CTkFrame(esquerda, fg_color="transparent")
        barra.pack(fill="x", pady=(0, 10))
        ctk.CTkButton(
            barra, text="+ Novo paciente", height=44, corner_radius=10, font=fonte(14, "bold"),
            fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
            command=self.novo_contato).pack(side="right")
        self.busca_contatos = CaixaBusca(barra, "Buscar nome, CPF ou telefone",
                                         self.atualizar_contatos, largura=260)
        self.busca_contatos.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.lbl_contagem_contatos = ctk.CTkLabel(
            esquerda, text="", font=fonte(12, "bold"), text_color=T.TEXTO_SUAVE, anchor="w")
        self.lbl_contagem_contatos.pack(side="bottom", anchor="w", pady=(8, 0))
        self.tabela_contatos = TabelaRegistros(
            esquerda,
            [("nome", "Nome", 160, True), ("convenio", "Convênio", 90, False),
             ("tipo", "Consulta", 80, False), ("retorno", "Retorno", 80, False)],
            self._px, ao_selecionar=self._escolheu_contato, ao_duplo_clique=lambda _i: self.editar_contato())
        self.tabela_contatos.pack(fill="both", expand=True)

        # --- direita: paciente escolhido + histórico ---------------------
        direita = ctk.CTkFrame(corpo, fg_color=T.SUPERFICIE, corner_radius=12,
                               border_width=1, border_color=T.BORDA)
        direita.grid(row=0, column=1, sticky="nsew")
        topo = ctk.CTkFrame(direita, fg_color="transparent")
        topo.pack(fill="x", padx=20, pady=(18, 4))
        self.lbl_contato_nome = ctk.CTkLabel(topo, text="", font=fonte(20, "bold"),
                                             text_color=T.TEXTO, anchor="w", wraplength=440)
        self.lbl_contato_nome.pack(anchor="w")
        # ficha em duas colunas: cada dado tem um título pequeno e o valor logo abaixo
        grade = ctk.CTkFrame(topo, fg_color="transparent")
        grade.pack(fill="x", pady=(10, 0))
        grade.grid_columnconfigure(0, weight=1, uniform="ficha")
        grade.grid_columnconfigure(1, weight=1, uniform="ficha")
        celula_cpf = self._celula_ficha(grade, "CPF", 0, 0)
        self.lbl_contato_cpf = celula_cpf[0]
        self.btn_cpf = ctk.CTkButton(
            celula_cpf[1], text="Mostrar CPF", width=96, height=24, corner_radius=8,
            font=fonte(12, "bold"), fg_color="transparent", text_color=T.TEAL,
            hover_color=T.TEAL_CLARO, command=self._alternar_cpf)
        self.btn_cpf.pack(side="left", padx=(6, 0))
        self.lbl_contato_tel = self._celula_ficha(grade, "Telefone", 0, 1)[0]
        self.lbl_contato_convenio = self._celula_ficha(grade, "Convênio", 1, 0)[0]
        self.lbl_contato_tipo = self._celula_ficha(grade, "Tipo de consulta", 1, 1)[0]
        self.lbl_contato_retorno = self._celula_ficha(grade, "Retornar em", 2, 0)[0]
        self.lbl_obs_titulo = ctk.CTkLabel(topo, text="OBSERVAÇÃO", font=fonte(11, "bold"),
                                           text_color=T.TEXTO_SUAVE, anchor="w")
        self.lbl_obs_titulo.pack(anchor="w", pady=(10, 0))
        self.lbl_contato_obs = ctk.CTkLabel(topo, text="", font=fonte(13), text_color=T.TEXTO,
                                            anchor="w", wraplength=440)
        self.lbl_contato_obs.pack(anchor="w")
        try:        # várias linhas alinhadas à esquerda (o padrão do rótulo é centralizado)
            self.lbl_contato_obs._label.configure(justify="left")
        except Exception:
            log.debug("Não foi possível alinhar a observação à esquerda", exc_info=True)

        botoes = ctk.CTkFrame(direita, fg_color="transparent")
        botoes.pack(fill="x", padx=20, pady=(8, 10))
        self._botoes_contato = []
        for texto, cor, hover, comando in (
            ("+ Ligação", T.TEAL, T.TEAL_ESCURO, lambda: self.registrar_contato(nc.TIPO_LIGACAO)),
            ("+ WhatsApp", T.VERDE, T.VERDE_HOVER, lambda: self.registrar_contato(nc.TIPO_WHATSAPP)),
        ):
            b = ctk.CTkButton(botoes, text=texto, height=40, width=120, corner_radius=10,
                              font=fonte(13, "bold"), fg_color=cor, hover_color=hover,
                              text_color=T.SOBRE_COR, command=comando)
            b.pack(side="left", padx=(0, 8))
            self._botoes_contato.append(b)
        for texto, comando, perigo in (("Excluir", self.excluir_contato_selecionado, True),
                                       ("Editar", self.editar_contato, False)):
            b = ctk.CTkButton(
                botoes, text=texto, height=40, width=90, corner_radius=10, font=fonte(13, "bold"),
                fg_color="transparent", border_width=2,
                border_color=T.VERMELHO if perigo else T.BORDA_FORTE,
                text_color=T.VERMELHO if perigo else T.TEXTO,
                hover_color=T.VERMELHO_CLARO if perigo else T.FUNDO, command=comando)
            b.pack(side="right", padx=(8, 0))
            self._botoes_contato.append(b)

        self.seg_painel = ctk.CTkSegmentedButton(
            direita, values=[ABA_HISTORICO, ABA_IMAGENS], height=34, font=fonte(13, "bold"),
            command=self._trocar_painel)
        self.seg_painel.pack(fill="x", padx=20, pady=(0, 10))
        self.seg_painel.set(ABA_HISTORICO)
        self.area_painel = ctk.CTkFrame(direita, fg_color="transparent")
        self.area_painel.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        self.painel_anexos_contato = PainelAnexos(
            self.area_painel, self, na.ORIGEM_CONTATO, imediato=True,
            aviso="As imagens ficam só neste computador e saem junto com o paciente, ao excluí-lo.")
        self.tabela_historico = TabelaRegistros(
            self.area_painel,
            [("quando", "Quando", 140, False), ("tipo", "Tipo", 100, False),
             ("obs", "Observação", 260, True)],
            self._px, ao_duplo_clique=self.editar_interacao)
        self.tabela_historico.pack(fill="both", expand=True)

        self._cpf_visivel = False
        self._contato_atual = None
        self._mostrar_contato(None)
        return pagina

    @staticmethod
    def _celula_ficha(pai, titulo: str, linha: int, coluna: int):
        """Título pequeno + valor. Devolve (rótulo do valor, linha onde o valor mora)."""
        celula = ctk.CTkFrame(pai, fg_color="transparent")
        celula.grid(row=linha, column=coluna, sticky="w", padx=(0, 12), pady=(0, 8))
        ctk.CTkLabel(celula, text=titulo.upper(), font=fonte(11, "bold"),
                     text_color=T.TEXTO_SUAVE, anchor="w").pack(anchor="w")
        valor = ctk.CTkFrame(celula, fg_color="transparent")
        valor.pack(anchor="w")
        rotulo = ctk.CTkLabel(valor, text="", font=fonte(14), text_color=T.TEXTO, anchor="w")
        rotulo.pack(side="left")
        return rotulo, valor

    def _trocar_painel(self, aba: str) -> None:
        """Alterna a área de baixo entre o histórico de contatos e as imagens do paciente."""
        self.tabela_historico.pack_forget()
        self.painel_anexos_contato.pack_forget()
        if aba == ABA_IMAGENS:
            self.painel_anexos_contato.pack(fill="x")
        else:
            self.tabela_historico.pack(fill="both", expand=True)

    # ==================================================================
    # Atualização
    # ==================================================================
    def atualizar_contatos(self, selecionar=None) -> None:
        """Recarrega a lista (respeitando a busca) e o painel do paciente escolhido."""
        if not hasattr(self, "tabela_contatos"):
            return
        try:
            linhas = self.db.listar_contatos(self.busca_contatos.get())
        except Exception:
            log.warning("Falha ao listar os contatos", exc_info=True)
            return
        manter = selecionar if selecionar is not None else self._contato_atual
        self.tabela_contatos.preencher([
            (str(c[0]), (c[1] or "Sem nome", c[7] or "—", c[8] or "—",
                         rotulo_retorno(c[9], STATUS_PENDENTE, hora=c[10]) or "—"),
             "vencida" if situacao_retorno(c[9], STATUS_PENDENTE) in ("hoje", "atrasado") else "neutra")
            for c in linhas])
        if linhas:
            self.tabela_contatos.esconder_vazio()
        elif self.busca_contatos.get():
            self.tabela_contatos.mostrar_vazio("Nenhum paciente encontrado",
                                               "Tente outro nome, CPF ou telefone.")
        else:
            self.tabela_contatos.mostrar_vazio("Nenhum paciente cadastrado",
                                               "Use \"+ Novo paciente\" para começar.")
        self.lbl_contagem_contatos.configure(
            text=plural(len(linhas), "paciente", "pacientes"))
        ids = [c[0] for c in linhas]
        if manter in ids:
            self.tabela_contatos.tree.selection_set(str(manter))
            self.tabela_contatos.tree.see(str(manter))
            self._mostrar_contato(manter)
        else:
            self._mostrar_contato(None)

    def _contato_escolhido_id(self):
        sel = self.tabela_contatos.selecionados()
        return int(sel[0]) if sel else None

    def _escolheu_contato(self) -> None:
        escolhido = self._contato_escolhido_id()
        if escolhido != self._contato_atual:
            self._cpf_visivel = False
            self._mostrar_contato(escolhido)

    def _mostrar_contato(self, contato_id) -> None:
        """Preenche o painel da direita (ou o estado 'nenhum paciente escolhido')."""
        self._contato_atual = contato_id
        dados = self.db.obter_contato(contato_id) if contato_id is not None else None
        for b in self._botoes_contato:
            b.configure(state="normal" if dados else "disabled")
        if not dados:
            self._contato_atual = None
            self.lbl_contato_nome.configure(text="Nenhum paciente escolhido")
            for rotulo in (self.lbl_contato_cpf, self.lbl_contato_tel,
                           self.lbl_contato_convenio, self.lbl_contato_tipo,
                           self.lbl_contato_retorno):
                rotulo.configure(text="—", text_color=T.TEXTO_SUAVE)
            self.lbl_contato_obs.configure(text="Escolha um paciente na lista para ver o histórico.",
                                           text_color=T.TEXTO_SUAVE)
            self.btn_cpf.configure(state="disabled", text="Mostrar CPF")
            self.tabela_historico.preencher([])
            self.tabela_historico.mostrar_vazio("Sem paciente escolhido", "O histórico aparece aqui.")
            self.painel_anexos_contato.carregar(None)
            return
        _id, _criado, nome, cpf, telefone, obs, convenio, tipo, retorno, hora_retorno = dados
        situacao = situacao_retorno(retorno, STATUS_PENDENTE)
        texto_retorno = ""
        if retorno:
            texto_retorno = {"hoje": "Hoje", "atrasado": "Atrasado • " + formatar_lembrete(retorno)
                             }.get(situacao, formatar_lembrete(retorno))
            if hora_retorno:
                texto_retorno += f" às {hora_retorno}"
        self.lbl_contato_retorno.configure(
            text=texto_retorno or "Sem retorno marcado",
            text_color=(T.VERMELHO if situacao in ("hoje", "atrasado") else
                        T.TEXTO if retorno else T.TEXTO_SUAVE))
        self.lbl_contato_nome.configure(text=nome or "Sem nome")
        cpf_texto = (formatar_cpf(cpf) if self._cpf_visivel else mascarar_cpf(cpf)) if cpf else ""
        for rotulo, valor in ((self.lbl_contato_cpf, cpf_texto), (self.lbl_contato_tel, telefone),
                              (self.lbl_contato_convenio, convenio), (self.lbl_contato_tipo, tipo)):
            rotulo.configure(text=valor or "Não informado",
                             text_color=T.TEXTO if valor else T.TEXTO_SUAVE)
        self.lbl_contato_obs.configure(text=obs or "Sem observação",
                                       text_color=T.TEXTO if obs else T.TEXTO_SUAVE)
        self.btn_cpf.configure(state="normal" if cpf else "disabled",
                               text="Ocultar CPF" if self._cpf_visivel else "Mostrar CPF")
        self.painel_anexos_contato.carregar(_id)
        historico = self.db.listar_interacoes(_id)
        self.tabela_historico.preencher([
            (str(h[0]), (quando_para_tela(h[1]), h[2], h[3]), "neutra") for h in historico])
        if historico:
            self.tabela_historico.esconder_vazio()
        else:
            self.tabela_historico.mostrar_vazio(
                "Nenhum contato registrado", "Use \"+ Ligação\" ou \"+ WhatsApp\" para anotar.")

    def _alternar_cpf(self) -> None:
        self._cpf_visivel = not self._cpf_visivel
        self._mostrar_contato(self._contato_atual)

    # ==================================================================
    # Ações: paciente
    # ==================================================================
    def novo_contato(self) -> None:
        DialogoContato(self, None, self._salvar_contato)

    def editar_contato(self) -> None:
        escolhido = self._contato_escolhido_id() or self._contato_atual
        dados = self.db.obter_contato(escolhido) if escolhido is not None else None
        if dados:
            DialogoContato(self, dados, self._salvar_contato)

    def _salvar_contato(self, contato_id, nome, cpf, telefone, observacao, anexos=None,
                        convenio="", tipo_consulta="", retorno=None, retorno_hora=None):
        """Grava (novo ou edição). Devolve None se deu certo, ou a mensagem de erro.
        `anexos`: painel de imagens do diálogo (gravadas junto, só se o paciente foi salvo)."""
        if contato_id is None:     # só em cadastro novo (editar não reavisa)
            try:
                _n, cpf_ok, tel_ok, *_r = nc.validar_contato(nome, cpf, telefone, observacao,
                                                          convenio, tipo_consulta)
            except ValueError:
                cpf_ok = tel_ok = ""   # o erro de validação aparece logo abaixo
            if (cpf_ok or tel_ok) and not self.confirmar_duplicidade(
                    cpf_ok, tel_ok, pai=self.focus_get() and self.focus_get().winfo_toplevel(),
                    abrir_anterior=False):
                return "Cadastro não salvo: já existe um com o mesmo CPF ou telefone."
        try:
            if contato_id is None:
                novo = self.db.criar_contato(nome, cpf, telefone, observacao, convenio,
                                             tipo_consulta, retorno, retorno_hora)
            else:
                self.db.atualizar_contato(contato_id, nome, cpf, telefone, observacao,
                                          convenio, tipo_consulta, retorno, retorno_hora)
                novo = contato_id
        except ValueError as exc:
            return str(exc)
        except Exception as exc:
            log.warning("Falha ao salvar o paciente", exc_info=True)
            return f"Não foi possível salvar: {exc}"
        problemas = anexos.aplicar(novo) if anexos is not None else []
        self.painel_anexos_contato.origem_id = None     # força recarregar as imagens do paciente
        self.busca_contatos.entry.delete(0, "end")
        self.atualizar_contatos(selecionar=novo)
        if problemas:
            self.toast.mostrar("Paciente salvo, mas nem todas as imagens foram gravadas: "
                               + problemas[0], "aviso", 6000)
        else:
            self.toast.mostrar("Paciente salvo.", "sucesso")
        return None

    def excluir_contato_selecionado(self) -> None:
        escolhido = self._contato_escolhido_id() or self._contato_atual
        dados = self.db.obter_contato(escolhido) if escolhido is not None else None
        if not dados:
            return
        total = len(self.db.listar_interacoes(escolhido))
        imagens = self.db.contar_anexos(na.ORIGEM_CONTATO, escolhido)
        if not DialogoConfirmacao.perguntar(
                self, "Excluir o paciente?", dados[2] or "Sem nome",
                "O paciente e o histórico de contatos"
                + (f" ({plural(total, 'registro', 'registros')})" if total else "")
                + (f" e {plural(imagens, 'imagem anexada', 'imagens anexadas')}" if imagens else "")
                + " serão apagados de vez. Isso não pode ser desfeito.",
                "Excluir", nome_icone="trash", cor=T.VERMELHO, cor_hover=T.VERMELHO_HOVER,
                cor_clara=T.VERMELHO_CLARO):
            return
        self.db.excluir_contato(escolhido)
        self._contato_atual = None
        self.atualizar_contatos()
        self.toast.mostrar("Paciente excluído.", "info")

    # ==================================================================
    # Ações: histórico de contatos
    # ==================================================================
    def registrar_contato(self, tipo: str) -> None:
        if self._contato_atual is not None:
            DialogoInteracao(self, tipo, None, self._salvar_interacao, None)

    def editar_interacao(self, iid=None) -> None:
        iid = iid if iid is not None else next(iter(self.tabela_historico.selecionados()), None)
        dados = self.db.obter_interacao(int(iid)) if iid is not None else None
        if dados:
            DialogoInteracao(self, dados[2], dados, self._salvar_interacao, self._excluir_interacao)

    def _salvar_interacao(self, interacao_id, tipo, texto_quando, observacao):
        try:
            quando = interpretar_quando(texto_quando)
            if interacao_id is None:
                self.db.registrar_interacao(self._contato_atual, tipo, observacao, quando)
            else:
                self.db.atualizar_interacao(interacao_id, tipo, observacao, quando)
        except ValueError as exc:
            return str(exc)
        except Exception as exc:
            log.warning("Falha ao salvar o contato", exc_info=True)
            return f"Não foi possível salvar: {exc}"
        self.atualizar_contatos(selecionar=self._contato_atual)
        self.toast.mostrar("Contato registrado.", "sucesso")
        return None

    def _excluir_interacao(self, interacao_id) -> None:
        self.db.excluir_interacao(interacao_id)
        self.atualizar_contatos(selecionar=self._contato_atual)
        self.toast.mostrar("Registro do histórico apagado.", "info")


# ----------------------------------------------------------------------
# Janelas
# ----------------------------------------------------------------------
class _JanelaBase(ctk.CTkToplevel):
    def _rotulo(self, pai, texto):
        alinhar_esquerda(ctk.CTkLabel(pai, text=texto, font=fonte(13, "bold"),
                                      text_color=T.TEXTO, anchor="w")).pack(anchor="w", pady=(8, 0))

    @staticmethod
    def _entrada(pai, dica=""):
        e = ctk.CTkEntry(pai, height=42, font=fonte(14), placeholder_text=dica,
                         placeholder_text_color=T.PLACEHOLDER, corner_radius=10, border_width=2,
                         border_color=T.BORDA, fg_color=T.SUPERFICIE, text_color=T.TEXTO)
        e.pack(fill="x", pady=(4, 0))
        return e

    def _caixa(self, pai, altura=96):
        t = ctk.CTkTextbox(pai, height=altura, font=fonte(14), wrap="word", border_width=2,
                           border_color=T.BORDA, corner_radius=10, fg_color=T.SUPERFICIE,
                           text_color=T.TEXTO, undo=True)
        t.pack(fill="x", pady=(4, 0))
        return t

    def _rodape(self, comando_salvar, ao_excluir=None, fixo=False):
        """Aviso de erro + botões. `fixo=True` (chamar ANTES de criar o corpo) prende o rodapé
        embaixo: o corpo encolhe/rola e Salvar/Cancelar nunca ficam cortados."""
        self.lbl_erro = ctk.CTkLabel(self, text="", font=fonte(13, "bold"), text_color=T.VERMELHO,
                                     anchor="w", wraplength=480)
        botoes = ctk.CTkFrame(self, fg_color="transparent")
        if fixo:
            botoes.pack(fill="x", padx=30, pady=(4, 20), side="bottom")
            self.lbl_erro.pack(fill="x", padx=30, side="bottom")
        else:
            self.lbl_erro.pack(fill="x", padx=30)
            botoes.pack(fill="x", padx=30, pady=(4, 20))
        self.btn_salvar = ctk.CTkButton(
            botoes, text="Salvar", width=110, height=42, font=fonte(14, "bold"),
            fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
            command=comando_salvar)
        self.btn_salvar.pack(side="right")
        ctk.CTkButton(botoes, text="Cancelar", width=110, height=42, font=fonte(14, "bold"),
                      fg_color="transparent", text_color=T.TEXTO, border_width=2,
                      border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
                      command=self.destroy).pack(side="right", padx=(0, 10))
        if ao_excluir:
            ctk.CTkButton(botoes, text="Apagar", width=90, height=42, font=fonte(13, "bold"),
                          fg_color="transparent", text_color=T.VERMELHO, hover_color=T.VERMELHO_CLARO,
                          command=ao_excluir).pack(side="left")


class DialogoContato(_JanelaBase):
    """Novo paciente ou edição. `ao_salvar(id, nome, cpf, telefone, observacao, painel_imagens)` devolve None
    (deu certo: a janela fecha) ou o texto do erro."""

    def __init__(self, app, dados, ao_salvar) -> None:
        super().__init__(app, fg_color=T.CARD)
        self._app, self._dados, self._ao_salvar = app, dados, ao_salvar
        self.title("Editar paciente" if dados else "Novo paciente")
        self.resizable(False, False)
        try:
            altura = max(520, min(860, app.winfo_screenheight() - 110))
        except Exception:
            altura = 760
        centralizar(self, app, 560, altura)
        tornar_modal(self, app)
        ctk.CTkFrame(self, fg_color=T.TEAL, height=6, corner_radius=0).pack(fill="x")
        self._rodape(self._salvar, fixo=True)       # primeiro: o corpo rola, o rodapé fica à vista
        rolavel = getattr(ctk, "CTkScrollableFrame", None)
        if rolavel is not None:
            corpo = rolavel(self, fg_color="transparent")
            corpo.pack(fill="both", expand=True, padx=(18, 12), pady=(10, 0))
        else:
            corpo = ctk.CTkFrame(self, fg_color="transparent")
            corpo.pack(fill="both", expand=True, padx=30, pady=(18, 4))
        ctk.CTkLabel(corpo, text="Editar paciente" if dados else "Novo paciente",
                     font=fonte(19, "bold"), text_color=T.TEXTO, anchor="w").pack(anchor="w")
        self._rotulo(corpo, "Nome")
        self.ent_nome = self._entrada(corpo, "Ex.: Maria da Silva")
        self._rotulo(corpo, "CPF")
        self.ent_cpf = self._entrada(corpo, "000.000.000-00")
        self._rotulo(corpo, "Telefone")
        self.ent_tel = self._entrada(corpo, "(85) 99999-0000")
        self._rotulo(corpo, "Convênio")
        self.ent_convenio = self._entrada(corpo, "Ex.: SUS, Unimed, Particular")
        self._rotulo(corpo, "Tipo de consulta")
        self.seg_consulta = ctk.CTkSegmentedButton(
            corpo, values=[SEM_TIPO, *nc.TIPOS_CONSULTA], height=38, font=fonte(13, "bold"))
        self.seg_consulta.pack(fill="x", pady=(4, 0))
        self.seg_consulta.set(SEM_TIPO)
        linha_retorno, self.ent_retorno = app._campo_retorno(corpo)     # data, hora e atalhos
        linha_retorno.pack(fill="x", pady=(12, 0))
        app._ligar_mascara_data(self.ent_retorno)
        self._rotulo(corpo, "Observação")
        self.txt_obs = self._caixa(corpo, 90)
        # em espera: só são gravadas ao clicar em Salvar (Cancelar descarta)
        self.painel_anexos = PainelAnexos(corpo, app, na.ORIGEM_CONTATO, colunas=7)
        self.painel_anexos.pack(fill="x", pady=(4, 0))
        if dados:
            self.painel_anexos.carregar(dados[0])
        if dados:
            self.ent_nome.insert(0, dados[2])
            self.ent_cpf.insert(0, dados[3])
            self.ent_tel.insert(0, dados[4])
            self.txt_obs.insert("1.0", dados[5])
            self.ent_convenio.insert(0, dados[6])
            self.seg_consulta.set(dados[7] or SEM_TIPO)
            if dados[8]:
                self.ent_retorno.insert(0, formatar_lembrete(dados[8]))
                self.ent_retorno.hora.insert(0, dados[9] or "")
        self._retorno_original = self.ent_retorno.get().strip()
        self.ent_cpf.bind("<FocusOut>", lambda _e: self._formatar_cpf(), add="+")
        app._ligar_contato(self.ent_tel)        # máscara de telefone ao sair do campo
        self.after(150, lambda: self.ent_nome.focus_set())

    def _formatar_cpf(self) -> None:
        texto = self.ent_cpf.get().strip()
        novo = formatar_cpf(texto)
        if novo != texto:
            self.ent_cpf.delete(0, "end")
            self.ent_cpf.insert(0, novo)

    def _salvar(self) -> None:
        try:
            # um retorno que já estava atrasado pode continuar assim; data nova não pode ser passada
            retorno, hora = self._app._ler_retorno(
                self.ent_retorno,
                permitir_passado=self.ent_retorno.get().strip() == self._retorno_original)
        except ValueError as exc:
            self.lbl_erro.configure(text=str(exc))
            return
        erro = self._ao_salvar(
            self._dados[0] if self._dados else None, self.ent_nome.get(), self.ent_cpf.get(),
            self.ent_tel.get(), self.txt_obs.get("1.0", "end"), self.painel_anexos,
            convenio=self.ent_convenio.get(),
            tipo_consulta="" if self.seg_consulta.get() in (SEM_TIPO, "") else self.seg_consulta.get(),
            retorno=retorno, retorno_hora=hora)
        if erro:
            self.lbl_erro.configure(text=erro)
        else:
            self.destroy()


class DialogoInteracao(_JanelaBase):
    """Anotar (ou editar) uma ligação/WhatsApp. `dados` = linha de obter_interacao ou None.
    `ao_salvar(id, tipo, texto_quando, observacao)` devolve None ou o erro."""

    def __init__(self, app, tipo, dados, ao_salvar, ao_excluir) -> None:
        super().__init__(app, fg_color=T.CARD)
        self._dados, self._ao_salvar, self._ao_excluir = dados, ao_salvar, ao_excluir
        self.title("Editar contato" if dados else "Novo contato")
        self.resizable(False, False)
        centralizar(self, app, 500, 470)
        tornar_modal(self, app)
        ctk.CTkFrame(self, fg_color=T.TEAL, height=6, corner_radius=0).pack(fill="x")
        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=30, pady=(18, 4))
        ctk.CTkLabel(corpo, text="Editar contato" if dados else "Anotar contato",
                     font=fonte(19, "bold"), text_color=T.TEXTO, anchor="w").pack(anchor="w")
        self._rotulo(corpo, "Tipo")
        self.seg_tipo = ctk.CTkSegmentedButton(corpo, values=list(nc.TIPOS_CONTATO), height=40,
                                               font=fonte(13, "bold"))
        self.seg_tipo.pack(fill="x", pady=(4, 0))
        self.seg_tipo.set(tipo)
        self._rotulo(corpo, "Data e hora (deixe como está para usar agora)")
        self.ent_quando = self._entrada(corpo, "04/12/2026 08:30")
        self.ent_quando.insert(0, quando_para_tela(dados[1]) if dados
                               else datetime.now().strftime(FORMATO_TELA))
        self._rotulo(corpo, "Observação")
        self.txt_obs = self._caixa(corpo, 110)
        if dados:
            self.txt_obs.insert("1.0", dados[3])
        self._rodape(self._salvar, self._apagar if ao_excluir and dados else None)
        self.after(150, lambda: self.txt_obs.focus_set())

    def _salvar(self) -> None:
        erro = self._ao_salvar(self._dados[0] if self._dados else None, self.seg_tipo.get(),
                               self.ent_quando.get(), self.txt_obs.get("1.0", "end"))
        if erro:
            self.lbl_erro.configure(text=erro)
        else:
            self.destroy()

    def _apagar(self) -> None:
        self._ao_excluir(self._dados[0])
        self.destroy()
