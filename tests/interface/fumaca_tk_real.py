"""
fumaca_tk_real.py
-------------
Teste de fumaça com o Tk REAL (sem simulação): abre a janela de verdade, percorre as
páginas, abre os diálogos e o bloqueio por PIN, e falha se qualquer callback do Tk
levantar exceção. Pensado para o runner Windows do GitHub Actions (que tem tela).

Sem tela / sem tkinter / sem customtkinter: sai com código 0 dizendo que pulou.
Usa um banco temporário: nunca toca nos dados reais.
"""

import os
import sys
import tempfile
import time
import traceback

# No Windows o console usa cp1252 e não imprime caracteres como "▲": força UTF-8 na saída.
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)

try:
    import tkinter
    import customtkinter  # noqa: F401
    tkinter.Tk().destroy()
except Exception as exc:                       # sem tela ou dependência ausente
    print(f"PULADO: Tk real indisponível ({type(exc).__name__}: {exc})")
    sys.exit(0)

from anotacoes.nucleo import database  # noqa: E402

pasta = tempfile.mkdtemp(prefix="teste_real_")
database.caminho_banco = lambda: os.path.join(pasta, "teste.db")

from anotacoes.interface import janela as gui  # noqa: E402
from anotacoes.interface.mixins import pausas as pausas_gui  # noqa: E402
from anotacoes.nucleo import pausas as pausas_nucleo  # noqa: E402

ERROS = []
passos = 0


def passo(nome):
    global passos
    passos += 1
    print(f"  ok - {nome}")


def processar(app, vezes=3):
    for _ in range(vezes):
        app.update_idletasks()
        app.update()


