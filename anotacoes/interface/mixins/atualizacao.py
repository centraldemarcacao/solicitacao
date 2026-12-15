"""
atualizacao.py
--------------
Parte da interface responsável pela atualização automática (veja anotacoes/atualizacao/updater.py).

A consulta e o download rodam em segundo plano; a janela nunca trava.
Origens (veja nucleo/configuracao.py): pasta de rede (sem internet nem certificado) e GitHub.
Falhas na verificação automática são silenciosas e NUNCA impedem o uso do programa (rede
institucional pode bloquear o GitHub ou ter o certificado vencido); a consulta se repete a
cada poucas horas, então volta a funcionar sozinha quando a TI corrige a rede. Na verificação
manual, o motivo é mostrado.
"""

import logging
import os
import queue
import sys
import threading
from tkinter import filedialog

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.atualizacao import updater
from anotacoes.nucleo import configuracao, instancia
from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.configuracao import origens_de_atualizacao
from anotacoes.interface.widgets import DialogoConfirmacao, centralizar, fonte, tornar_modal

log = logging.getLogger(__name__)

INTERVALO_VERIFICACAO_MS = 6 * 60 * 60 * 1000     # reconsulta a cada 6 horas com o programa aberto


def atualizacao_configurada() -> bool:
    o = origens_de_atualizacao()
    return bool(o["pasta"] or (o["github"] and o["repositorio"]))


