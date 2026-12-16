"""
formulario.py
-------------
Formulário "Novo registro" e painel lateral (resumo e últimos registros).
"""

import logging
import re
import math
from datetime import date, timedelta

import customtkinter as ctk

from anotacoes import theme as T
from anotacoes.interface.icons import icone
from anotacoes.interface.anexos import PainelAnexos
from anotacoes.interface.widgets import (
    DialogoPrazos,
    fonte,
)
from anotacoes.nucleo import lgpd
from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.anexos import ORIGEM_SOLICITACAO
from anotacoes.nucleo.database import (
    MAX_DESCRICAO,
    PRIORIDADE_NORMAL,
    PRIORIDADE_URGENTE,
    STATUS_ATENDIDA,
    STATUS_PENDENTE,
    validar_campos,
)
from anotacoes.nucleo.prazos import MAX_PRAZOS, PRAZOS_PADRAO, interpretar_prazos, rotulo_prazo
from anotacoes.nucleo.pausas import interpretar_horario
from anotacoes.nucleo.util import (
    cores_status,
    data_curta,
    exibir_nome,
    formatar_contato,
    interpretar_data,
    resumir,
)

from anotacoes.interface.constantes import (
    PAG_NOVO,
    MINIMO_LARGURA,
    MINIMO_ALTURA,
)


from anotacoes.nucleo.cpf import formatar_cpf, somente_digitos, validar_cpf

log = logging.getLogger(__name__)


