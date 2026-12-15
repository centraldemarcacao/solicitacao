"""
configuracoes.py
----------------
Página "Configurações" (engrenagem no rodapé do menu ou Ctrl + ,):

  - Segurança: PIN, bloqueio por inatividade e criptografia dos backups
    (veja mixins/bloqueio.py e nucleo/seguranca.py).
  - Recursos: chaves liga/desliga das funcionalidades opcionais (nucleo/recursos.py) e o
    tempo-limite do alerta de urgente parado.
  - Diagnóstico: versão, pastas, estado dos recursos e teste da conexão de atualização.
    Os testes rodam em segundo plano.
"""

import logging
import os
import queue
import threading
from tkinter import filedialog

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.icons import icone
from anotacoes.interface.widgets import DialogoConfirmacao, alinhar_esquerda, fonte
from anotacoes.nucleo import certificados, diagnostico, inicializacao, lgpd, seguranca
from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.configuracao import anonimizacao_travada, origens_de_atualizacao
from anotacoes.nucleo.util import plural

log = logging.getLogger(__name__)

ABAS = ("Segurança", "Recursos", "Backup", "Diagnóstico")
ROTULOS_LIMITE = {h: (f"{h} hora" if h == 1 else f"{h} horas") for h in rec.LIMITES_URGENTE}
ROTULOS_BLOQUEIO = {m: (f"{m} minuto" if m == 1 else f"{m} minutos")
                    for m in seguranca.OPCOES_BLOQUEIO}
_ICONE_ESTADO = {diagnostico.OK: ("check_circle", "VERDE"), diagnostico.AVISO: ("warning", "AMBAR"),
                 diagnostico.ERRO: ("warning", "VERMELHO"), diagnostico.PULADO: ("clock", "TEXTO_SUAVE")}