def main() -> int:
    app = gui.App()

    def registrar(_exc, valor, tb):
        ERROS.append("".join(traceback.format_exception(type(valor), valor, tb)))
    app.report_callback_exception = registrar

    processar(app)
    passo("janela abre")

    for chave in list(app.paginas):
        app.mostrar_pagina(chave)
        processar(app)
        assert app.paginas[chave].winfo_ismapped(), f"página {chave} não apareceu"
        passo(f"página '{chave}' aparece")

    # Novo registro: com a janela no menor tamanho permitido, a caixa da descrição continua visível
    app.mostrar_pagina("novo")
    processar(app)
    mw, mh = app.wm_minsize()
    app.geometry(f"{mw}x{mh}")
    processar(app)
    assert app.txt_desc.winfo_height() >= 60, f"caixa da descrição sumiu ({app.txt_desc.winfo_height()} px)"
    assert app.txt_desc.winfo_ismapped()
    passo("Novo registro: descrição visível na menor janela")

    # com 1 e com 10 imagens anexadas a descrição continua visível (a janela cresce ou as miniaturas recolhem)
    from PIL import Image as _Img
    app.painel_anexos.adicionar([_Img.new("RGB", (40, 40))])
    processar(app)
    mw, mh = app.wm_minsize()
    app.geometry(f"{mw}x{mh}")
    processar(app)
    assert app.txt_desc.winfo_height() >= 60, f"descrição sumiu com 1 imagem ({app.txt_desc.winfo_height()} px)"
    app.painel_anexos.adicionar([_Img.new("RGB", (40, 40))] * 9)
    processar(app)
    mw, mh = app.wm_minsize()
    app.geometry(f"{mw}x{mh}")
    processar(app)
    assert app.painel_anexos.total() == 10
    assert app.txt_desc.winfo_height() >= 60, f"descrição sumiu com 10 imagens ({app.txt_desc.winfo_height()} px)"
    app.painel_anexos.limpar()
    processar(app)
    passo("Novo registro: descrição visível com imagens anexadas")

    # Anotações Copiáveis: a caixa cresce com o texto e volta ao mínimo; aviso em linha própria
    altura0 = app.txt_desc.winfo_height()
    app.txt_desc.insert("1.0", "Linha de teste com bastante texto\n" * 14)
    app._atualizar_contador()
    processar(app, 6)
    assert app._altura_desc > app.ALTURA_DESC_MIN, "caixa não cresceu com o texto"
    app.txt_desc.delete("1.0", "end")
    app._atualizar_contador()
    processar(app, 6)
    assert app._altura_desc == app.ALTURA_DESC_MIN, "caixa não voltou ao mínimo"
    app.txt_desc.insert("1.0", "11741808464")
    app._atualizar_contador()
    processar(app)
    assert app.lbl_aviso_desc.winfo_ismapped(), "aviso de dados pessoais não apareceu"
    app.txt_desc.delete("1.0", "end")
    app._atualizar_contador()
    processar(app)
    assert not app.lbl_aviso_desc.winfo_ismapped(), "aviso deveria sumir"
    passo("Anotações Copiáveis: altura acompanha o texto e aviso aparece/some")

    # Retorno com horário: máscara, leitura e janela de alerta
    assert app._mascarar_hora("1430") == "14:30" and app._mascarar_hora("9") == "9"
    assert app._mascarar_hora("14:3") == "14:3" and app._mascarar_hora("ab") == "ab"
    app.ent_retorno.hora.insert(0, "14:30")
    try:
        app._ler_retorno(app.ent_retorno)
        raise AssertionError("horário sem data deveria ser recusado")
    except ValueError:
        pass
    app._definir_retorno(app.ent_retorno, 1)
    assert app._ler_retorno(app.ent_retorno)[1] == "14:30"
    app._definir_retorno(app.ent_retorno, None)
    assert app.ent_retorno.hora.get() == ""
    from anotacoes.interface.mixins.pausas import DialogoRetorno
    dr = DialogoRetorno(app, (1, "14:30", "Fulano", "8499", "Ligar de volta"), lambda _i: None)
    processar(app)
    assert dr.winfo_exists()
    dr.destroy()
    from anotacoes.interface.mixins.modelos import DialogoModelos
    dm = DialogoModelos(app, [{"titulo": "A", "texto": "Dados:\nNome:"}], lambda _m: None)
    processar(app)
    assert dm._valores() == [{"titulo": "A", "texto": "Dados:\nNome:"}], dm._valores()
    dm.destroy()
    passo("Retorno com horário: máscara, validação, alerta e editor de modelos")

    app.txt_desc.delete("1.0", "end")
    app._usar_modelo("Ligar para {nome} em {data}.", "Retorno")
    processar(app)
    from anotacoes.interface.mixins.modelos import DialogoCamposModelo
    dc = [w for w in app.winfo_children() if isinstance(w, DialogoCamposModelo)]
    assert dc, "janela de campos do modelo não abriu"
    dc[0]._entradas["nome"].insert(0, "Maria")
    dc[0]._confirmar()
    processar(app)
    copiado = app.clipboard_get()
    assert copiado.startswith("Ligar para Maria em "), copiado
    assert app.txt_desc.get("1.0", "end").strip() == "", "o clique não deve preencher a caixa"
    passo("Modelo com {campos}: pergunta e copia o texto montado")

    # Arrastar arquivos do Explorador (WM_DROPFILES simulada) para o painel de imagens
    import tempfile
    from PIL import Image
    from anotacoes.nucleo import arrastar_soltar as ad
    app.mostrar_pagina("novo")
    processar(app, 8)
    app.painel_anexos.limpar()
    app.painel_anexos._registrar_arrastar()
    pasta_dd = tempfile.mkdtemp()
    img_dd = os.path.join(pasta_dd, "arrastada.png")
    Image.new("RGB", (40, 30), (10, 120, 200)).save(img_dd)
    txt_dd = os.path.join(pasta_dd, "nao_e_imagem.txt")
    open(txt_dd, "w").write("x")
    alvos = ad.hwnds_da_janela(app)
    assert ad.disponivel() and getattr(app, "_paineis_arrastar", None), "arrastar não foi ativado"
    def esperar(qtd):                       # o retorno de chamada usa after(10 ms)
        import time
        limite = time.time() + 3
        while time.time() < limite and app.painel_anexos.total() < qtd:
            processar(app, 2)
            time.sleep(0.02)

    ad.simular_soltura(alvos[-1], [img_dd, txt_dd, pasta_dd])
    esperar(1)
    assert app.painel_anexos.total() == 1, f"esperava 1 imagem, veio {app.painel_anexos.total()}"
    ad.simular_soltura(alvos[0], [img_dd])
    esperar(2)
    assert app.painel_anexos.total() == 2, "soltar na janela interna também deve funcionar"
    app.painel_anexos.limpar()
    passo("Arrastar e soltar: arquivos soltos viram imagens (só imagens entram)")

    # Ctrl+Z / Ctrl+Y / Ctrl+A nos campos e CPF opcional no Novo registro
    for classe, seq in (("Entry", "<Control-z>"), ("Entry", "<Control-y>"),
                        ("Entry", "<Control-a>"), ("Text", "<Control-a>")):
        assert app.bind_class(classe, seq), f"{classe} {seq} sem ligação"
    assert app.bind("<Control-y>"), "Ctrl+Y (refazer) sem ligação"
    app.txt_desc.delete("1.0", "end")
    app.txt_desc.insert("1.0", "abc")
    app.txt_desc._textbox.edit_separator()
    app.txt_desc.insert("end", "def")
    app.txt_desc._textbox.edit_separator()
    app.txt_desc.edit_undo()
    assert app.txt_desc.get("1.0", "end").strip() == "abc", app.txt_desc.get("1.0", "end")
    app.txt_desc.edit_redo()
    assert app.txt_desc.get("1.0", "end").strip() == "abcdef"
    app.txt_desc.delete("1.0", "end")
    app._zerar_desfazer_texto(app.txt_desc)
    campo = app.ent_cpf._entry
    h = app._historico_campos
    campo.delete(0, "end")
    h.registrar(campo)
    for parte in ("5", "52", "529"):
        campo.delete(0, "end"); campo.insert(0, parte); h.registrar(campo)
    assert h.mover(campo, -1) and campo.get() == "52"
    assert h.mover(campo, +1) and campo.get() == "529"
    app.ent_cpf.delete(0, "end")
    app.ent_nome.delete(0, "end")
    app.ent_nome.insert(0, "Teste CPF Smoke")
    app.ent_cpf.insert(0, "52998224725")
    app.salvar_registro()
    achados = app.db.listar(filtro="Teste CPF Smoke")
    assert achados and app.db.obter_detalhado(achados[0][0])["cpf"] == "52998224725", "CPF não gravou"
    for r in achados:
        app.db._executar("DELETE FROM solicitacoes WHERE id = ?", (r[0],))
    app.atualizar_tudo()
    passo("Atalhos de campo (Ctrl+Z/Y/A), refazer e CPF opcional")

    # Modelos: balões compactos que se reorganizam conforme a largura
    fluxo = app._fluxo_modelos
    chips = fluxo._itens
    processar(app)
    assert len({c.winfo_reqheight() for c in chips}) == 1, "balões com alturas diferentes"
    fluxo._reordenar(10_000)
    processar(app)
    assert {int(c.grid_info()["row"]) for c in chips} == {0}, "janela larga deveria ter uma só linha"
    fluxo._reordenar(1)
    fluxo._reordenar(120)
    processar(app)
    assert max(int(c.grid_info()["row"]) for c in chips) >= 1, "janela estreita deveria quebrar linhas"
    assert all(c.winfo_ismapped() for c in chips), "algum balão sumiu"
    fluxo._reordenar(10_000)
    passo("Modelos: balões quebram e voltam conforme a largura")

    # Agenda do dia: criar retornos, navegar entre os dias e voltar para hoje
    from datetime import date as _d
    _hoje = _d.today().isoformat()
    _ra = app.db.inserir("Fumaça Agenda", "", "retorno", _hoje, lembrete_hora="23:55")
    _rc = app.db.criar_contato("Fumaça Agenda Contato", "", "", "", retorno=_hoje)
    app.mostrar_pagina("agenda")
    processar(app)
    assert len(app.lista_agenda.winfo_children()) >= 3, "agenda sem itens do dia"
    app.agenda_mover(1)
    processar(app)
    app.agenda_mover(-1)
    app.agenda_mover(0)
    processar(app)
    assert app.lbl_agenda_dia.cget("text").startswith("Hoje")
    app.db.excluir(_ra)
    app.db.excluir_contato(_rc)
    passo("agenda: lista, navega pelos dias e volta para hoje")

    # Painel: números locais
    app.mostrar_pagina("painel")
    processar(app)
    assert app.paginas["painel"].winfo_ismapped(), "painel não apareceu"
    passo("painel: página de números locais")
    app.mostrar_pagina("novo")

    # Contatos ativos: lista, painel do paciente, histórico e as duas janelas
    from anotacoes.interface.mixins import contatos as contatos_gui
    app.mostrar_pagina("contatos")
    processar(app)
    assert app._salvar_contato(None, "Paciente Teste", "52998224725", "85999998888", "obs") is None
    cid = app.db.listar_contatos()[0][0]
    app._salvar_interacao(None, "WhatsApp", "", "mensagem enviada")
    app.atualizar_contatos(selecionar=cid)
    processar(app)
    assert app.tabela_contatos.tree.selection() == (str(cid),), "paciente não ficou escolhido"
    assert len(app.tabela_historico.tree.get_children()) == 1, "histórico não apareceu"
    assert app._salvar_contato(cid, "Paciente Teste", "52998224725", "85999998888", "obs\nsegunda linha",
                               None, "Unimed", "1ª vez") is None
    processar(app)
    assert app.lbl_contato_convenio.cget("text") == "Unimed" and app.lbl_contato_tipo.cget("text") == "1ª vez"
    assert app.tabela_contatos.tree.item(str(cid), "values")[1:3] == ("Unimed", "1ª vez")
    assert app.tabela_historico.winfo_viewable() and not app.painel_anexos_contato.winfo_viewable()
    app._trocar_painel("Imagens")
    processar(app)
    assert app.painel_anexos_contato.winfo_viewable() and not app.tabela_historico.winfo_viewable(), "aba Imagens"
    app._trocar_painel("Histórico")
    processar(app)
    assert app.tabela_historico.winfo_viewable(), "aba Histórico"
    dlg = contatos_gui.DialogoContato(app, app.db.obter_contato(cid), app._salvar_contato)
    processar(app)
    from PIL import Image as _I
    dlg.painel_anexos.adicionar([_I.new("RGB", (30, 30)), _I.new("RGB", (30, 30))])
    processar(app)
    assert dlg.painel_anexos.total() == 2 and app.db.contar_anexos("contato", cid) == 0
    dlg._salvar()
    processar(app)
    assert app.db.contar_anexos("contato", cid) == 2, "imagens do diálogo não foram gravadas ao salvar"
    novo_dlg = contatos_gui.DialogoContato(app, None, app._salvar_contato)
    processar(app)
    assert novo_dlg.winfo_height() > 0 and novo_dlg.painel_anexos.winfo_exists()
    novo_dlg.destroy()
    dlg = contatos_gui.DialogoInteracao(app, "Ligação", None, app._salvar_interacao, None)
    processar(app)
    dlg.destroy()
    app.db.excluir_contato(cid)
    app.atualizar_contatos()
    passo("contatos: lista, histórico e janelas")

    # Urgentes (alerta de parado, topo do Histórico, tempo) e aba Recursos de Configurações
    from datetime import datetime as _dt, timedelta as _td
    from anotacoes.nucleo import recursos as _rec
    uid = app.db.inserir("Urgente Real", "1", "caso grave", prioridade="Urgente")
    _c = app.db._conectar()
    _c.execute("UPDATE solicitacoes SET data_hora = ? WHERE id = ?",
               ((_dt.now() - _td(hours=3)).strftime("%Y-%m-%d %H:%M:%S"), uid))
    _c.commit(); _c.close()
    app.mostrar_pagina("historico")
    app.atualizar_historico()
    processar(app)
    primeira = app.tabela.tree.get_children()[0]
    assert app.tabela.tree.item(primeira, "values")[2] == "Urgente Real", "urgente não ficou no topo"
    assert "urgente" in app.tabela.tree.item(primeira, "tags"), "linha urgente sem destaque"
    app._urgentes_cache = (None, [])
    app._urgentes_avisados.clear()
    app._checar_urgentes(_dt.now())
    processar(app)
    avisos = [w for w in app.winfo_children() if type(w).__name__ == "DialogoUrgentes"]
    assert avisos and avisos[0].winfo_exists(), "alerta de urgente parado não abriu"
    avisos[0].destroy()
    app.mostrar_pagina("config")
    app.abrir_aba_config("Recursos")
    processar(app)
    assert app._aba_recursos.winfo_viewable(), "aba Recursos não apareceu"
    app.definir_recurso(_rec.ALERTA_URGENTE, False)
    processar(app)
    assert str(app.menu_limite_urgente.cget("state")) == "disabled"
    app.definir_recurso(_rec.ALERTA_URGENTE, True)
    app.abrir_aba_config("Segurança")
    c2 = app.db._conectar(); c2.execute("DELETE FROM solicitacoes WHERE id = ?", (uid,)); c2.commit(); c2.close()
    passo("urgentes: topo, alerta e aba Recursos")

    # Contatos ativos: retorno do paciente e janela de edição com rodapé sempre à vista
    from datetime import date as _d
    pid = app.db.criar_contato("Retorno Real", "", "85999990000", "obs", "SUS", "1ª vez",
                               _d.today().isoformat(), (_dt.now() - _td(minutes=1)).strftime("%H:%M"))
    app.mostrar_pagina("contatos")
    app.atualizar_contatos(selecionar=pid)
    processar(app)
    assert app.lbl_contato_retorno.cget("text").startswith("Hoje às "), "ficha sem retorno"
    app._retornos_contatos_avisados.clear()
    app._retornos_contatos_cache = (None, [])
    app._checar_retornos_contatos(_dt.now())
    processar(app)
    av = [w for w in app.winfo_children() if type(w).__name__ == "DialogoRetorno"]
    assert av and av[0].winfo_exists(), "alerta de retorno do contato não abriu"
    av[0].destroy()
    app.editar_contato()
    processar(app)
    dlg = [w for w in app.winfo_children() if type(w).__name__ == "DialogoContato"][-1]
    for _ in range(5):
        dlg.update_idletasks()
        dlg.update()
        time.sleep(0.05)
    base = dlg.btn_salvar.winfo_rooty() + dlg.btn_salvar.winfo_height()
    fim = dlg.winfo_rooty() + dlg.winfo_height()
    assert dlg.btn_salvar.winfo_viewable() and base <= fim + 2, (
        f"botão Salvar cortado: visível={dlg.btn_salvar.winfo_viewable()} base={base} fim={fim} "
        f"geo={dlg.geometry()} tela={dlg.winfo_screenheight()}")
    assert dlg.ent_retorno.hora.get() != "", "edição sem horário do retorno"
    dlg.destroy()
    app.db.excluir_contato(pid)
    passo("contatos: retorno e rodapé da janela")

    # --- imagens anexadas: painel, miniaturas, visualizador e seletor de área (Tk real) ---
    from PIL import Image
    from anotacoes.interface import anexos as anexos_gui
    cid = app.db.criar_contato("Paciente Imagens", "", "85999990000")
    app.atualizar_contatos(selecionar=cid)
    processar(app)
    painel = app.painel_anexos_contato
    assert painel.origem_id == cid, "painel sem paciente"
    painel.adicionar([Image.new("RGB", (300, 200), (10, 120, 200)),
                      Image.new("RGBA", (50, 50), (0, 0, 0, 0))])
    processar(app)
    assert painel.total() == 2 and app.db.contar_anexos("contato", cid) == 2, "anexos não gravados"
    painel.ver(painel.itens[0])
    processar(app)
    visual = [w for w in app.winfo_children() if isinstance(w, anexos_gui.VisualizadorImagem)]
    assert visual, "visualizador não abriu"
    visual[0].destroy()
    resultado = []
    seletor = anexos_gui.SeletorDeArea(app, Image.new("RGB", (400, 300), (1, 2, 3)),
                                       resultado.append)
    processar(app)
    seletor._concluir((10, 10, 120, 90))
    assert resultado and resultado[0].size[0] > 0, "seletor não devolveu o recorte"
    seletor2 = anexos_gui.SeletorDeArea(app, Image.new("RGB", (40, 30)), resultado.append)
    seletor2._cancelar()
    assert resultado[-1] is None
    painel._remover(painel.itens[0])
    assert app.db.contar_anexos("contato", cid) == 1
    app.db.excluir_contato(cid)
    assert app.db.contar_anexos("contato", cid) == 0
    app.atualizar_contatos()
    app.mostrar_pagina("novo")
    app.painel_anexos.adicionar([Image.new("RGB", (20, 20))])
    processar(app)
    app.limpar_formulario()
    assert app.painel_anexos.total() == 0
    sid = app.db.inserir("Detalhe", "1", "com imagem")
    app.db.adicionar_anexo("solicitacao", sid, anexos_gui.na.preparar_imagem(Image.new("RGB", (80, 60))))
    app.ver_detalhes(sid)
    processar(app)
    det = [w for w in app.winfo_children() if isinstance(w, gui.ctk.CTkToplevel)][-1]

    def _achar(w, tipo):
        out = [w] if isinstance(w, tipo) else []
        for f in w.winfo_children():
            out += _achar(f, tipo)
        return out
    assert _achar(det, anexos_gui.GaleriaImagens), "detalhes sem a galeria de imagens"
    assert det.winfo_height() > 0
    det.destroy()
    app.db.excluir(sid)
    app.db.apagar_definitivamente([sid])
    # captura de tela a partir de um diálogo MODAL (grab): o seletor precisa receber o mouse/teclado
    from anotacoes.nucleo import area_transferencia as _at
    _tela_orig = _at.capturar_tela
    _at.capturar_tela = lambda: Image.new("RGB", (300, 200), (9, 9, 9))
    try:
        dlg = contatos_gui.DialogoContato(app, None, app._salvar_contato)
        processar(app)
        dlg.painel_anexos.capturar()
        for _ in range(40):                      # espera os 450 ms antes da foto
            processar(app)
            achados = [w for w in app.winfo_children() if isinstance(w, anexos_gui.SeletorDeArea)]
            if achados:
                break
            app.after(50)
        assert achados, "o seletor de área não abriu a partir do diálogo modal"
        sel = achados[0]
        assert app.grab_current() == sel, "o seletor não ficou com o mouse/teclado (grab)"
        sel._concluir((5, 5, 100, 80))
        for _ in range(10):
            processar(app)
        assert dlg.painel_anexos.total() == 1, "o recorte não foi anexado"
        assert str(dlg.state()) == "normal", "o diálogo não voltou depois da captura"
        dlg.destroy()
    finally:
        _at.capturar_tela = _tela_orig
    app.mostrar_pagina("contatos")
    passo("imagens: painel, visualizador e seletor de área")
    app.mostrar_pagina("novo")

    for atalho, aba in (("backup", "_aba_backup"),):
        app.mostrar_pagina(atalho)
        processar(app)
        assert getattr(app, aba).winfo_ismapped(), f"aba {atalho} em Configurações não apareceu"
        passo(f"Configurações > aba '{atalho}' aparece")

    app.mostrar_pagina("config")
    app.atualizar_config()
    processar(app)
    passo("página Configurações atualiza")

    # Diálogos
    pausa = pausas_nucleo.montar_pausas()[0]
    aviso = pausas_gui.DialogoPausa(app, pausa)
    processar(app)
    aviso.destroy()
    passo("aviso de pausa abre e fecha")

    horarios = pausas_gui.DialogoHorariosPausa(
        app, True, pausas_nucleo.horarios_validos(None), lambda *a: None, False)
    processar(app)
    horarios.destroy()
    passo("janela de horários abre e fecha")

    # Menus suspensos (clique direito e Exportar) com o Tk real
    from anotacoes.interface.widgets import MenuPopup
    app.db.inserir("Paciente Teste", "1234", "Solicita água.")
    app.atualizar_tudo()
    app.mostrar_pagina("historico")
    processar(app)
    arvore = app.tabela.tree
    iid = arvore.get_children()[0]
    arvore.selection_set(iid)
    x0, y0 = arvore.winfo_rootx() + 40, arvore.winfo_rooty() + 40
    menu = MenuPopup.abrir(app, x0, y0, app._itens_menu_contexto(),
                           titulo="1 registro selecionado")
    processar(app, 5)
    assert menu.winfo_exists() and menu.winfo_ismapped(), "menu de contexto não apareceu"
    assert menu.winfo_width() > 150 and menu.winfo_height() > 100, "menu de contexto sem tamanho"
    menu._destacar(0)
    menu._mover(1)
    processar(app)
    assert menu._atual == 1
    passo("menu de contexto abre, destaca e navega")
    menu._fechar()
    processar(app)
    assert not menu.winfo_exists(), "menu de contexto não fechou"
    passo("menu de contexto fecha")

    app._abrir_menu_exportar()
    processar(app, 5)
    menu = app._menu_popup
    assert menu is not None and menu.winfo_ismapped(), "menu Exportar não apareceu"
    for tecla in ("<Escape>", "<Up>", "<Down>", "<Return>"):
        assert menu.bind(tecla), f"menu sem atalho de teclado {tecla}"   # o foco real depende do Windows
    menu._fechar()
    processar(app, 5)
    assert app._menu_popup is None and not menu.winfo_exists(), "menu Exportar não fechou"
    passo("menu Exportar abre, tem teclado e fecha")

    # PIN e bloqueio
    assert app.seguranca.ativar("senha-teste-1", criptografar_backups=False)
    app.bloquear()
    processar(app)
    assert app.esta_bloqueado()
    passo("bloqueio aparece")

    app._ent_pin.insert(0, "errada")
    app._tentar_desbloquear()
    processar(app)
    assert app.esta_bloqueado(), "PIN errado desbloqueou"
    passo("PIN errado mantém bloqueado")

    app._limite_pin.acertou()
    app._ent_pin.delete(0, "end")
    app._ent_pin.insert(0, "senha-teste-1")
    app._tentar_desbloquear()
    processar(app)
    assert not app.esta_bloqueado()
    passo("PIN correto desbloqueia")

    app.seguranca.desativar()
    app.destroy()
    return 0


try:
    codigo = main()
except Exception:
    traceback.print_exc()
    codigo = 1

if ERROS:
    print("\nExceções em callbacks do Tk:")
    for e in ERROS:
        print(e)
    codigo = 1
print(f"\n{passos} passos concluídos." if codigo == 0 else "\nFALHOU.")
sys.exit(codigo)