class AtualizacaoMixin:
    """Requer: self.db, self.toast, self.after, self.destroy."""

    def _iniciar_atualizacao(self) -> None:
        self._fila_atualizacao = queue.Queue()
        self._atualizando = False
        self._cancelar_download = threading.Event()
        try:
            updater.limpar_restos()
        except Exception:
            log.warning("Falha ignorada em _iniciar_atualizacao()", exc_info=True)
        if updater.ficou_pendente():
            self.after(2500, lambda: self.toast.mostrar(
                "A última atualização não foi aplicada. Peça à TI para copiar o novo .exe por "
                "cima do atual (veja atualizacao.log).", "aviso", 12000))
        if atualizacao_configurada() and configuracao.booleano("atualizacao_automatica", True):
            self.after(4000, self._verificar_automatica)
            self.after(INTERVALO_VERIFICACAO_MS, self._reverificar_periodicamente)

    def _reverificar_periodicamente(self) -> None:
        """Nova consulta silenciosa de tempos em tempos (a rede/certificado pode ter sido
        consertado desde a última falha)."""
        try:
            self._verificar_automatica()
        finally:
            self.after(INTERVALO_VERIFICACAO_MS, self._reverificar_periodicamente)

    def _verificar_automatica(self) -> None:
        """Consulta silenciosa, só com a chave "Procurar atualizações sozinho" ligada (Recursos)."""
        if self.prefs.recurso(rec.ATUALIZACAO_AUTOMATICA):
            self._verificar_atualizacao(manual=False)

    # --- Verificação ----------------------------------------------------
    def verificar_atualizacao_manual(self) -> None:
        if not atualizacao_configurada():
            self.toast.mostrar("Atualização não configurada (veja configuracao.json).", "aviso", 6000)
            return
        self.toast.mostrar("Verificando atualizações...", "aviso", 2500)
        self._verificar_atualizacao(manual=True)

    def _verificar_atualizacao(self, manual: bool) -> None:
        if self._atualizando:
            return
        self._atualizando = True

        def tarefa():
            try:
                o = origens_de_atualizacao()
                self._fila_atualizacao.put(("info", manual, updater.buscar_atualizacao(
                    o["pasta"], o["repositorio"], o["github"])))
            except Exception as exc:
                self._fila_atualizacao.put(("erro", manual, str(exc)))

        threading.Thread(target=tarefa, daemon=True).start()
        self.after(250, self._sondar_fila)

    def _sondar_fila(self) -> None:
        try:
            tipo, manual, dado = self._fila_atualizacao.get_nowait()
        except queue.Empty:
            self.after(250, self._sondar_fila)
            return
        self._atualizando = False
        if tipo == "erro":
            if manual:
                self.toast.mostrar(f"Não foi possível verificar: {dado}", "erro", 7000)
        elif dado is None or not updater.e_mais_nova(dado.versao, T.VERSAO):
            if manual:
                self.toast.mostrar(f"Você já está na versão mais recente (v{T.VERSAO}).", "sucesso")
        else:
            self._oferecer_atualizacao(dado)

    def atualizar_de_arquivo(self) -> None:
        """Atualização manual, sem internet nem certificado: escolhe o Anotacoes.exe baixado
        (o SHA256.txt da Release deve estar na mesma pasta)."""
        if not updater.pode_atualizar_sozinho():
            self.toast.mostrar(
                "Este programa não pode se atualizar sozinho (use o .exe instalado, em uma pasta "
                "com permissão de gravação).", "aviso", 8000)
            return
        caminho = filedialog.askopenfilename(
            parent=self, title="Escolher o novo Anotacoes.exe (com o SHA256.txt na mesma pasta)",
            filetypes=[("Programa", "*.exe"), ("Todos os arquivos", "*.*")])
        if not caminho:
            return
        try:
            novo = updater.preparar_de_arquivo(caminho, os.path.dirname(sys.executable))
        except updater.ErroAtualizacao as exc:
            self.toast.mostrar(str(exc), "erro", 9000)
            return
        if not DialogoConfirmacao.perguntar(
                self, "Atualizar a partir de arquivo?", os.path.basename(caminho),
                "O arquivo confere com o SHA256.txt. Seus registros não serão alterados e um "
                "backup é feito antes. Use só arquivos baixados da Release oficial.",
                "Atualizar agora", nome_icone="restore", cor=T.TEAL,
                cor_hover=T.TEAL_ESCURO, cor_clara=T.TEAL_CLARO):
            try:
                os.remove(novo)
            except OSError:
                pass
            return
        self._finalizar_atualizacao(novo)

    # --- Oferta e download ----------------------------------------------
    def _oferecer_atualizacao(self, info) -> None:
        if self.state() == "iconic":
            # Aberto minimizado (início com o Windows): não surge diálogo escondido; tenta depois.
            self.after(60_000, lambda: self._oferecer_atualizacao(info))
            return
        if not updater.pode_atualizar_sozinho():
            self.toast.mostrar(
                f"Versão {info.versao} disponível, mas este programa não pode se "
                "atualizar sozinho (execute o .exe em uma pasta com permissão de gravação).",
                "aviso", 9000)
            return
        notas = " ".join(info.notas.split())[:220]
        mensagem = (f"Você usa a versão {T.VERSAO}. "
                    + (f"Novidades: {notas} " if notas else "")
                    + "Seus registros não serão alterados e um backup é feito antes.")
        if not DialogoConfirmacao.perguntar(
                self, "Atualização disponível", f"Versão {info.versao}", mensagem,
                "Atualizar agora", nome_icone="restore", cor=T.TEAL,
                cor_hover=T.TEAL_ESCURO, cor_clara=T.TEAL_CLARO):
            return
        self._baixar_e_aplicar(info)

    def _baixar_e_aplicar(self, info) -> None:
        self._cancelar_download.clear()
        janela = ctk.CTkToplevel(self, fg_color=T.FUNDO)
        janela.title("Atualizando")
        janela.resizable(False, False)
        centralizar(janela, self, 440, 190)
        ctk.CTkLabel(janela, text=f"Baixando a versão {info.versao}...",
                     font=fonte(16, "bold"), text_color=T.TEXTO).pack(pady=(28, 14))
        barra = ctk.CTkProgressBar(janela, width=360, progress_color=T.TEAL)
        barra.set(0)
        barra.pack()
        ctk.CTkButton(janela, text="Cancelar", width=110, height=36, font=fonte(13, "bold"),
                      fg_color="transparent", text_color=T.TEXTO, border_width=2,
                      border_color=T.BORDA_FORTE, hover_color=T.FUNDO,
                      command=self._cancelar_download.set).pack(pady=(20, 0))
        tornar_modal(janela, self)

        pasta = os.path.dirname(sys.executable)
        fila = queue.Queue()

        def tarefa():
            try:
                caminho = updater.baixar(
                    info, pasta, progresso=lambda p: fila.put(("p", p)),
                    cancelar=self._cancelar_download)
                fila.put(("ok", caminho))
            except Exception as exc:
                fila.put(("erro", str(exc)))

        def sondar():
            final = None
            try:
                while True:
                    tipo, dado = fila.get_nowait()
                    if tipo == "p":
                        barra.set(dado)
                    else:
                        final = (tipo, dado)
                        break
            except queue.Empty:
                pass
            if final is None:
                self.after(150, sondar)
                return
            janela.destroy()
            if final[0] == "erro":
                self.toast.mostrar(f"Atualização não concluída: {final[1]}", "erro", 8000)
            else:
                self._finalizar_atualizacao(final[1])

        threading.Thread(target=tarefa, daemon=True).start()
        self.after(150, sondar)

    def _finalizar_atualizacao(self, novo: str) -> None:
        try:
            self.db.backup_automatico(sobrescrever=True)
        except Exception:
            log.warning("Falha ignorada em _finalizar_atualizacao()", exc_info=True)
        instancia.liberar()      # o programa novo precisa conseguir abrir enquanto este fecha
        try:
            resultado = updater.executar_troca(novo)
        except Exception as exc:
            instancia.adquirir(0)
            self.toast.mostrar(f"Não foi possível aplicar a atualização: {exc}", "erro", 8000)
            return
        if resultado == "manual":
            instancia.adquirir(0)
            self.toast.mostrar("Atualização aplicada. Feche o programa e abra-o novamente.",
                               "sucesso", 10000)
            return
        self.destroy()