class ConfiguracoesMixin:
    """Requer: self.db, self.seguranca, self.toast, self.after, self._card, self._cabecalho,
    self.bloquear, self.abrir_dialogo_pin, self.alternar_criptografia_backups,
    self.definir_bloqueio_minutos."""

    # ==================================================================
    # Página
    # ==================================================================
    def _criar_pagina_config(self, pai) -> ctk.CTkFrame:
        pagina = ctk.CTkFrame(pai, fg_color="transparent")
        self._cabecalho(pagina, "Configurações",
                        "Segurança e privacidade, recursos, backup e diagnóstico do programa.")
        card = self._card(pagina)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 30))
        self._fila_diag = queue.Queue()
        self._diag_rodando = False

        self.abas_config = ctk.CTkSegmentedButton(
            card, values=list(ABAS), height=40, font=fonte(13, "bold"),
            selected_color=T.SEG_SELECIONADO, selected_hover_color=T.SEG_SELECIONADO,
            unselected_color=T.TEAL_CLARO, unselected_hover_color=T.TEAL_BORDA,
            text_color=T.TEXTO, fg_color=T.TEAL_CLARO, command=self._trocar_aba_config)
        self.abas_config.set(ABAS[0])
        self.abas_config.pack(anchor="w", padx=24, pady=(20, 10))

        self._aba_seguranca = ctk.CTkFrame(card, fg_color="transparent")
        self._aba_diagnostico = ctk.CTkFrame(card, fg_color="transparent")
        self._montar_aba_seguranca(self._aba_seguranca)
        self._montar_aba_diagnostico(self._aba_diagnostico)
        self._aba_recursos = ctk.CTkFrame(card, fg_color="transparent")
        self._montar_aba_recursos(self._aba_recursos)
        self._aba_backup = self._criar_pagina_backup(card, incorporada=True)
        self._abas_config = {"Segurança": self._aba_seguranca, "Recursos": self._aba_recursos,
                             "Backup": self._aba_backup,
                             "Diagnóstico": self._aba_diagnostico}
        self._aba_seguranca.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        return pagina

    def _trocar_aba_config(self, aba: str) -> None:
        for quadro in self._abas_config.values():
            quadro.pack_forget()
        self._abas_config.get(aba, self._aba_seguranca).pack(
            fill="both", expand=True, padx=24, pady=(0, 18))
        self.atualizar_config()

    def abrir_aba_config(self, aba: str) -> None:
        """Seleciona uma aba de Configurações (usado pelo atalho de Backup)."""
        self.abas_config.set(aba)
        self._trocar_aba_config(aba)

    def atualizar_config(self) -> None:
        """Atualiza os dados mostrados nas duas abas (chamado ao abrir a página)."""
        if not hasattr(self, "lbl_pin_estado"):
            return
        try:
            self._atualizar_aba_seguranca()
            self._atualizar_aba_recursos()
            self._atualizar_aba_diagnostico()
            aba = self.abas_config.get()
            if aba == "Backup":
                self.atualizar_backups()
        except Exception:
            pass   # a página pode estar sendo recriada (troca de tema)

    # ==================================================================
    # Aba Recursos (chaves liga/desliga)
    # ==================================================================
    def _montar_aba_recursos(self, aba) -> None:
        ctk.CTkLabel(aba, text="Recursos do programa", font=fonte(16, "bold"), text_color=T.TEXTO,
                     anchor="w").pack(anchor="w")
        alinhar_esquerda(ctk.CTkLabel(
            aba, text="Ligue ou desligue funcionalidades opcionais. A escolha vale para este "
                      "computador e fica guardada nas preferências.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=780,
        )).pack(anchor="w", pady=(4, 10))
        self._sw_recursos = {}
        for r in rec.RECURSOS:
            sw = ctk.CTkSwitch(
                aba, text=r.titulo, font=fonte(14, "bold"), text_color=T.TEXTO,
                progress_color=T.TEAL,
                command=lambda c=r.chave: self.definir_recurso(c, bool(self._sw_recursos[c].get())))
            sw.pack(anchor="w", pady=(10, 0))
            alinhar_esquerda(ctk.CTkLabel(
                aba, text=r.descricao, font=fonte(12), text_color=T.TEXTO_SUAVE, anchor="w",
                wraplength=760)).pack(anchor="w", padx=(46, 0))
            self._sw_recursos[r.chave] = sw
        linha = ctk.CTkFrame(aba, fg_color="transparent")
        linha.pack(anchor="w", pady=(20, 0))
        ctk.CTkLabel(linha, text="Alertar urgente pendente depois de", font=fonte(14),
                     text_color=T.TEXTO).pack(side="left")
        self.menu_limite_urgente = ctk.CTkOptionMenu(
            linha, values=list(ROTULOS_LIMITE.values()), width=130, height=38, font=fonte(13),
            dropdown_font=fonte(13), fg_color=T.TEAL_CLARO, text_color=T.TEXTO,
            button_color=T.TEAL, button_hover_color=T.TEAL_ESCURO,
            dropdown_fg_color=T.SUPERFICIE, dropdown_text_color=T.TEXTO,
            dropdown_hover_color=T.TEAL_CLARO, command=self._ao_escolher_limite_urgente)
        self.menu_limite_urgente.pack(side="left", padx=10)
        ctk.CTkLabel(linha, text="sem atendimento", font=fonte(14), text_color=T.TEXTO).pack(side="left")
        self.lbl_limite_info = ctk.CTkLabel(aba, text="", font=fonte(12), text_color=T.TEXTO_SUAVE,
                                            anchor="w", wraplength=780)
        self.lbl_limite_info.pack(anchor="w", pady=(4, 0))

    def _atualizar_aba_recursos(self) -> None:
        for chave, sw in self._sw_recursos.items():
            (sw.select if self.prefs.recurso(chave) else sw.deselect)()
        self.menu_limite_urgente.set(ROTULOS_LIMITE[self.prefs.urgente_limite_horas])
        alerta = self.prefs.recurso(rec.ALERTA_URGENTE)
        self.menu_limite_urgente.configure(state="normal" if alerta else "disabled")
        self.lbl_limite_info.configure(
            text="O programa lembra de novo a cada intervalo igual a esse tempo, enquanto a "
                 "solicitação seguir pendente." if alerta else
                 "Ligue o \"Alerta de urgente parado\" para usar o tempo-limite.")

    def definir_recurso(self, chave: str, ativo: bool) -> None:
        """Liga/desliga uma funcionalidade, grava e atualiza as telas que dependem dela."""
        try:
            self.prefs.definir_recurso(chave, ativo)
        except KeyError:
            return
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar a preferência.", "erro")
        if chave == rec.ALERTAS_PAUSA:
            self._atualizar_botao_pausas()
        if chave == rec.MODELOS_BALOES:
            try:
                self._montar_modelos()
            except Exception:
                log.debug("Falha ao refazer os balões de modelos", exc_info=True)
        if chave == rec.ALERTA_URGENTE:
            self._urgentes_cache = (None, [])
            self._urgentes_avisados.clear()
        self._atualizar_aba_recursos()
        for atualizar in ("atualizar_historico", "atualizar_resumo"):
            try:
                getattr(self, atualizar)()
            except Exception:
                log.debug("Falha ao atualizar a tela após mudar um recurso", exc_info=True)

    def _ao_escolher_limite_urgente(self, rotulo: str) -> None:
        horas = next((h for h, r in ROTULOS_LIMITE.items() if r == rotulo), None)
        if horas is None:
            return
        self.prefs.urgente_limite_horas = horas
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar a preferência.", "erro")
        self._urgentes_avisados.clear()      # o novo limite vale já para os próximos avisos
        self._urgentes_cache = (None, [])
        self.atualizar_resumo()

    # ==================================================================
    # Aba Segurança
    # ==================================================================
    @staticmethod
    def _botao(pai, texto, comando, destaque=False, **kw):
        if destaque:
            return ctk.CTkButton(pai, text=texto, height=40, corner_radius=10, font=fonte(13, "bold"),
                                 fg_color=T.TEAL, hover_color=T.TEAL_ESCURO, text_color=T.SOBRE_COR,
                                 command=comando, **kw)
        return ctk.CTkButton(pai, text=texto, height=40, corner_radius=10, font=fonte(13, "bold"),
                             fg_color="transparent", text_color=T.TEXTO, border_width=2,
                             border_color=T.BORDA_FORTE, hover_color=T.FUNDO, command=comando, **kw)

    def _montar_aba_seguranca(self, aba) -> None:
        ctk.CTkLabel(aba, text="Proteção por PIN", font=fonte(16, "bold"), text_color=T.TEXTO,
                     anchor="w").pack(anchor="w")
        self.lbl_pin_estado = ctk.CTkLabel(aba, text="", font=fonte(14, "bold"), anchor="w")
        self.lbl_pin_estado.pack(anchor="w", pady=(4, 0))
        alinhar_esquerda(ctk.CTkLabel(
            aba, text="O PIN bloqueia a tela ao abrir e depois de um tempo sem uso, e é a senha "
                      "dos backups criptografados. O arquivo do banco em uso continua legível para "
                      "quem tiver acesso à pasta do programa: use também a senha do Windows.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=780,
        )).pack(anchor="w", pady=(4, 12))

        botoes = ctk.CTkFrame(aba, fg_color="transparent")
        botoes.pack(anchor="w")
        self.btn_pin_ativar = self._botao(botoes, "Ativar PIN", lambda: self.abrir_dialogo_pin("criar"),
                                          destaque=True)
        self.btn_pin_alterar = self._botao(botoes, "Alterar PIN", lambda: self.abrir_dialogo_pin("alterar"))
        self.btn_pin_remover = self._botao(botoes, "Remover PIN", lambda: self.abrir_dialogo_pin("desativar"))
        self.btn_pin_bloquear = self._botao(botoes, "Bloquear agora", self.bloquear)
        self._botoes_pin = (self.btn_pin_ativar, self.btn_pin_alterar, self.btn_pin_remover,
                            self.btn_pin_bloquear)

        self.grp_pin_opcoes = ctk.CTkFrame(aba, fg_color="transparent")
        linha = ctk.CTkFrame(self.grp_pin_opcoes, fg_color="transparent")
        linha.pack(anchor="w", pady=(18, 0))
        ctk.CTkLabel(linha, text="Bloquear depois de", font=fonte(14), text_color=T.TEXTO).pack(side="left")
        self.menu_bloqueio = ctk.CTkOptionMenu(
            linha, values=list(ROTULOS_BLOQUEIO.values()), width=140, height=38, font=fonte(13),
            dropdown_font=fonte(13), fg_color=T.TEAL_CLARO, text_color=T.TEXTO,
            button_color=T.TEAL, button_hover_color=T.TEAL_ESCURO,
            dropdown_fg_color=T.SUPERFICIE, dropdown_text_color=T.TEXTO,
            dropdown_hover_color=T.TEAL_CLARO, command=self._ao_escolher_bloqueio)
        self.menu_bloqueio.pack(side="left", padx=10)
        ctk.CTkLabel(linha, text="sem uso", font=fonte(14), text_color=T.TEXTO).pack(side="left")
        self.chk_backup_cripto = ctk.CTkCheckBox(
            self.grp_pin_opcoes, text="Criptografar os backups (AES-256) com o PIN",
            font=fonte(14), text_color=T.TEXTO, fg_color=T.TEAL, hover_color=T.TEAL_ESCURO,
            border_color=T.BORDA_FORTE, checkmark_color=T.SOBRE_COR,
            command=lambda: self.alternar_criptografia_backups(bool(self.chk_backup_cripto.get())))
        self.chk_backup_cripto.pack(anchor="w", pady=(16, 0))
        self.lbl_cripto_info = ctk.CTkLabel(self.grp_pin_opcoes, text="", font=fonte(12),
                                            text_color=T.TEXTO_SUAVE, anchor="w", wraplength=780)
        self.lbl_cripto_info.pack(anchor="w", pady=(4, 0))
        self._montar_privacidade(aba)
        ctk.CTkLabel(
            aba, text="Esqueceu o PIN? Veja docs/personalizar-e-seguranca.md. Sem a senha, backups criptografados "
                      "não podem ser abertos.", font=fonte(12), text_color=T.TEXTO_SUAVE,
            anchor="w").pack(side="bottom", anchor="w")

    def _montar_privacidade(self, aba) -> None:
        """Seção "Privacidade (LGPD)": como a anonimização das solicitações atendidas age."""
        self.grp_privacidade = ctk.CTkFrame(aba, fg_color="transparent")
        ctk.CTkLabel(self.grp_privacidade, text="Privacidade (LGPD)", font=fonte(16, "bold"),
                     text_color=T.TEXTO, anchor="w").pack(anchor="w")
        self.sw_lgpd = ctk.CTkSwitch(
            self.grp_privacidade, text="Anonimização ligada", font=fonte(14, "bold"),
            text_color=T.TEXTO, progress_color=T.TEAL,
            command=lambda: self.definir_anonimizacao(bool(self.sw_lgpd.get())))
        self.sw_lgpd.pack(anchor="w", pady=(6, 4))
        self.lbl_lgpd_chave = ctk.CTkLabel(self.grp_privacidade, text="", font=fonte(12, "bold"),
                                           anchor="w", wraplength=780)
        self.lbl_lgpd_chave.pack(anchor="w", pady=(0, 6))
        alinhar_esquerda(ctk.CTkLabel(
            self.grp_privacidade,
            text="Ao marcar uma solicitação como Atendida, o programa apaga o nome e o contato e "
                 "remove da descrição CPF, telefones, e-mails, números de documento e nomes de "
                 "pessoas, também nos backups. Os dados ficam somente neste computador. "
                 "A limpeza do texto digitado é automática e não substitui o cuidado de não "
                 "escrever dados pessoais na descrição.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w", wraplength=780,
        )).pack(anchor="w", pady=(4, 8))
        self.chk_lgpd_apagar = ctk.CTkCheckBox(
            self.grp_privacidade,
            text="Apagar também o texto da descrição ao atender (mais seguro)",
            font=fonte(14), text_color=T.TEXTO, fg_color=T.TEAL, hover_color=T.TEAL_ESCURO,
            border_color=T.BORDA_FORTE, checkmark_color=T.SOBRE_COR,
            command=lambda: self.definir_modo_descricao(bool(self.chk_lgpd_apagar.get())))
        self.chk_lgpd_apagar.pack(anchor="w")
        self.lbl_lgpd_info = ctk.CTkLabel(self.grp_privacidade, text="", font=fonte(12),
                                          text_color=T.TEXTO_SUAVE, anchor="w", wraplength=780)
        self.lbl_lgpd_info.pack(anchor="w", pady=(4, 0))

    def definir_anonimizacao(self, ativa: bool) -> None:
        """Liga/desliga a anonimização em todo o programa (com confirmação)."""
        if anonimizacao_travada() is not None or ativa == self.db.anonimizar:
            self.atualizar_config()
            return
        if ativa:
            pendentes = self.db.contar_atendidos_identificaveis()
            detalhe = ("Nada precisa ser apagado agora." if not pendentes else
                       f"{plural(pendentes, 'registro atendido', 'registros atendidos')} que ainda "
                       "guardam dados do paciente serão anonimizados AGORA, de forma definitiva.")
            if not DialogoConfirmacao.perguntar(
                    self, "Ligar a anonimização?", "LGPD", detalhe, "Ligar",
                    nome_icone="check_circle", cor=T.VERDE, cor_hover=T.VERDE_HOVER,
                    cor_clara=T.VERDE_CLARO):
                self.atualizar_config()
                return
        else:
            if not DialogoConfirmacao.perguntar(
                    self, "Desligar a anonimização?", "Atenção: LGPD",
                    "Com a chave desligada, ao marcar como Atendida o nome, o contato e a descrição "
                    "FICAM guardados neste computador. Só desligue com autorização do responsável "
                    "pela LGPD da instituição. O que já foi anonimizado não volta.",
                    "Desligar mesmo assim", nome_icone="warning", cor=T.AMBAR,
                    cor_hover=T.AMBAR_HOVER, cor_clara=T.AMBAR_CLARO):
                self.atualizar_config()
                return
        try:
            total = self.db.definir_anonimizacao(ativa)
        except Exception as exc:
            self.toast.mostrar(f"Não foi possível alterar: {exc}", "erro", 6000)
            self.atualizar_config()
            return
        self.prefs.lgpd_anonimizar = ativa
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar a preferência (pasta sem permissão?).",
                               "erro", 6000)
        if ativa:
            self.toast.mostrar(
                "Anonimização ligada." + (f" {plural(total, 'registro anonimizado', 'registros anonimizados')}."
                                          if total else ""), "sucesso", 5000)
        else:
            self.toast.mostrar("Anonimização DESLIGADA: os atendidos manterão os dados.", "aviso", 6000)
        self.atualizar_tudo()
        self.atualizar_config()

    def definir_modo_descricao(self, apagar: bool) -> None:
        """Liga/desliga o apagamento total da descrição nas próximas anonimizações."""
        modo = lgpd.MODO_APAGAR if apagar else lgpd.MODO_LIMPAR
        self.prefs.lgpd_modo_descricao = modo
        self.db.modo_descricao = modo
        if not self.prefs.salvar():
            self.toast.mostrar("Não foi possível gravar a preferência (pasta sem permissão?).",
                               "erro", 6000)
        self.toast.mostrar(
            "A descrição será apagada por inteiro ao atender." if apagar else
            "Ao atender, só os dados pessoais da descrição serão removidos.", "sucesso", 4500)
        self.atualizar_config()

    def _atualizar_aba_seguranca(self) -> None:
        ativa = self.seguranca.ativa
        self.lbl_pin_estado.configure(text="Ativada" if ativa else "Desativada",
                                      text_color=T.VERDE if ativa else T.TEXTO)
        for botao in self._botoes_pin:
            botao.pack_forget()
        if ativa:
            for botao in (self.btn_pin_alterar, self.btn_pin_remover, self.btn_pin_bloquear):
                botao.pack(side="left", padx=(0, 10))
            self.grp_pin_opcoes.pack(anchor="w", fill="x")
        else:
            self.btn_pin_ativar.pack(side="left")
            self.grp_pin_opcoes.pack_forget()
        self.menu_bloqueio.set(ROTULOS_BLOQUEIO[self.seguranca.bloqueio_minutos])
        ligada = self.db.anonimizar
        travada = anonimizacao_travada()
        (self.sw_lgpd.select if ligada else self.sw_lgpd.deselect)()
        self.sw_lgpd.configure(text="Anonimização ligada" if ligada else "Anonimização DESLIGADA",
                               state="disabled" if travada is not None else "normal")
        self.chk_lgpd_apagar.configure(state="normal" if ligada else "disabled")
        if travada is not None:
            self.lbl_lgpd_chave.configure(
                text="Definido pela TI (configuracao.json): não pode ser alterado aqui.",
                text_color=T.TEXTO_SUAVE)
        elif ligada:
            self.lbl_lgpd_chave.configure(text="", text_color=T.TEXTO_SUAVE)
        else:
            self.lbl_lgpd_chave.configure(
                text="Atenção: com a chave desligada, os atendidos mantêm nome, contato e descrição.",
                text_color=T.AMBAR)
        apagar = self.prefs.lgpd_modo_descricao == lgpd.MODO_APAGAR
        (self.chk_lgpd_apagar.select if apagar else self.chk_lgpd_apagar.deselect)()
        total = self.db.contar_anonimizados()
        self.lbl_lgpd_info.configure(
            text=f"{plural(total, 'solicitação já anonimizada', 'solicitações já anonimizadas')} "
                 "neste computador.")
        self.grp_privacidade.pack_forget()          # sempre depois das opções do PIN
        self.grp_privacidade.pack(anchor="w", fill="x", pady=(22, 0))
        disponivel = seguranca.criptografia_disponivel()
        (self.chk_backup_cripto.select if self.seguranca.criptografar_backups
         else self.chk_backup_cripto.deselect)()
        self.chk_backup_cripto.configure(state="normal" if disponivel else "disabled")
        self.lbl_cripto_info.configure(
            text="Backups novos saem criptografados (.dbx); só abrem com a senha usada ao criá-los."
            if self.seguranca.criptografar_backups else
            "Backups sem criptografia podem ser lidos por quem copiar a pasta de backups."
            if disponivel else "A criptografia não está disponível neste computador.")

    def _ao_escolher_bloqueio(self, rotulo: str) -> None:
        minutos = next((m for m, r in ROTULOS_BLOQUEIO.items() if r == rotulo), None)
        if minutos:
            self.definir_bloqueio_minutos(minutos)

    # ==================================================================
    # Aba Diagnóstico
    # ==================================================================
    def _montar_aba_diagnostico(self, aba) -> None:
        self.quadro_info = ctk.CTkFrame(aba, fg_color="transparent")
        self.quadro_info.pack(fill="x")
        barra = ctk.CTkFrame(aba, fg_color="transparent")
        barra.pack(fill="x", pady=(14, 8))
        self.btn_testar = self._botao(barra, "Testar conexão", self.testar_conexoes, destaque=True)
        self.btn_testar.pack(side="left")
        self._botao(barra, "Importar certificado da rede", self.importar_certificado_rede).pack(
            side="left", padx=(10, 0))
        self._botao(barra, "Atualizar de arquivo", self.atualizar_de_arquivo).pack(
            side="left", padx=(10, 0))
        self.lbl_testando = ctk.CTkLabel(barra, text="", font=fonte(13), text_color=T.TEXTO_SUAVE)
        self.lbl_testando.pack(side="left", padx=14)
        self.quadro_testes = ctk.CTkFrame(aba, fg_color="transparent")
        self.quadro_testes.pack(fill="x")

    def _atualizar_aba_diagnostico(self) -> None:
        for filho in self.quadro_info.winfo_children():
            filho.destroy()
        inicio = inicializacao.ativo() if inicializacao.suportado() else None
        linhas = diagnostico.linhas_informacao(
            T.VERSAO, self.db.caminho, self.db.pasta_backups(), self.seguranca.ativa,
            inicio, seguranca.criptografia_disponivel())
        self.quadro_info.grid_columnconfigure(1, weight=1)
        for i, (rotulo, valor) in enumerate(linhas):
            ctk.CTkLabel(self.quadro_info, text=rotulo, font=fonte(13, "bold"), text_color=T.TEXTO,
                         anchor="w", width=190).grid(row=i, column=0, sticky="w", pady=1)
            ctk.CTkLabel(self.quadro_info, text=valor, font=fonte(13), text_color=T.TEXTO_SUAVE,
                         anchor="w", wraplength=560).grid(
                row=i, column=1, sticky="w", padx=(10, 0), pady=1)

    def importar_certificado_rede(self) -> None:
        """Para redes que inspecionam a conexão segura: o certificado raiz da instituição
        (fornecido pela TI) passa a ser aceito. A verificação continua ligada."""
        caminho = filedialog.askopenfilename(
            parent=self, title="Escolher o certificado raiz da rede",
            filetypes=[("Certificados", "*.pem *.crt *.cer"), ("Todos os arquivos", "*.*")])
        if not caminho:
            return
        try:
            _destino, novos, total = certificados.importar_certificado_detalhe(
                caminho, os.path.dirname(self.db.caminho))
        except ValueError as exc:
            self.toast.mostrar(str(exc), "erro", 7000)
            return
        if novos:
            texto = (f"Certificado adicionado ({total} na lista). "
                     "Clique em \"Testar conexão\" para conferir.")
        else:
            texto = f"Esse certificado já estava na lista ({total}). Nada foi alterado."
        self.toast.mostrar(texto, "sucesso", 5500)

    # --- Teste de conexão (em segundo plano) -------------------------------------
    def testar_conexoes(self) -> None:
        if self._diag_rodando:
            return
        self._diag_rodando = True
        self.btn_testar.configure(state="disabled")
        self.lbl_testando.configure(text="Testando...")
        for filho in self.quadro_testes.winfo_children():
            filho.destroy()
        o = origens_de_atualizacao()

        def tarefa():
            try:
                for resultado in diagnostico.verificar_tudo(o["repositorio"], o["pasta"],
                                                            o["github"]):
                    self._fila_diag.put(resultado)
            except Exception as exc:      # nunca deixa o botão preso
                self._fila_diag.put(diagnostico.Resultado("Teste", diagnostico.ERRO, str(exc)))
            self._fila_diag.put(None)

        threading.Thread(target=tarefa, daemon=True).start()
        self.after(200, self._sondar_diagnostico)

    def _sondar_diagnostico(self) -> None:
        terminou = False
        try:
            while True:
                item = self._fila_diag.get_nowait()
                if item is None:
                    terminou = True
                    break
                self._mostrar_resultado(item)
        except queue.Empty:
            pass
        if not terminou:
            self.after(200, self._sondar_diagnostico)
            return
        self._diag_rodando = False
        self.btn_testar.configure(state="normal")
        self.lbl_testando.configure(text="")

    def _mostrar_resultado(self, r) -> None:
        nome_icone, nome_cor = _ICONE_ESTADO.get(r.estado, _ICONE_ESTADO[diagnostico.ERRO])
        cor = getattr(T, nome_cor)
        linha = ctk.CTkFrame(self.quadro_testes, fg_color="transparent")
        linha.pack(fill="x", pady=3)
        ctk.CTkLabel(linha, text="", image=icone(nome_icone, cor, 20)).pack(side="left", anchor="n",
                                                                          padx=(0, 10))
        textos = ctk.CTkFrame(linha, fg_color="transparent")
        textos.pack(side="left", fill="x", expand=True)
        tempo = f"  ({r.ms} ms)" if r.ms and r.estado in (diagnostico.OK, diagnostico.AVISO) else ""
        ctk.CTkLabel(textos, text=r.nome + tempo, font=fonte(14, "bold"), text_color=T.TEXTO,
                     anchor="w").pack(anchor="w")
        alinhar_esquerda(ctk.CTkLabel(textos, text=r.mensagem, font=fonte(13), text_color=cor,
                                      anchor="w", wraplength=700)).pack(anchor="w")