class FormularioMixin:
    """Formulário "Novo registro" e painel lateral (resumo e últimos registros)."""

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
            f, text="Todos os campos são opcionais. CPF só no campo próprio: é apagado ao atender.",
            font=fonte(13), text_color=T.TEXTO_SUAVE, anchor="w",
        ).pack(anchor="w", pady=(2, 16))

        # Contato (máscara de telefone ao sair do campo; avisa se parecer CPF) e CPF
        (self.ent_contato, self.err_contato,
         self.ent_cpf, self.err_cpf) = self._campos_contato_e_cpf(f)
        self._registrar_campo(self.ent_contato, self.err_contato)
        self._registrar_campo(self.ent_cpf, self.err_cpf)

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
            f, height=110, font=fonte(15), wrap="word", undo=True,
            border_width=2, border_color=T.BORDA, corner_radius=10,
            fg_color=T.SUPERFICIE, text_color=T.TEXTO,
        )
        self.txt_desc.pack(fill="both", expand=True, pady=(6, 0))
        self._registrar_campo(self.txt_desc, self.err_desc)
        self.txt_desc.bind("<KeyRelease>", lambda _e: self._atualizar_contador())
        self.ent_nome.bind("<KeyRelease>", lambda _e: self._avisar_dados_pessoais(
            self.txt_desc, self.ent_nome, self.ent_contato, self.lbl_aviso_desc), add="+")
        # Ordem do Tab: Contato > CPF > Nome > Descrição > Retornar em
        self._encadear_tab([self.ent_contato, self.ent_cpf, self.ent_nome, self.txt_desc,
                            self.ent_retorno])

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

    def _ligar_mascara_hora(self, entrada) -> None:
        """Digitando só números, coloca os dois pontos: 1430 -> 14:30."""
        def aplicar(_evento=None):
            if not self.prefs.recurso(rec.MASCARAS_AUTOMATICAS):
                return
            texto = entrada.get()
            novo = self._mascarar_hora(texto)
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

    def _campos_contato_e_cpf(self, pai):
        """Contato (à esquerda) e CPF opcional (à direita) na mesma linha; usado no formulário
        novo e na edição. Devolve (ent_contato, err_contato, ent_cpf, err_cpf)."""
        linha = ctk.CTkFrame(pai, fg_color="transparent")
        linha.pack(fill="x")
        col_contato = ctk.CTkFrame(linha, fg_color="transparent")
        col_contato.pack(side="left", fill="x", expand=True, anchor="n")
        col_cpf = ctk.CTkFrame(linha, fg_color="transparent")
        col_cpf.pack(side="left", anchor="n", padx=(16, 0))
        self._rotulo(col_contato, "Contato")
        ent_contato = self._entrada(col_contato, "Ex.: (84) 99999-0000")
        ent_contato.pack(fill="x", pady=(6, 0))
        err_contato = self._rotulo_erro(col_contato)
        self._ligar_contato(ent_contato)
        self._rotulo(col_cpf, "CPF")
        ent_cpf = self._entrada(col_cpf, "000.000.000-00")
        ent_cpf.configure(width=200)
        ent_cpf.pack(pady=(6, 0))
        err_cpf = self._rotulo_erro(col_cpf)
        self._ligar_mascara_cpf(ent_cpf)
        return ent_contato, err_contato, ent_cpf, err_cpf

    @staticmethod
    def _mascarar_cpf(texto: str) -> str:
        """Digitando só números, a máscara aparece: 12345678909 -> 123.456.789-09."""
        return formatar_cpf(texto) if somente_digitos(texto) == re.sub(r"[.\-\s]", "", texto) else texto

    def _ligar_mascara_cpf(self, entrada) -> None:
        def aplicar(_evento=None):
            if not self.prefs.recurso(rec.MASCARAS_AUTOMATICAS):
                return
            texto = entrada.get()
            novo = self._mascarar_cpf(texto)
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
            novo = formatar_contato(texto) if self.prefs.recurso(rec.MASCARAS_AUTOMATICAS) else texto
            if novo != texto:
                entrada.delete(0, "end")
                entrada.insert(0, novo)
            if lgpd.tem_cpf(novo):
                self.toast.mostrar("O contato parece um CPF. Use o campo CPF ao lado e deixe aqui "
                                   "telefone, ramal ou e-mail.", "aviso", 6000)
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
        cpf_digitado = self._texto(self.ent_cpf)

        self._limpar_todos_erros()
        erros = validar_campos(nome, contato, descricao)
        lembrete = hora_retorno = cpf = None
        if not (nome or contato or cpf_digitado or descricao or self.painel_anexos.tem_itens()):
            self.toast.mostrar("Preencha ao menos um campo para salvar.", "aviso")
            self.ent_contato.focus_set()
            return
        try:
            lembrete, hora_retorno = self._ler_retorno(self.ent_retorno)
        except ValueError as exc:
            erros["retorno"] = str(exc)
        try:
            cpf = validar_cpf(cpf_digitado)
        except ValueError as exc:
            erros["cpf"] = "CPF inválido." if "inválido" in str(exc) else "CPF precisa de 11 números."
        if erros:
            campos = {"contato": self.ent_contato, "cpf": self.ent_cpf, "nome": self.ent_nome,
                      "descricao": self.txt_desc, "retorno": self.ent_retorno}
            primeiro = None
            for chave in ("contato", "cpf", "nome", "descricao", "retorno"):
                if chave in erros:
                    self._marcar_erro(campos[chave], erros[chave])
                    primeiro = primeiro or campos[chave]
            primeiro.focus_set()
            self.toast.mostrar("Corrija os campos destacados.", "erro")
            return

        if not self.confirmar_duplicidade(cpf or "", contato):
            return
        try:
            novo_id = self.db.inserir(
                nome, contato, descricao, lembrete, self._prioridade_do_formulario(),
                lembrete_hora=hora_retorno, cpf=cpf)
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
        self.ent_cpf.delete(0, "end")
        self.ent_retorno.hora.delete(0, "end")
        self.txt_desc.delete("1.0", "end")
        self._zerar_desfazer_texto(self.txt_desc)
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
        self.res_urgentes = self._linha_resumo(r, "Urgentes pendentes", T.VERMELHO)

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
        self.res_retornos.configure(
            text=str(self.db.contar_retornos() + self.db.contar_retornos_contatos()))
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
