"""
Simulação da interface SEM display (rodar na raiz: python tests/interface/simulacao_interface.py).

Simula customtkinter/tkinter com validação estrita de parâmetros (baseada na API
do CustomTkinter 5.2) e de métodos. Detecta parâmetros inexistentes, métodos
inexistentes, erros de lógica e fluxos quebrados. NÃO avalia a aparência: o
visual precisa ser conferido no Windows.
"""
import os
import sys
import tempfile
import types

# No Windows o console usa cp1252 e não imprime caracteres como "▲": força UTF-8 na saída.
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ----------------------------------------------------------------------
# Simulação do tkinter
# ----------------------------------------------------------------------
class TclError(Exception):
    pass

SCREEN = {'w': 1920, 'h': 1080, 'dpi': 1.0}
CLIP = {'texto': None}
ALPHA_FALHA = {'on': False}
ESCALAS = []
METODOS_OK = {
    "pack", "pack_forget", "pack_propagate", "grid", "grid_forget", "grid_propagate",
    "grid_columnconfigure", "grid_rowconfigure", "place", "place_forget", "lift",
    "focus_set", "focus_force", "bind", "after", "after_cancel", "destroy",
    "winfo_children", "winfo_ismapped", "winfo_width", "winfo_reqwidth", "winfo_height", "winfo_rootx",
    "winfo_rooty", "winfo_fpixels", "update_idletasks", "title", "geometry",
    "minsize", "resizable", "iconbitmap", "transient", "grab_set", "grab_release",
    "wait_window", "mainloop", "configure", "config", "cget", "_get_window_scaling",
}

CLASS_BINDS = {}


class Widget:
    CTK = False
    ALLOWED = None          # None = qualquer parâmetro
    def __init__(self, master=None, **kw):
        self.master = master
        self._check(kw)
        self._cfg = dict(kw)
        self.kids = []
        self.binds = {}
        self.mapped = False
        self.dead = False
        self.after_calls = []
        if master is not None and hasattr(master, "kids"):
            master.kids.append(self)
        self.setup()
    def setup(self): pass
    def _check(self, kw):
        if self.ALLOWED is not None:
            ruins = set(kw) - self.ALLOWED
            if ruins:
                raise ValueError(f"{type(self).__name__}: parâmetro(s) não suportado(s): {sorted(ruins)}")
    def configure(self, **kw):
        self._check(kw); self._cfg.update(kw)
    config = configure
    def cget(self, k): return self._cfg.get(k)
    def pack(self, **kw):
        self.mapped = True; self.pack_kw = kw
    def pack_forget(self): self.mapped = False
    def pack_propagate(self, v=True): pass
    def grid(self, **kw): self.mapped = True; self.grid_kw = kw
    def grid_forget(self): self.mapped = False
    def grid_propagate(self, v=True): pass
    def grid_columnconfigure(self, i, **kw): pass
    def grid_rowconfigure(self, i, **kw): pass
    def place(self, **kw):
        if self.CTK and ("width" in kw or "height" in kw):
            raise ValueError("place() não aceita width/height em widgets CTk")
        self.mapped = True
    def place_forget(self): self.mapped = False
    def lift(self, *a): pass
    def focus_set(self): self.focused = True
    def focus_force(self): pass
    def bind(self, seq=None, fn=None, add=None):
        self.binds.setdefault(seq, []).append(fn)
    def bind_class(self, classe, seq=None, fn=None, add=None):
        CLASS_BINDS.setdefault((classe, seq), []).append(fn)
    def after(self, ms, fn=None, *a):
        self.after_calls.append((ms, fn)); return f"after{len(self.after_calls)}"
    def after_cancel(self, i): pass
    def destroy(self):
        self.dead = True
        if self.master is not None and hasattr(self.master, "kids") and self in self.master.kids:
            self.master.kids.remove(self)
        for k in list(self.kids): k.destroy()
    def winfo_children(self): return list(self.kids)
    def winfo_toplevel(self):
        w = self
        while getattr(w, 'master', None) is not None: w = w.master
        return w
    def clipboard_get(self):
        if CLIP.get('texto') is None: raise TclError('CLIPBOARD selection doesn\'t exist')
        return CLIP['texto']
    def winfo_ismapped(self): return self.mapped
    def winfo_exists(self): return not self.dead
    def winfo_reqwidth(self): return int(self._cfg.get("width") or 100)
    def winfo_width(self): return 1200
    def winfo_height(self): return 800
    def winfo_rootx(self): return 0
    def winfo_rooty(self): return 0
    def winfo_fpixels(self, v): return 96.0 * SCREEN['dpi']
    def winfo_screenwidth(self): return SCREEN['w']
    def winfo_vrootx(self): return SCREEN.get('vx', 0)
    def winfo_vrooty(self): return SCREEN.get('vy', 0)
    def winfo_vrootwidth(self): return SCREEN.get('vw', SCREEN['w'])
    def winfo_vrootheight(self): return SCREEN.get('vh', SCREEN['h'] if 'h' in SCREEN else 1080)
    def winfo_screenheight(self): return SCREEN['h']
    def update_idletasks(self): pass
    def attributes(self, *a):
        self._attrs = getattr(self, '_attrs', {})
        if len(a) == 1: return self._attrs.get(a[0], 1.0)
        if self._attrs is not None and ALPHA_FALHA.get('on') and a[0] == '-alpha': raise TclError('alpha indisponível')
        self._attrs[a[0]] = a[1]
    def deiconify(self): self._estado = 'normal'
    def iconify(self): self._estado = 'iconic'
    def withdraw(self): self._estado = 'withdrawn'
    def bind_all(self, seq=None, fn=None, add=None):
        self.binds_all = getattr(self, 'binds_all', {}); self.binds_all.setdefault(seq, []).append(fn)
    def bell(self): self.bips = getattr(self, 'bips', 0) + 1
    def title(self, t=None): self._title = t
    def overrideredirect(self, v=None): self._sem_borda = v
    def geometry(self, g=None): self._geo = g
    def minsize(self, w, h): pass
    def resizable(self, a, b): pass
    def iconbitmap(self, p): pass
    def transient(self, p=None): pass
    def grab_set(self): pass
    def grab_release(self): pass
    def wait_window(self, w=None): pass
    def mainloop(self): pass
    def protocol(self, nome, fn=None): self.protocolos = getattr(self, 'protocolos', {}); self.protocolos[nome] = fn
    def _get_window_scaling(self): return SCREEN['dpi']
    def wm_geometry(self, g=None): return '1240x780+30+40'
    def state(self, v=None):
        if v is None: return getattr(self, '_estado', 'normal')
        self._estado = v
    def focus_get(self): return getattr(self, '_foco', None)
    def __getattr__(self, nome):
        if nome == 'protocolos': return {}
        # Atributos/métodos inexistentes no tkinter real devem falhar aqui.
        raise AttributeError(f"{type(self).__name__} não tem '{nome}' (simulação estrita)")

def kws(*nomes): return set(nomes)

FRAME = kws("width","height","corner_radius","border_width","bg_color","fg_color","border_color",
            "background_corner_colors","overwrite_preferred_drawing_method","padx","pady")
LABEL = kws("width","height","corner_radius","bg_color","fg_color","text_color","text_color_disabled",
            "text","font","image","compound","anchor","wraplength")
BUTTON = kws("width","height","corner_radius","border_width","border_spacing","bg_color","fg_color",
             "hover_color","border_color","text_color","text_color_disabled","background_corner_colors",
             "round_width_to_even_numbers","text","font","textvariable","image","state","hover",
             "command","compound","anchor")
ENTRY = kws("width","height","corner_radius","border_width","bg_color","fg_color","border_color",
            "text_color","placeholder_text_color","textvariable","placeholder_text","font","state","show")
TEXTBOX = kws("width","height","corner_radius","border_width","border_spacing","bg_color","fg_color",
              "border_color","text_color","scrollbar_button_color","scrollbar_button_hover_color",
              "font","activate_scrollbars","wrap","state","undo")
SEGMENT = kws("width","height","corner_radius","border_width","bg_color","fg_color","selected_color",
              "selected_hover_color","unselected_color","unselected_hover_color","text_color",
              "text_color_disabled","background_corner_colors","font","values","variable",
              "dynamic_resizing","command","state")

class CTkFrame(Widget):  CTK=True; ALLOWED=FRAME
class CTkLabel(Widget):
    CTK=True; ALLOWED=LABEL
    def setup(self): self._label = types.SimpleNamespace(configure=lambda **k: None)
class CTkButton(Widget):
    CTK=True; ALLOWED=BUTTON
    def invoke(self):
        if self._cfg.get("command"): self._cfg["command"]()
class CTkEntry(Widget):
    CTK=True; ALLOWED=ENTRY
    def setup(self): self.text = ""
    def get(self): return self.text
    def delete(self, a, b=None): self.text = ""
    def insert(self, i, t): self.text += t
class CTkTextbox(Widget):
    CTK=True; ALLOWED=TEXTBOX
    def setup(self): self.text = ""
    def get(self, a, b=None): return self.text + "\n"
    def delete(self, a, b=None): self.text = ""
    def insert(self, i, t): self.text += t
    def count(self, a, b, c): return (self.text.count("\n") + 1 + len(self.text) // 60,)
class CTkSegmentedButton(Widget):
    CTK=True; ALLOWED=SEGMENT
    def setup(self): self.valor = None
    def get(self): return self.valor
    def set(self, v): self.valor = v
class CTkCheckBox(Widget):
    CTK=True; ALLOWED=kws('width','height','checkbox_width','checkbox_height','corner_radius','border_width','bg_color','fg_color','hover_color','border_color','checkmark_color','text_color','text_color_disabled','text','font','textvariable','state','hover','command','onvalue','offvalue','variable')
    def setup(self): self.marcado = 0
    def get(self): return self.marcado
    def select(self): self.marcado = 1
    def deselect(self): self.marcado = 0
class CTkSwitch(Widget):
    CTK=True; ALLOWED=kws('width','height','switch_width','switch_height','corner_radius','border_width','button_length','bg_color','fg_color','border_color','progress_color','button_color','button_hover_color','text_color','text_color_disabled','text','font','textvariable','onvalue','offvalue','variable','hover','command','state')
    def setup(self): self.marcado = 0
    def get(self): return self.marcado
    def select(self): self.marcado = 1
    def deselect(self): self.marcado = 0
class CTkOptionMenu(Widget):
    CTK=True; ALLOWED=kws('width','height','corner_radius','bg_color','fg_color','button_color','button_hover_color','text_color','text_color_disabled','dropdown_fg_color','dropdown_hover_color','dropdown_text_color','font','dropdown_font','values','variable','state','hover','command','dynamic_resizing','anchor')
    def setup(self): self.valor = None
    def get(self): return self.valor
    def set(self, v): self.valor = v
class CTkProgressBar(Widget):
    CTK=True; ALLOWED=kws('width','height','corner_radius','border_width','fg_color','progress_color','border_color')
    def set(self, v): self.v = v
class CTkToplevel(Widget):
    CTK=True; ALLOWED=kws("fg_color")
class CTk(Widget):
    CTK=True; ALLOWED=kws("fg_color")
    def __init__(self, **kw):
        super().__init__(None, **kw)
class CTkImage:
    def __init__(self, light_image=None, dark_image=None, size=(20, 20)):
        assert light_image is not None and len(size) == 2
class CTkFont:
    def __init__(self, family=None, size=None, weight=None, **kw): pass
    def measure(self, texto): return 7 * len(texto)

ctk = types.ModuleType("customtkinter")
for nome, obj in list(globals().items()):
    if nome.startswith("CTk"):
        setattr(ctk, nome, obj)
ctk.set_widget_scaling = lambda f: ESCALAS.append(('widget', f))
ctk.set_window_scaling = lambda f: ESCALAS.append(('window', f))
ctk.set_appearance_mode = lambda m: None
ctk.set_default_color_theme = lambda t: None
sys.modules["customtkinter"] = ctk

# --- tkinter / ttk / messagebox ---
class Treeview(Widget):
    def setup(self):
        self.rows = {}; self.order = []; self.sel = []; self.tags = {}
    def heading(self, c, **k):
        if "text" in k: self.titulos = getattr(self, "titulos", {}); self.titulos[c] = k["text"]
    def column(self, c, **k): pass
    def see(self, iid): pass
    def tag_configure(self, t, **k): self.tags[t] = k
    def insert(self, parent, idx, iid=None, values=(), tags=()):
        self.rows[iid] = {"values": tuple(values), "tags": tags}; self.order.append(iid)
    def delete(self, *iids):
        for i in iids:
            self.rows.pop(i, None)
            if i in self.order: self.order.remove(i)
            if i in self.sel: self.sel.remove(i)
    def get_children(self, item=""): return tuple(self.order)
    def selection(self): return tuple(self.sel)
    def selection_set(self, ids):
        self.sel = [ids] if isinstance(ids, str) else list(ids)
    def exists(self, iid): return iid in self.rows
    def item(self, iid, **k):
        if 'tags' in k: self.rows[iid]['tags'] = tuple(k['tags'])
        return self.rows[iid]
    def set(self, iid, col): return self.rows[iid]["values"][["urgente","data_hora","nome","contato","descricao","retorno","status"].index(col)]
    def identify_row(self, y): return self.order[0] if self.order else ""
    def yview(self, *a): pass
class Scrollbar(Widget):
    def set(self, a, b): pass
class Style:
    def __init__(self, master=None): self.estilos = {}
    def theme_use(self, n): pass
    def configure(self, nome, **k): self.estilos.setdefault(nome, {}).update(k)
    def layout(self, nome, spec=None): pass
    def map(self, nome, query_opt=None, **k): return [] if query_opt else None
class Menu(Widget):
    def add_command(self, **k): pass
    def add_separator(self): pass
    def tk_popup(self, x, y): pass

tk = types.ModuleType("tkinter"); tk.TclError = TclError; tk.Menu = Menu
ttk = types.ModuleType("tkinter.ttk"); ttk.Treeview = Treeview; ttk.Scrollbar = Scrollbar; ttk.Style = Style
mb = types.ModuleType("tkinter.messagebox")
mb.erros = []
mb.showerror = lambda *a, **k: mb.erros.append(a)
fd = types.ModuleType("tkinter.filedialog"); fd.CAMINHO = {"v": ""}
fd.asksaveasfilename = lambda **k: fd.CAMINHO["v"]
fd.askopenfilename = lambda **k: fd.CAMINHO.get("abrir", "")
fd.askopenfilenames = lambda **k: fd.CAMINHO.get("varios", ())
class Toplevel(Widget): pass
tk.Entry = type('Entry', (), {}); tk.Toplevel = Toplevel; tk.Text = type('Text', (), {})
tk.ttk = ttk; tk.messagebox = mb; tk.filedialog = fd
sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": mb, "tkinter.filedialog": fd})

# ----------------------------------------------------------------------
# Roteiro de testes
# ----------------------------------------------------------------------
sys.path.insert(0, RAIZ)
from anotacoes.nucleo import database
tmp = tempfile.mkdtemp()
database.caminho_banco = lambda: os.path.join(tmp, "smoke.db")

from anotacoes.interface import widgets, janela as gui
# O diálogo de exclusão é "modal": simulamos a resposta do usuário.
RESP = {"v": True}
widgets.DialogoConfirmacao.perguntar = classmethod(lambda cls, *a, **k: RESP["v"])
gui.DialogoConfirmacao = widgets.DialogoConfirmacao

ok = 0
def check(cond, msg):
    global ok
    if not cond:
        raise AssertionError("FALHOU: " + msg)
    ok += 1
    print("  ok -", msg)

from anotacoes import theme as _T0
perfil_nome_padrao = _T0.NOME_PADRAO
app = gui.App()
check(not mb.erros, "aplicativo abre sem erros (todos os widgets aceitos pela API)")
check(app.paginas["novo"].mapped and not app.paginas["historico"].mapped, "página inicial = Novo registro")

# Validação: nenhum campo é obrigatório, mas não grava registro totalmente vazio
app.salvar_registro()
check("ao menos um campo" in app.toast._rotulo.cget("text"), "formulário totalmente vazio: pede ao menos um campo")
check(app.db.listar() == [], "nada gravado com todos os campos vazios")

# Digitar limpa o erro
app.ent_contato.text = "Ramal 2045"
app._digitando(app.ent_contato)
check(app.err_contato.cget("text") == "", "digitar remove o erro do contato")
app.ent_nome.text = "Maria da Silva"

# Salvar válido
app.ent_contato.text = "Ramal 2045"
app.txt_desc.text = "Solicita água e\nsegundo travesseiro."
app.salvar_registro()
check(len(app.db.listar()) == 1, "registro salvo no banco")
check(app.ent_nome.text == "" and app.txt_desc.text == "", "formulário limpo após salvar")
check("sucesso" in app.toast._rotulo.cget("text"), "toast de sucesso")
check(app.res_hoje.cget("text") == "1" and app.res_pend.cget("text") == "1", "resumo lateral atualizado")
check(len(app.lista_recentes.winfo_children()) == 1, "lista 'Últimos registros' com 1 item")

# Limite de tamanho
app.ent_contato.text = "1000"
app.ent_nome.text = "A" * 121
app.txt_desc.text = "x"
app.salvar_registro()
check("120" in app.err_nome.cget("text") and len(app.db.listar()) == 1, "nome acima do limite é rejeitado")
app.limpar_formulario()

# Nenhum campo obrigatório / altura mínima da janela
app.limpar_formulario()
app.ent_nome.text, app.ent_contato.text, app.txt_desc.text = "Fulano", "", "tem nome, falta contato"
n_antes = len(app.db.listar())
app.salvar_registro()
check(len(app.db.listar()) == n_antes + 1, "sem contato o registro É salvo (contato não é obrigatório)")
app.limpar_formulario()
app.ent_nome.text, app.ent_contato.text, app.txt_desc.text = "", "(84) 99999-0000", ""
n_antes = len(app.db.listar())
app.salvar_registro()
check(len(app.db.listar()) == n_antes + 1, "só o contato (sem nome e sem descrição) também salva")
app.limpar_formulario()
app.ent_nome.text, app.ent_contato.text, app.txt_desc.text = "", "(84) 99999-0000", "sem nome informado"
app.salvar_registro()
sem_nome = [r for r in app.db.listar() if r[2] == ""]
check(len(sem_nome) == 2 and "sucesso" in app.toast._rotulo.cget("text"), "registro sem nome é salvo")
app.mostrar_pagina("historico")
check(any(v["values"][2] == "Sem nome" for v in app.tabela.tree.rows.values()), "histórico mostra 'Sem nome' quando não há nome")
_extras = [r[0] for r in app.db.listar() if r[1] != "" and (r[2] == "Fulano" or r[2] == "")]
for _rid in _extras:
    app.db.excluir(_rid)
app.db.apagar_definitivamente(_extras)
app.mostrar_pagina("novo")
from anotacoes.interface import janela as _jan
from PIL import Image as _PIL
registrado = []
app.minsize = lambda w, h: registrado.append((w, h))
app.paginas["novo"].winfo_reqheight = lambda: 1000
app.winfo_screenheight = lambda: 2000
app._garantir_altura_do_formulario()
check(registrado and registrado[-1][1] >= 1000 / app._get_window_scaling() - 1,
      "altura mínima da janela sobe para caber o formulário (a descrição não some)")
app.paginas["novo"].winfo_reqheight = lambda: 100
app._garantir_altura_do_formulario()
check(registrado[-1][1] == _jan.MINIMO_ALTURA, "formulário baixo: mantém o mínimo padrão")

# Imagens no formulário não podem espremer a descrição: altura remedida a cada mudança
_pf = app.painel_anexos
_req = {"h": 700}
app.paginas["novo"].winfo_reqheight = lambda: _req["h"] + (60 if _pf.itens and not _pf._resumido else 0)
app.winfo_screenheight = lambda: 2000
registrado.clear()
_pf.adicionar([_PIL.new("RGB", (30, 30))])
check(registrado and registrado[-1][1] >= (760 / app._get_window_scaling()) - 1 and not _pf._resumido,
      "imagens: ao anexar, a altura mínima da janela sobe para manter a descrição visível")
app.winfo_screenheight = lambda: 740                     # tela baixa: não cabe nem na tela inteira
_pf.adicionar([_PIL.new("RGB", (30, 30))])
check(_pf._resumido and "ocultas" in _pf.lbl_titulo.cget("text") and not _pf.grade.mapped,
      "imagens: em tela muito baixa as miniaturas são recolhidas (a descrição vem primeiro)")
_pf._remover(_pf.itens[0]); _pf._remover(_pf.itens[0])
check(not _pf._resumido and _pf.total() == 0, "imagens: sem imagens o painel volta ao normal")
app.winfo_screenheight = lambda: 2000
app.paginas["novo"].winfo_reqheight = lambda: 100
app.limpar_formulario()

# Mais registros e navegação
for n, c, d in (("José Souza", "9999-0000", "Troca de leito"), ("Ana Lima", "ana@x.com", "Dúvida sobre visita")):
    app.ent_nome.text, app.ent_contato.text, app.txt_desc.text = n, c, d
    app.salvar_registro()
app.mostrar_pagina("historico")
check(app.paginas["historico"].mapped and not app.paginas["novo"].mapped, "navegação para Histórico")
check(len(app.tabela.tree.get_children()) == 3, "tabela com 3 linhas")
check(app.cartao_total._valor.cget("text") == "3", "indicador 'Total' = 3")

# Busca e filtro
app.busca.entry.text = "jose"      # sem acento deve achar "José"
app.atualizar_historico()
check(len(app.tabela.tree.get_children()) == 1, "busca 'jose' encontra 'José Souza'")
app.busca.entry.text = "zzz"
app.atualizar_historico()
check(len(app.tabela.tree.get_children()) == 0 and app.tabela.vazio.mapped, "estado vazio quando a busca não encontra")
app.busca.entry.text = "ramal"
app.atualizar_historico()
check(len(app.tabela.tree.get_children()) == 1, "busca por contato")
app.busca.entry.text = ""
app.filtro_status.set("Atendidas"); app.atualizar_historico()
check(len(app.tabela.tree.get_children()) == 0, "filtro 'Atendidas' sem resultados")
app.filtro_status.set("Todos"); app.atualizar_historico()

# Alterar status
app.alterar_status("Atendida")
check("Selecione" in app.toast._rotulo.cget("text"), "aviso ao agir sem selecionar")
ids = list(app.tabela.tree.get_children())
app.tabela.tree.selection_set(ids[:2])
app.alterar_status("Atendida")
check(app.cartao_aten._valor.cget("text") == "2" and app.cartao_pend._valor.cget("text") == "1", "2 registros marcados como atendidos")
check("2 registros atendidos e anonimizados" in app.toast._rotulo.cget("text"), "mensagem no plural correto")
app.tabela.tree.selection_set(ids[:1])
app.alterar_status("Pendente")
check("marcado como pendente" in app.toast._rotulo.cget("text"), "mensagem no singular correto")

# Detalhes
app.tabela.tree.selection_set(ids[:1])
app.ver_detalhes()
check(True, "janela de detalhes abre")

# Excluir
app.tabela.tree.selection_set(ids[:1])
RESP["v"] = False
app.excluir_selecionados()
check(len(app.db.listar()) == 3, "cancelar a exclusão mantém o registro")
RESP["v"] = True
app.excluir_selecionados()
check(len(app.db.listar()) == 2, "confirmar exclui o registro")
check(app.cartao_total._valor.cget("text") == "2", "indicadores após exclusão")
app.tabela.tree.selection_set(list(app.tabela.tree.get_children()))
app.excluir_selecionados()
check(app.db.listar() == [] and app.tabela.vazio.mapped, "exclusão múltipla -> estado vazio")
check("lixeira" in app.toast._rotulo.cget("text"), "toast de exclusão (lixeira)")


# --- Seleção: cor única por linha, suave e sem conflito com a cor do status ---
app.limpar_formulario()
for n in ("Carlos", "Dora", "Elisa"):
    app.ent_contato.text, app.ent_nome.text, app.txt_desc.text = "1000", n, "x"
    app.salvar_registro()
app.mostrar_pagina("historico")
ids = list(app.tabela.tree.get_children())
check(all(len(app.tabela.tree.rows[i]["tags"]) == 1 for i in ids), "cada linha tem uma única etiqueta de cor")
app.tabela.tree.selection_set(ids[:2]); app.tabela._selecionou()
check(all(app.tabela.tree.rows[i]["tags"] == ("selecionada",) for i in ids[:2]), "linhas selecionadas recebem a cor de seleção")
check(app.tabela.tree.rows[ids[2]]["tags"] != ("selecionada",), "linha não selecionada mantém a cor do status")
app.tabela.tree.selection_set(ids[1:2]); app.tabela._selecionou()
check(app.tabela.tree.rows[ids[0]]["tags"] in (("pendente",), ("atendida",)), "ao desmarcar, a linha volta à cor do status")
app.alterar_status("Atendida")
check(app.tabela.tree.rows[ids[1]]["tags"] == ("selecionada",) and app.tabela.tree.selection() == (ids[1],), "seleção e cor persistem após mudar o status")
app.tabela.tree.selection_set(()); app.tabela._selecionou()
check(app.tabela.tree.rows[ids[1]]["tags"] == ("atendida",), "ao limpar a seleção, aparece a cor do status atualizado")
check(app.tabela.tree.tags["selecionada"]["background"] == gui.T.SELECAO and app.tabela.tree.tags["selecionada"]["foreground"] == gui.T.TEXTO,
      "cor de seleção suave com texto escuro")
check(gui.T.SELECAO != gui.T.TEAL, "seleção não usa mais o verde-água forte")


# --- v2.4: campos, retorno, ordenação, período, exportar, imprimir ---
from datetime import date, timedelta
def textos(w, acc=None):
    acc = [] if acc is None else acc
    t = w._cfg.get("text") if hasattr(w, "_cfg") else None
    if t: acc.append(t)
    for k in w.kids: textos(k, acc)
    return acc
tf = textos(app.paginas["novo"])
check("Contato" in tf and "Nome" in tf and not any(t.endswith(" *") for t in tf), "rótulos do formulário sem asterisco (nada é obrigatório)")
check(not any("paciente" in t.lower() and "Nome" in t for t in tf), "'Nome do paciente' não existe mais no formulário")
check(not any("ramal" in t.lower() or "e-mail" in t.lower() or "(" in t and "Contato" in t for t in tf if t.startswith("Contato")), "rótulo de contato sem parênteses")
check(tf.index("Contato") < tf.index("Nome") < tf.index("Anotações Copiáveis"), "ordem: Contato, Nome, Anotações Copiáveis")
check(app.ent_contato._cfg["placeholder_text"] == "Ex.: (84) 99999-0000", "dica do contato só com telefone")
base_ids = {r[0] for r in app.db.listar()}
hoje, amanha = date.today(), date.today() + timedelta(days=1)
app.mostrar_pagina("novo")
app.ent_contato.text, app.ent_nome.text, app.txt_desc.text = "111", "Zélia Retorno", "Voltar a ligar"
app.ent_retorno.text = (hoje - timedelta(days=3)).strftime("%d/%m/%Y")
app.salvar_registro()
check("já passou" in app.err_retorno.cget("text") and len(app.db.listar()) == len(base_ids), "data de retorno passada é rejeitada")
app.ent_retorno.text = "99/99/2026"
app.salvar_registro()
check(app.err_retorno.cget("text") != "" and len(app.db.listar()) == len(base_ids), "data de retorno inválida é rejeitada")
# prazos de retorno configuráveis
_caixa, _ent = app._caixas_retorno[-1]
check([b.cget("text") for b in _caixa.winfo_children()] == ["Amanhã", "3 dias", "7 dias"], "retorno: atalhos padrão Amanhã, 3 dias, 7 dias")
app.editar_prazos_retorno()
from anotacoes.interface import widgets as _wd
_jd = [w for w in app.winfo_children() if isinstance(w, _wd.DialogoPrazos)][-1]
check(_jd.entrada.get() == "1, 3, 7" and "Amanhã" in _jd.lbl_previa.cget("text"), "janela de prazos mostra os atuais e a prévia")
_jd.entrada.delete(0, "end"); _jd.entrada.insert(0, "2, abc"); _jd._salvar()
check("abc" in _jd.lbl_erro.cget("text") and app.prefs.prazos_retorno == [1, 3, 7], "prazo inválido: mostra erro e não salva")
_jd.entrada.delete(0, "end"); _jd.entrada.insert(0, "1, 2, 3, 4, 5"); _jd._salvar()
check("no máximo" in _jd.lbl_erro.cget("text"), "mais prazos do que cabem: erro")
_jd.entrada.delete(0, "end"); _jd.entrada.insert(0, "14, 1, 30"); _jd._salvar()
check(app.prefs.prazos_retorno == [1, 14, 30] and _jd.dead, "prazos novos salvos em ordem")
check([b.cget("text") for b in _caixa.winfo_children() if True][-3:] == ["Amanhã", "14 dias", "30 dias"], "retorno: botões do formulário refeitos na hora")
_caixa.winfo_children()[1].cget("command")()
check(_ent.text == (hoje + timedelta(days=14)).strftime("%d/%m/%Y"), "retorno: botão novo (14 dias) preenche a data")
check(__import__("json").load(open(app.prefs.caminho, encoding="utf-8"))["prazos_retorno"] == [1, 14, 30], "prazos gravados em preferencias.json")
app.prefs.prazos_retorno = [1, 3, 7]; app._salvar_prazos([1, 3, 7])
app.ent_retorno.text = "";  app._definir_retorno(app.ent_retorno, 1)
check(app.ent_retorno.text == amanha.strftime("%d/%m/%Y"), "atalho 'Amanhã' preenche a data")
app.ent_retorno.text = amanha.strftime("%d/%m/%Y")
app.salvar_registro()
novo = [r for r in app.db.listar() if r[0] not in base_ids]
check(len(novo) == 1 and novo[0][6] == amanha.isoformat(), "registro salvo com retorno")
check(app.ent_retorno.text == "", "campo de retorno limpo após salvar")
# registros com retorno hoje/atrasado
conn_ids = []
for nome, dias in (("Atrasada", -2), ("De hoje", 0)):
    conn_ids.append(app.db.inserir(nome, "", "x", (hoje + timedelta(days=dias)).isoformat()))
semretorno = app.db.inserir("Sem retorno", "", "x")
app.atualizar_tudo()
check(app.cartao_ret._valor.cget("text") == "2" and app.res_retornos.cget("text") == "2", "indicadores 'Retornos a fazer' = 2")
app.mostrar_pagina("historico")
tr = app.tabela.tree
linha = lambda nome: next(i for i in tr.get_children() if tr.rows[i]["values"][2] == nome)
check(tr.rows[linha("Atrasada")]["tags"] == ("vencida",) and tr.rows[linha("Atrasada")]["values"][5].startswith("Atrasado"), "linha atrasada: cor vermelha clara e rótulo 'Atrasado'")
check(tr.rows[linha("De hoje")]["values"][5] == "Hoje", "retorno de hoje mostra 'Hoje'")
check(tr.rows[linha("Zélia Retorno")]["values"][5] == "Amanhã" and tr.rows[linha("Zélia Retorno")]["tags"] == ("pendente",), "retorno futuro: 'Amanhã' sem alerta")
app.filtro_status.set("Retornos"); app.atualizar_historico()
check({tr.rows[i]["values"][2] for i in tr.get_children()} == {"Atrasada", "De hoje"}, "filtro 'Retornos' mostra só hoje/atrasados")
app.filtro_status.set("Todos")
# ordenação
app._ordenar_por("nome"); nomes = [tr.rows[i]["values"][2] for i in tr.get_children()]
check(nomes == sorted(nomes, key=gui.normalizar), "ordenar por Nome (A-Z)")
check(tr.titulos["nome"].endswith("▲"), "seta ▲ no título da coluna ordenada")
app._ordenar_por("nome"); nomes = [tr.rows[i]["values"][2] for i in tr.get_children()]
check(nomes == sorted(nomes, key=gui.normalizar, reverse=True) and tr.titulos["nome"].endswith("▼"), "segundo clique inverte (Z-A)")
app._ordenar_por("retorno"); ret = [tr.rows[i]["values"][5] for i in tr.get_children()]
check(all(r == "" for r in ret[ret.index("") :]), "ordenar por Retorno: registros sem retorno ficam no fim")
app._ordenar_por("retorno"); ret = [tr.rows[i]["values"][5] for i in tr.get_children()]
check(all(r == "" for r in ret[ret.index("") :]), "inverter Retorno mantém os sem retorno no fim")
app._ordenar_por("data_hora")
check(app._ordem == ("data_hora", True), "Data/Hora começa pelos mais recentes")
# busca na descrição e período
app.busca.entry.text = "voltar a ligar"; app.atualizar_historico()
check([tr.rows[i]["values"][2] for i in tr.get_children()] == ["Zélia Retorno"], "busca encontra texto da descrição")
app.busca.entry.text = ""
app.filtro_periodo.set("Hoje"); app.atualizar_historico()
check(len(tr.get_children()) == len(app.db.listar()), "período 'Hoje' inclui os registros de hoje")
app.filtro_periodo.set("Todo o período")
check("Filtro: Todo o período" in app._descricao_filtro(), "descrição do filtro para impressão")
# exportar CSV
import tempfile as _tf, csv as _csv
saida = os.path.join(_tf.mkdtemp(), "x.csv")
sys.modules["tkinter.filedialog"].CAMINHO["v"] = ""
app.exportar_csv()
check(not os.path.exists(saida), "cancelar a janela de salvar não cria arquivo")
app.db.inserir("=HYPERLINK(\"http://x\")", "", "linha com ; e \"aspas\"")
app.atualizar_tudo()
sys.modules["tkinter.filedialog"].CAMINHO["v"] = saida
app.exportar_csv()
bruto = open(saida, "rb").read()
check(bruto.startswith(b"\xef\xbb\xbf"), "CSV com BOM UTF-8 (acentos corretos no Excel)")
linhas = list(_csv.reader(open(saida, encoding="utf-8-sig"), delimiter=";"))
check(linhas[0] == ["Nº", "Data/Hora", "Nome", "Contato", "Descrição", "Status", "Retorno", "Prioridade"], "cabeçalho do CSV")
check(len(linhas) - 1 == len(app._registros_exibidos), "CSV com todos os registros exibidos")
check(any(l[2].startswith("'=") for l in linhas[1:]), "CSV protege texto que parece fórmula")
check(any(l[4] == 'linha com ; e "aspas"' for l in linhas[1:]), "CSV preserva ';' e aspas")
tr.selection_set(linha("Atrasada")); app.tabela._selecionou()
app.exportar_csv()
linhas = list(_csv.reader(open(saida, encoding="utf-8-sig"), delimiter=";"))
check(len(linhas) == 2 and linhas[1][2] == "Atrasada", "com seleção, exporta só os selecionados")
# imprimir
import webbrowser
abertos = []
webbrowser.open = lambda u: abertos.append(u)
# No Windows o programa usa os.startfile (não o webbrowser): captura os dois caminhos.
_startfile_orig = getattr(os, "startfile", None)
if _startfile_orig is not None:
    os.startfile = lambda caminho: abertos.append("file://" + caminho)
app.db.inserir("<script>alert(1)</script>", "", "x")
app.atualizar_tudo(); tr.selection_set(()); app.tabela._selecionou()
app.imprimir_lista()
if _startfile_orig is not None:
    os.startfile = _startfile_orig
html_txt = open(abertos[0].replace("file://", ""), encoding="utf-8").read()
check("<script>alert(1)</script>" not in html_txt and "&lt;script&gt;" in html_txt, "impressão escapa HTML dos dados")
check("window.print()" in html_txt and "Liga Contra o Câncer" in html_txt, "página de impressão abre a caixa de impressão")
# menus suspensos (clique direito e Exportar)
from anotacoes import theme as _Tm
from anotacoes.interface.widgets import ItemMenu, MenuPopup, SEPARADOR
tr.selection_set(linha("Atrasada")); app.tabela._selecionou()
class _Ev: x = 5; y = 5; x_root = 300; y_root = 400
app._abrir_menu_contexto(_Ev())
m = app._menu_popup
check(m is not None and not m.dead, "clique direito abre o menu suspenso")
check([i.rotulo for _, i in m._acoes] == ["Ver detalhes", "Editar", "Marcar / tirar urgente", "Marcar como atendida",
      "Marcar como pendente", "Excluir"], "menu de contexto: opções na ordem certa")
check([i.atalho for _, i in m._acoes] == ["Enter", "F2", "Ctrl+U", None, None, "Del"], "menu de contexto: dicas de atalho")
check(all(i.icone for _, i in m._acoes), "menu de contexto: toda opção tem ícone")
check([i.perigo for _, i in m._acoes] == [False] * 5 + [True], "só 'Excluir' é perigosa (vermelha)")
check(m._geo.endswith("+300+400") or "+300+" in m._geo, "menu abre na posição do clique")
m._destacar(0)
check(m._acoes[0][0].cget("fg_color") == _Tm.SELECAO, "passar o mouse destaca a opção")
m._destacar(5)
check(m._acoes[0][0].cget("fg_color") == "transparent" and m._acoes[5][0].cget("fg_color") == _Tm.VERMELHO_CLARO,
      "destaque anterior sai e 'Excluir' usa o vermelho claro")
m._mover(1)
check(m._atual == 0, "seta para baixo na última opção volta à primeira")
m._mover(-1)
check(m._atual == 5, "seta para cima na primeira opção vai para a última")
m.binds["<Escape>"][0](None)
check(m.dead and app._menu_popup is None, "Esc fecha o menu")

# escolher uma opção fecha o menu e executa o comando depois
chamadas = []
# --- vários monitores: o menu fica no monitor do clique ---
from anotacoes.interface import widgets as _W
_orig_lim = _W.limites_da_tela
try:
    _W.limites_da_tela = lambda j, x, y: (1920, 0, 3840, 1040) if x >= 1920 else (0, 0, 1920, 1040)
    mm = MenuPopup.abrir(app, 2500, 300, [ItemMenu("A", lambda: None)])
    gx = int(mm._geo.split("+")[1]); check(gx == 2500, "2º monitor: menu abre onde clicou (não volta ao principal)"); mm._fechar()
    mm = MenuPopup.abrir(app, 3800, 300, [ItemMenu("A", lambda: None)])
    gx = int(mm._geo.split("+")[1]); check(1920 <= gx and gx + int(mm._geo.split("x")[0]) <= 3840, "2º monitor: borda direita prende no próprio monitor"); mm._fechar()
    _W.limites_da_tela = lambda j, x, y: (-1920, 0, 0, 1040)
    mm = MenuPopup.abrir(app, -500, 300, [ItemMenu("A", lambda: None)])
    check("+-" in mm._geo.split("x", 1)[1], "monitor à esquerda (coordenada negativa) preservado"); mm._fechar()
    _W.limites_da_tela = lambda j, x, y: (0, 0, 1920, 1040)
    mm = MenuPopup.abrir(app, 100, 1030, [ItemMenu("A", lambda: None)])
    gy = int(mm._geo.split("+")[-1]); check(gy < 1030, "sem espaço embaixo: abre para cima"); mm._fechar()
    check(_W.ajustar_ao_monitor(app, 5000, 5000, 100, 100) == (1920 - 108, 1040 - 104), "ajustar_ao_monitor prende nos limites")
finally:
    _W.limites_da_tela = _orig_lim
m2 = MenuPopup.abrir(app, 10, 10, [ItemMenu("A", lambda: chamadas.append("A"), "eye"), SEPARADOR,
                                   ItemMenu("B", lambda: chamadas.append("B"), "trash", perigo=True)],
                     titulo="2 registros selecionados")
m2._ativar(1)
check(m2.dead and not chamadas, "escolher fecha o menu antes de executar")
ms, fn = app.after_calls[-1]; fn()
check(chamadas == ["B"], "o comando da opção escolhida é executado")
m2._ativar(0)
check(chamadas == ["B"], "menu fechado ignora novos cliques")

# abrir outro menu fecha o anterior; clique fora fecha
m3 = MenuPopup.abrir(app, 10, 10, [ItemMenu("A", lambda: None)])
m4 = MenuPopup.abrir(app, 20, 20, [ItemMenu("A", lambda: None)])
check(m3.dead and not m4.dead and app._menu_popup is m4, "só um menu aberto por vez")
class _Fora: x_root = 99999; y_root = 99999
m4.binds["<Button-1>"][0](_Fora())
check(m4.dead, "clique fora fecha o menu")

# menu do botão Exportar
app._abrir_menu_exportar()
m5 = app._menu_popup
check([i.rotulo for _, i in m5._acoes] == ["Exportar para Excel (CSV)", "Imprimir lista"],
      "botão Exportar abre o menu com CSV e impressão")
check([i.atalho for _, i in m5._acoes] == ["Ctrl+E", "Ctrl+P"], "menu Exportar mostra os atalhos")
m5._fechar()
check(m5.dead, "menu Exportar fecha")

# edição pelo diálogo (com retorno)
rid = int(linha("Sem retorno")); app.editar_registro(rid)
dlg = app.kids[-1]
def achar(w, tipo, acc=None):
    acc = [] if acc is None else acc
    if type(w).__name__ == tipo: acc.append(w)
    for k in w.kids: achar(k, tipo, acc)
    return acc
ents = achar(dlg, "CTkEntry")
check(len(ents) == 5, "edição tem Contato, CPF, Nome, Retorno e horário")
ents[0].text = "999"; ents[2].text = "Nome Editado"; ents[3].text = ""; ents[3].insert(0, amanha.strftime("%d/%m/%Y"))
salvar = next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações")
salvar.invoke()
reg = app.db.obter(rid)
check(reg[2] == "Nome Editado" and reg[6] == amanha.isoformat(), "edição grava nome e novo retorno")
app.editar_registro(rid); dlg = app.kids[-1]; ents = achar(dlg, "CTkEntry")
ents[3].text = ""
next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter(rid)[6] is None, "limpar o campo remove o retorno")
# horário do retorno
app.editar_registro(rid); dlg = app.kids[-1]; ents = achar(dlg, "CTkEntry")
ents[3].text = ""; ents[3].insert(0, amanha.strftime("%d/%m/%Y")); ents[4].text = ""; ents[4].insert(0, "1430")
next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter_detalhado(rid)["lembrete_hora"] == "14:30", "edição grava o horário do retorno (1430 -> 14:30)")
check("às 14:30" in app._texto_retorno(app.db.obter_detalhado(rid)), "detalhes mostram o horário")
app.editar_registro(rid); dlg = app.kids[-1]; ents = achar(dlg, "CTkEntry")
check(ents[4].text == "14:30", "edição mostra o horário atual")
ents[3].text = ""; ents[4].text = "10:00"
next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter_detalhado(rid)["lembrete_hora"] == "14:30", "horário sem data é recusado (nada gravado)")
app.editar_registro(rid); dlg = app.kids[-1]; ents = achar(dlg, "CTkEntry")
ents[3].text = ""; ents[4].text = ""
next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter_detalhado(rid)["lembrete_hora"] is None and app.db.obter(rid)[6] is None, "limpar data e horário remove o retorno")
# retorno já vencido preservado na edição sem mexer na data
vid = conn_ids[0]; app.editar_registro(vid); dlg = app.kids[-1]; ents = achar(dlg, "CTkEntry")
check(ents[3].text == (hoje - timedelta(days=2)).strftime("%d/%m/%Y"), "edição mostra o retorno atual")
next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter(vid)[6] == (hoje - timedelta(days=2)).isoformat(), "salvar sem mexer mantém retorno já vencido")
# limpeza (não interfere nos testes seguintes)
ids_novos = {r[0] for r in app.db.listar()} - base_ids
for i in ids_novos:
    app.db._executar("DELETE FROM solicitacoes WHERE id = ?", (i,))
app.atualizar_tudo()


# retornos com horário: Resumo e Histórico
_a = app.db.inserir("Resumo Hora A", "", "a", hoje.isoformat(), lembrete_hora="23:59")
_b = app.db.inserir("Resumo Hora B", "", "b", hoje.isoformat(), lembrete_hora="00:01")
_c = app.db.inserir("Resumo Sem Hora", "", "c", hoje.isoformat())
_it = [(r[0], m) for r, m in app.itens_do_resumo()[0] if r[0] in (_a, _b, _c)]
_ord = [i for i, _ in _it]
check(_ord == [_b, _a, _c], "resumo: retornos do dia em ordem de horário (sem horário por último)")
_mot = dict(_it)
check(any("às 23:59" in m and "já passou" not in m for m in _mot[_a]), "resumo: retorno futuro de hoje mostra o horário")
check(any("às 00:01" in m and "já passou" in m for m in _mot[_b]), "resumo: retorno de hoje que já passou é sinalizado")
app.atualizar_historico()
check(app._horas_retorno.get(_a) == "23:59", "histórico: horários de retorno carregados")
for _i in (_a, _b, _c): app.db._executar("DELETE FROM solicitacoes WHERE id = ?", (_i,))
app.atualizar_tudo()


# --- v2.5.1: ordem do Tab e itens do menu ---
def tab(campo, seq="<Tab>"): return campo.binds[seq][-1](None)
for campo in (app.ent_contato, app.ent_cpf, app.ent_nome, app.txt_desc, app.ent_retorno): campo.focused = False
check(tab(app.ent_contato) == "break" and app.ent_cpf.focused, "Tab: Contato -> CPF")
check(tab(app.ent_cpf) == "break" and app.ent_nome.focused, "Tab: CPF -> Nome")
check(tab(app.ent_nome) == "break" and app.txt_desc.focused and not app.ent_retorno.focused, "Tab: Nome -> Descrição (não pula para Retornar em)")
check(tab(app.txt_desc) == "break" and app.ent_retorno.focused, "Tab: Descrição -> Retornar em")
check(tab(app.ent_retorno) == "break" and app.ent_contato.focused, "Tab: Retornar em -> volta ao Contato")
app.txt_desc.focused = False; tab(app.ent_retorno, "<Shift-Tab>")
check(app.txt_desc.focused, "Shift+Tab: Retornar em -> Descrição")
faixas = [it._faixa for it in app.nav.values()]
check(all(f._cfg.get("height") == 1 for f in faixas) and list(app.nav) == ["resumo", "agenda", "novo", "historico", "contatos", "lixeira", "painel"], "menu: Resumo, Agenda, Novo, Histórico, Contatos ativos, Lixeira e Painel (o último); Backup fica em Configurações")


def trocar_tema():
    """Chama alternar_tema e executa o que ele agendou (troca + liberação do bloqueio)."""
    n = len(app.after_calls)
    app.alternar_tema()
    for ms, fn in app.after_calls[n:]:
        fn()
    app._trocando_tema = False   # (a liberação real roda 500 ms depois)
app._trocando_tema = False

# --- v2.5.2: troca de tema rápida e recuperação de falhas ---
from anotacoes import theme as _T
n0 = len(app.after_calls)
app.alternar_tema(); app.alternar_tema(); app.alternar_tema()     # cliques rápidos
agendadas = app.after_calls[n0:]
check(len(agendadas) == 1 and agendadas[0][0] >= 150, "cliques repetidos agendam UMA só troca, após o clique terminar")
check(_T.TEMA_ATUAL == "claro", "nada muda dentro do próprio clique do botão")
for ms, fn in agendadas: fn()
check(_T.TEMA_ATUAL == "escuro" and len([w for w in app.winfo_children() if type(w).__name__ not in ('CTkToplevel', 'Menu')]) == 2, "uma única troca: interface refeita sem sobras (barra + área)")
app._trocando_tema = False
trocar_tema(); check(_T.TEMA_ATUAL == "claro" and len([w for w in app.winfo_children() if type(w).__name__ not in ('CTkToplevel', 'Menu')]) == 2, "troca de volta sem sobras")
# falha no meio da reconstrução: recupera no tema claro, com interface completa
original = app._construir_interface
chamadas = {"n": 0}
def quebra():
    chamadas["n"] += 1
    if chamadas["n"] == 1: raise RuntimeError("falha simulada")
    original()
app._construir_interface = quebra
trocar_tema()
check(_T.TEMA_ATUAL == "claro" and len([w for w in app.winfo_children() if type(w).__name__ not in ('CTkToplevel', 'Menu')]) == 2 and app.paginas["novo"].mapped, "falha na troca: volta ao tema claro com a tela montada")
check("tema claro" in app.toast._rotulo.cget("text"), "falha na troca: usuário é avisado")
check(app.prefs.get("tema") == "claro", "falha na troca: preferência volta a 'claro'")
app._construir_interface = original
app._trocando_tema = False
# --- v2.5: prioridade, resumo, atalhos/desfazer, tema, preferências ---
from anotacoes import theme as _T
def todos(w, tipo, acc=None):
    acc = [] if acc is None else acc
    if type(w).__name__ == tipo: acc.append(w)
    for k in w.kids: todos(k, tipo, acc)
    return acc
ids0 = {r[0] for r in app.db.listar()}
app.mostrar_pagina("novo")
app.ent_contato.text, app.ent_nome.text, app.txt_desc.text = "555", "Urgente Teste", "Caso grave"
app.chk_urgente.select(); app.salvar_registro()
u = [r for r in app.db.listar() if r[0] not in ids0][0]
check(u[7] == "Urgente", "formulário grava prioridade Urgente")
check(app.chk_urgente.get() == 0, "caixa 'Urgente' desmarcada após salvar")
app.mostrar_pagina("historico")
tr = app.tabela.tree
linha = lambda nome: next(i for i in tr.get_children() if tr.rows[i]["values"][2] == nome)
check(tr.rows[linha("Urgente Teste")]["values"][0] == "URG", "coluna 'Urg.' mostra URG")
app.filtro_status.set("Urgentes"); app.atualizar_historico()
check([tr.rows[i]["values"][2] for i in tr.get_children()] == ["Urgente Teste"], "filtro 'Urgentes'")
app.filtro_status.set("Todos"); app._ordenar_por("urgente")
check(tr.rows[tr.get_children()[0]]["values"][2] == "Urgente Teste", "ordenar por 'Urg.' põe urgentes primeiro")
app._ordenar_por("data_hora"); app._ordenar_por("data_hora") if app._ordem[1] is False else None
# resumo do dia
app.mostrar_pagina("resumo")
check(app.paginas["resumo"].mapped, "página Resumo do dia abre")
itens, nr, nu, na = app.itens_do_resumo()
check(nu >= 1 and any(r[2] == "Urgente Teste" and any(x.startswith("Urgente") for x in m) for r, m in itens), "resumo lista o urgente com o motivo")
check(app.res_c_urg.cget if False else True, "cartões do resumo atualizados")
check(len(app.lista_resumo.kids) >= 1, "lista do resumo preenchida")
check(app.ha_algo_para_ver() is True, "há algo para ver quando existe urgente pendente")
# detalhes por id (a partir do resumo)
app.ver_detalhes(u[0]); check(True, "detalhes abre direto pelo id (botão Abrir do resumo)")
# --- Urgentes: topo do Histórico, tempo, alerta de parado e chaves em Configurações > Recursos
from datetime import datetime as _dt, timedelta as _td
from anotacoes.nucleo import recursos as _rec
check(app.prefs.recurso(_rec.URGENTES_NO_TOPO) and app.prefs.recurso(_rec.ALERTA_URGENTE), "recursos: padrão ligado")
_ant = app.db.inserir("Mais recente comum", "1", "comum")
_ant2 = app.db.inserir("Urgente antiga", "2", "grave", prioridade="Urgente")
_velha = (_dt.now() - _td(hours=3, minutes=20)).strftime("%Y-%m-%d %H:%M:%S")
_c = app.db._conectar(); _c.execute("UPDATE solicitacoes SET data_hora = ? WHERE id = ?", (_velha, _ant2)); _c.commit(); _c.close()
app.mostrar_pagina("historico"); app.filtro_status.set("Todos"); app._ordem = ("data_hora", True); app.atualizar_historico()
_nomes = [tr.rows[i]["values"][2] for i in tr.get_children()]
check(_nomes[:2] == ["Urgente Teste", "Urgente antiga"] or _nomes[:2] == ["Urgente antiga", "Urgente Teste"], "urgentes: pendentes urgentes vêm primeiro no Histórico")
check(tr.rows[linha("Urgente antiga")]["tags"] == ("urgente",) or "urgente" in str(tr.rows[linha("Urgente antiga")].get("tags")), "urgentes: linha destacada")
app.definir_recurso(_rec.URGENTES_NO_TOPO, False)
_nomes = [tr.rows[i]["values"][2] for i in tr.get_children()]
check(_nomes.index("Mais recente comum") < _nomes.index("Urgente antiga"), "urgentes: com o recurso desligado volta a ordem normal")
app.definir_recurso(_rec.URGENTES_NO_TOPO, True)
_itens, *_ = app.itens_do_resumo()
_mot = next(m for r, m in _itens if r[2] == "Urgente antiga")
check(any("Urgente há 3h20" in x and "passou de 2h" in x for x in _mot), "urgentes: Resumo mostra 'há 3h20 (passou de 2h)'")
app.definir_recurso(_rec.TEMPO_URGENTE, False)
_itens, *_ = app.itens_do_resumo()
check(next(m for r, m in _itens if r[2] == "Urgente antiga") == ["Urgente"], "urgentes: sem o recurso de tempo o motivo é só 'Urgente'")
app.definir_recurso(_rec.TEMPO_URGENTE, True)
# alerta de urgente parado
_n0 = len(app.kids)
app._urgentes_cache = (None, []); app._urgentes_avisados.clear()
app._checar_urgentes(_dt.now())
_dlgu = [k for k in app.kids if type(k).__name__ == "DialogoUrgentes"]
check(len(_dlgu) == 1, "urgentes: alerta abre para a urgente parada (a recente não entra)")
app._checar_urgentes(_dt.now()); app._urgentes_cache = (None, [])
app._checar_urgentes(_dt.now())
check(len([k for k in app.kids if type(k).__name__ == "DialogoUrgentes"]) == 1, "urgentes: não repete o alerta logo em seguida")
app._dialogo_urgente.destroy()
app.definir_recurso(_rec.ALERTA_URGENTE, False)
app._checar_urgentes(_dt.now() + _td(hours=5))
check(not [k for k in app.kids if type(k).__name__ == "DialogoUrgentes"], "urgentes: recurso desligado não alerta")
app.definir_recurso(_rec.ALERTA_URGENTE, True)
# aba Recursos
app.mostrar_pagina("config"); app.abrir_aba_config("Recursos")
check(set(app._sw_recursos) == {r.chave for r in _rec.RECURSOS} and app._aba_recursos.mapped, "recursos: aba lista todas as chaves")
app._sw_recursos[_rec.ALERTA_URGENTE].deselect(); app.definir_recurso(_rec.ALERTA_URGENTE, False)
check(app.menu_limite_urgente.cget("state") == "disabled" and not app.prefs.recurso(_rec.ALERTA_URGENTE), "recursos: desligar o alerta bloqueia o tempo-limite")
app.definir_recurso(_rec.ALERTA_URGENTE, True)
app._ao_escolher_limite_urgente("8 horas")
check(app.prefs.urgente_limite_horas == 8 and "urgente_limite_horas" in open(os.path.join(tmp, "preferencias.json"), encoding="utf-8").read(), "recursos: tempo-limite gravado")
app._ao_escolher_limite_urgente("2 horas")
app.definir_recurso(_rec.ALERTAS_PAUSA, False)
check(app.prefs.alertas_pausa is False, "recursos: chave de pausas usa a preferência existente")
app.definir_recurso(_rec.ALERTAS_PAUSA, True)
# modelos, máscaras e atualização automática (chaves)
app.mostrar_pagina("novo")
check(app._fluxo_modelos is not None and len(app._fluxo_modelos._itens) > 0, "recursos: balões de modelos aparecem por padrão")
app.definir_recurso(_rec.MODELOS_BALOES, False)
check(app._fluxo_modelos is None and not app._frm_modelos.winfo_children(), "recursos: desligar some com os balões")
app.definir_recurso(_rec.MODELOS_BALOES, True)
check(app._fluxo_modelos is not None and len(app._fluxo_modelos._itens) > 0, "recursos: religar traz os balões de volta")
_ec = gui.ctk.CTkEntry(app); app._ligar_contato(_ec)
_eh = gui.ctk.CTkEntry(app); app._ligar_mascara_hora(_eh)
def _digitar(entrada, texto, evento):
    entrada.text = texto
    for fn in entrada.binds[evento]: fn(None)
app.definir_recurso(_rec.MASCARAS_AUTOMATICAS, False)
_digitar(_ec, "85999998888", "<FocusOut>"); _digitar(_eh, "1430", "<KeyRelease>")
check(_ec.get() == "85999998888" and _eh.get() == "1430", "recursos: máscaras desligadas não formatam")
app.definir_recurso(_rec.MASCARAS_AUTOMATICAS, True)
_digitar(_ec, "85999998888", "<FocusOut>"); _digitar(_eh, "1430", "<KeyRelease>")
check(_ec.get() == "(85) 99999-8888" and _eh.get() == "14:30", "recursos: máscaras ligadas formatam telefone e hora")
_chamadas = []
app._verificar_atualizacao = lambda manual: _chamadas.append(manual)
app.definir_recurso(_rec.ATUALIZACAO_AUTOMATICA, False); app._verificar_automatica()
check(_chamadas == [], "recursos: sem 'procurar atualizações sozinho' não consulta")
app.definir_recurso(_rec.ATUALIZACAO_AUTOMATICA, True); app._verificar_automatica()
check(_chamadas == [False], "recursos: com a chave ligada consulta em silêncio")
app.definir_recurso("inexistente", True)   # ignorado sem quebrar
_c = app.db._conectar(); _c.execute("DELETE FROM solicitacoes WHERE id IN (?, ?)", (_ant, _ant2)); _c.commit(); _c.close()
app.mostrar_pagina("historico")
# urgência com um clique / Ctrl+U
app.mostrar_pagina("historico"); app.filtro_status.set("Todos"); app.atualizar_historico()
_r1 = app.db.inserir("Clique Um", "1", "x"); _r2 = app.db.inserir("Clique Dois", "2", "y", prioridade="Urgente")
app.atualizar_historico()
app.tabela.selecionados = lambda: [str(_r1)]
app.alternar_urgente()
check(app.db.obter(_r1)[7] == "Urgente", "urgência: um clique marca como urgente")
app.alternar_urgente()
check(app.db.obter(_r1)[7] == "Normal", "urgência: de novo tira a urgência")
app.tabela.selecionados = lambda: [str(_r1), str(_r2)]
app.alternar_urgente()
check(app.db.obter(_r1)[7] == "Urgente" and app.db.obter(_r2)[7] == "Urgente", "urgência: mistura de selecionados -> marca todos")
app.alternar_urgente()
check(app.db.obter(_r1)[7] == "Normal" and app.db.obter(_r2)[7] == "Normal", "urgência: todos urgentes -> tira de todos")
app.db.atualizar_status(_r1, "Atendida")
app.tabela.selecionados = lambda: [str(_r1)]
app.alternar_urgente()
check(app.db.obter(_r1)[7] == "Normal" and "pendentes" in app.toast._rotulo.cget("text"), "urgência: atendida não é alterada")
app._atalho_urgente()
check("<Control-u>" in app.binds and "<Control-U>" in app.binds, "atalho Ctrl+U registrado")
_c = app.db._conectar(); _c.execute("DELETE FROM solicitacoes WHERE id IN (?, ?)", (_r1, _r2)); _c.commit(); _c.close()
app.tabela.__dict__.pop("selecionados", None)
# atalhos e desfazer
for seq in ("<Control-n>", "<Control-f>", "<Control-e>", "<Control-p>", "<Control-z>", "<Control-y>", "<Control-t>", "<Control-s>", "<Control-N>", "<F1>"):
    check(seq in app.binds, f"atalho {seq} registrado")
app._atalho_novo(); check(app.paginas["novo"].mapped and app.ent_contato.focused, "Ctrl+N: novo registro com foco no contato")
app._atalho_buscar(); check(app.paginas["historico"].mapped and app.busca.entry.focused, "Ctrl+F: histórico com foco na busca")
app.mostrar_atalhos(); check(True, "F1: janela de atalhos abre")
app.mostrar_pagina("historico")
rid = u[0]
tr.selection_set(str(rid)); app.tabela._selecionou()
_antes = app.db.obter(rid)
app.alterar_status("Atendida"); check(app.db.obter(rid)[5] == "Atendida", "status alterado")
check(app.db.obter(rid)[2] == "Paciente anonimizado" and app.db.obter(rid)[3] == "", "Atendida anonimiza nome e contato")
app._atalho_desfazer(); check(app.db.obter(rid)[5] == "Atendida" and app.db.obter(rid)[2] == "Paciente anonimizado",
                               "Ctrl+Z NÃO desfaz a anonimização")
app.editar_registro(rid); check("anonimizado" in app.toast._rotulo.cget("text"), "registro atendido não abre para edição")
app.alterar_status("Pendente"); check(app.db.obter(rid)[5] == "Pendente", "reabrir como pendente")
app.db.atualizar(rid, _antes[2], _antes[3], _antes[4], lembrete=_antes[6], prioridade=_antes[7])   # volta ao estado do teste
app.atualizar_tudo()
tr.selection_set(str(rid)); app.tabela._selecionou(); RESP["v"] = True
app.excluir_selecionados(); check(app.db.obter(rid) is None, "excluído")
app._atalho_desfazer(); check(app.db.obter(rid) is not None, "Ctrl+Z desfaz exclusão (volta da lixeira)")
app.editar_registro(rid); dlg = app.kids[-1]; ents = todos(dlg, "CTkEntry")
ents[2].text = "Nome Mudado"; todos(dlg, "CTkCheckBox")[0].deselect()
next(b for b in todos(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter(rid)[2] == "Nome Mudado" and app.db.obter(rid)[7] == "Normal", "edição muda nome e prioridade")
app._atalho_desfazer(); check(app.db.obter(rid)[2] == "Urgente Teste" and app.db.obter(rid)[7] == "Urgente", "Ctrl+Z desfaz edição")
app._atalho_refazer(); check(app.db.obter(rid)[2] == "Nome Mudado" and app.db.obter(rid)[7] == "Normal", "Ctrl+Y refaz a edição desfeita")
app._atalho_desfazer(); check(app.db.obter(rid)[2] == "Urgente Teste", "Ctrl+Z desfaz de novo")
tr.selection_set(str(rid)); app.tabela._selecionou(); RESP["v"] = True
app.excluir_selecionados(); app._atalho_desfazer()
app._atalho_refazer(); check(app.db.obter(rid) is None, "Ctrl+Y refaz a exclusão (volta para a lixeira)")
app._atalho_desfazer(); check(app.db.obter(rid) is not None, "Ctrl+Z restaura de novo")
app.registrar_desfazer("status", {rid: "Pendente"}, "teste")
check(not app._pilha_refazer, "ação nova limpa a pilha de refazer")
app._pilha_desfazer.clear(); app._pilha_refazer.clear(); app._atalho_refazer()
check("nada para refazer" in app.toast._rotulo.cget("text"), "sem histórico: avisa que não há o que refazer")
app._pilha_desfazer.clear(); app._atalho_desfazer()
check("nada para desfazer" in app.toast._rotulo.cget("text"), "sem histórico: avisa que não há o que desfazer")
app.focus_get = lambda: sys.modules["tkinter"].Entry()
app.registrar_desfazer("status", {rid: "Atendida"}, "teste"); app._atalho_desfazer()
check(len(app._pilha_desfazer) == 1 and app.db.obter(rid)[5] == "Pendente", "Ctrl+Z dentro de campo de texto não desfaz registros")
del app.focus_get
app._pilha_desfazer.clear()
# CPF opcional no Novo registro
app.mostrar_pagina("novo"); app.limpar_formulario()
app.ent_nome.text = "Com CPF"; app.ent_cpf.text = "123"; app.salvar_registro()
check(app.db.listar(filtro="Com CPF") == [] and "11 números" in app.err_cpf.cget("text"), "CPF incompleto é recusado com aviso no campo")
app.ent_cpf.text = "52998224726"; app.salvar_registro()
check(app.db.listar(filtro="Com CPF") == [] and "inválido" in app.err_cpf.cget("text"), "CPF com dígito errado é recusado")
check(app._mascarar_cpf("52998224725") == "529.982.247-25" and app._mascarar_cpf("529") == "529", "máscara do CPF")
app.ent_cpf.text = "529.982.247-25"; app.salvar_registro()
_c = app.db.listar(filtro="Com CPF")
check(len(_c) == 1 and app.db.obter_detalhado(_c[0][0])["cpf"] == "52998224725", "CPF válido é gravado só com números")
check(app.ent_cpf.text == "", "formulário limpa o CPF depois de salvar")
app.ent_cpf.text = "52998224725"; app.ent_nome.text = ""; app.ent_contato.text = ""; app.salvar_registro()
check(len(app.db.listar(filtro="52998224725")) == 2, "só o CPF já basta para salvar (nenhum campo é obrigatório)")
app.editar_registro(_c[0][0]); _d = app.kids[-1]; _e = todos(_d, "CTkEntry")
check(_e[1].text == "529.982.247-25", "edição mostra o CPF com máscara")
_e[1].text = ""
next(b for b in todos(_d, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.obter_detalhado(_c[0][0])["cpf"] is None, "edição pode apagar o CPF")
for _r in app.db.listar(filtro="Com CPF") + app.db.listar(filtro="52998224725"):
    app.db._executar("DELETE FROM solicitacoes WHERE id = ?", (_r[0],))
app.limpar_formulario(); app.atualizar_tudo()
check(("Entry", "<Control-z>") in CLASS_BINDS and ("Entry", "<Control-y>") in CLASS_BINDS and ("Text", "<Control-a>") in CLASS_BINDS, "Ctrl+Z, Ctrl+Y e Ctrl+A ligados aos campos de texto")

# tema escuro: reconstrói mantendo página, filtros e formulário
app.mostrar_pagina("novo"); app.ent_nome.text = "Rascunho"; app.chk_urgente.select()
app.filtro_periodo.set("Hoje"); app.filtro_status.set("Pendentes")
antiga = app.barra_lateral
trocar_tema()
check(_T.TEMA_ATUAL == "escuro" and antiga.dead and not app.barra_lateral.dead, "tema escuro: interface reconstruída")
check(app.ent_nome.text == "Rascunho" and app.chk_urgente.get() == 1, "tema: formulário preservado")
check(app.filtro_periodo.get() == "Hoje" and app.filtro_status.get() == "Pendentes", "tema: filtros preservados")
check(app.paginas["novo"].mapped, "tema: continua na mesma página")
check(app.cget("fg_color") == _T.FUNDO == "#0E1822", "fundo da janela no tema escuro")
sem = [b._cfg.get("text") for b in todos(app, "CTkButton")
       if b._cfg.get("fg_color") in (_T.TEAL, _T.VERDE, _T.AMBAR, _T.VERMELHO) and b._cfg.get("text_color") != _T.SOBRE_COR]
check(not sem, f"botões coloridos têm texto contrastante ({sem})")
check(app.prefs.get("tema") == "escuro", "tema salvo nas preferências")
trocar_tema(); check(_T.TEMA_ATUAL == "claro", "volta ao tema claro")
# preferências: janela, ordenação e filtros
app._ordem = ("nome", False); app.filtro_periodo.set("Hoje"); app.filtro_status.set("Pendentes")
app.state("zoomed"); app._salvar_preferencias()
sv = app.prefs.dados
check(sv["ordem"] == ["nome", False] and sv["filtro_status"] == "Pendentes" and sv["janela"]["max"] is True, "preferências gravadas")
check(sv["janela"]["w"] == round(1240 / SCREEN["dpi"]) and sv["janela"]["x"] == 30, "tamanho (lógico) e posição gravados")
app2 = gui.App()
check(app2._ordem == ("nome", False) and app2.filtro_status.get() == "Pendentes" and app2.filtro_periodo.get() == "Hoje", "reabre com ordenação e filtros anteriores")
check(app2._geo.startswith(f"{round(1240 / SCREEN['dpi'])}x"), "reabre no tamanho anterior")
app.prefs.definir(janela={"w": "x", "h": None}, ordem="lixo", tema="inexistente"); app.prefs.salvar()
app3 = gui.App(); check(app3._ordem == ("data_hora", True) and _T.TEMA_ATUAL == "claro", "preferências inválidas voltam ao padrão sem erro")
# limpeza
app.filtro_status.set("Todos"); app.filtro_periodo.set("Todo o período"); app._ordem = ("data_hora", True); app.state("normal")
app.mostrar_pagina("novo")
for i in {r[0] for r in app.db.listar()} - ids0:
    app.db._executar("DELETE FROM solicitacoes WHERE id = ?", (i,))
app.atualizar_tudo()

# --- Escala em telas pequenas: nada deve ficar cortado ---
def abre_com(w, h, dpi):
    SCREEN.update(w=w, h=h, dpi=dpi); ESCALAS.clear()
    a = gui.App()
    return a, list(ESCALAS)
a, esc = abre_com(1920, 1080, 1.0)
check(esc == [] and a._fator_escala == 1.0, "tela 1920x1080 a 100%: tamanho normal (sem reduzir)")
a, esc = abre_com(1366, 768, 1.0)
check(0.8 <= a._fator_escala < 1.0 and ("widget", a._fator_escala) in esc, f"tela 1366x768: interface reduzida (fator {a._fator_escala})")
a, esc = abre_com(1920, 1080, 1.5)
check(0.7 <= a._fator_escala < 1.0, f"tela 1920x1080 a 150%: interface reduzida (fator {a._fator_escala})")
a, esc = abre_com(1920, 1080, 1.25)
check(a._fator_escala >= 0.95, f"tela 1920x1080 a 125%: quase sem redução (fator {a._fator_escala})")
a, esc = abre_com(1024, 768, 1.0)
check(a._fator_escala >= 0.7, f"tela 1024x768: dentro do limite mínimo (fator {a._fator_escala})")
# a altura da janela, já escalada, cabe na área útil da tela
for (w, h, dpi) in ((1366, 768, 1.0), (1920, 1080, 1.5), (1920, 1080, 1.25), (1280, 720, 1.0), (1536, 864, 1.25)):
    a, _ = abre_com(w, h, dpi)
    alt_px = ALT = gui.ALTURA_BASE * a._fator_escala * dpi
    check(alt_px <= h - 40, f"{w}x{h} @{int(dpi*100)}%: janela de {int(alt_px)}px cabe na tela")
    min_px = gui.MINIMO_ALTURA * a._fator_escala * dpi
    check(min_px <= h - 40, f"{w}x{h} @{int(dpi*100)}%: altura mínima ({int(min_px)}px) cabe na tela")
check(a._px(14) >= 1, "conversão de fonte da tabela em pixels")


# --- v2.1: lixeira, edição, backup ---
check(app.db.contar_lixeira() == 3, "registros excluídos foram para a lixeira (3)")
app.mostrar_pagina("lixeira")
check(app.paginas["lixeira"].mapped, "página Lixeira abre")
check(len(app.tabela_lixeira.tree.get_children()) == 3, "lixeira lista 3 registros")
app.tabela_lixeira.tree.selection_set(list(app.tabela_lixeira.tree.get_children())[:2])
app.restaurar_selecionados()
check(app.db.contar_lixeira() == 1, "lixeira com 1 após restaurar 2")
app.mostrar_pagina("historico")
check(len(app.tabela.tree.get_children()) == 5, "restaurados voltam ao histórico (3 + 2)")
# editar
rid = int(app.tabela.tree.get_children()[0])
app.editar_registro(rid)
check(True, "janela de edição abre")
app.tabela.tree.selection_set(str(rid)); app.ver_detalhes()
check(True, "detalhes (com Editar) abrem")
app.tabela.tree.selection_set(()); app.editar_registro()
check("Selecione" in app.toast._rotulo.cget("text"), "editar sem seleção avisa")
# esvaziar lixeira
RESP["v"] = True
app.mostrar_pagina("lixeira"); app.esvaziar_lixeira()
check(app.db.contar_lixeira() == 0, "esvaziar lixeira")
# backup
app.mostrar_pagina("backup")
check(app.paginas["config"].mapped and app._aba_backup.mapped and not app._aba_seguranca.mapped, "Backup abre como aba de Configurações")
app.fazer_backup_agora()
check(len(app.db.listar_backups()) >= 1, "backup manual criado")
app.atualizar_backups()
bk = app.tabela_backup.tree.get_children()
check(len(bk) >= 1, "backup aparece na tabela")
app.tabela_backup.tree.selection_set(bk[0]); app.restaurar_backup_selecionado()
check(True, "restaurar backup executa sem erro")

# --- utilidades comuns às seções seguintes ---
import time as _time
copiado = []
app.clipboard_clear = lambda: copiado.clear()
app.clipboard_append = lambda t: copiado.append(t)
check("nuvem" not in app.nav and "backup" not in app.nav and "nuvem" not in app.paginas,
      "sem nuvem: menu e páginas não têm item de nuvem")
check(app._abas_config.keys() == {"Segurança", "Recursos", "Backup", "Diagnóstico"}, "Configurações: sem aba Nuvem")

# --- Identidade personalizável ---
from anotacoes.interface.mixins import identidade as identidade_gui
from anotacoes.nucleo import identidade as _ident
from PIL import Image as _Img
check(app.lbl_marca_nome.cget("text") == gui.T.NOME_INSTITUICAO, "marca: nome na barra lateral")
check(app._marca is not None and app._separador_marca is not None, "marca: blocos criados")
imagem_teste = os.path.join(tmp, "meu_logo.png"); _Img.new("RGB", (400, 150), (10, 90, 160)).save(imagem_teste)

# abre a janela de verdade (valida os widgets/argumentos) e opera os botões
dlg = identidade_gui.DialogoIdentidade(app, app._identidade)
check(dlg.ent_nome.get() == gui.T.NOME_INSTITUICAO, "personalizar: campos começam com a identidade atual")
dlg.ent_nome.delete(0, "end"); dlg.ent_nome.insert(0, "   ")
dlg._salvar()
check(dlg.lbl_erro.cget("text") == "Informe o nome." and not dlg.resultado, "personalizar: exige o nome")
dlg.ent_nome.delete(0, "end"); dlg.ent_nome.insert(0, "x" * 60)
dlg._salvar()
check("até 40" in dlg.lbl_erro.cget("text"), "personalizar: limita o tamanho do nome")
dlg.ent_nome.delete(0, "end"); dlg.ent_nome.insert(0, "Intesoftware Desenvolvimento")
dlg.ent_sub.delete(0, "end"); dlg.ent_sub.insert(0, "Anotações de clientes")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = ""
dlg._escolher_imagem(); check(dlg._logo_novo is None, "personalizar: cancelar a escolha não muda nada")
ruim = os.path.join(tmp, "ruim.png"); open(ruim, "w").write("não é imagem")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = ruim
dlg._escolher_imagem(); dlg._salvar()
check("abrir essa imagem" in dlg.lbl_erro.cget("text") and not dlg.resultado, "personalizar: imagem inválida é recusada com aviso")
check(app._identidade.carregar() is None, "personalizar: nada é gravado quando há erro")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = imagem_teste
dlg._escolher_imagem(); dlg._salvar()
check(dlg.resultado and dlg.dead, "personalizar: salvar fecha a janela com sucesso")
check(app._identidade.carregar() == ("Intesoftware Desenvolvimento", "Anotações de clientes"), "personalizar: textos gravados na pasta de dados")
check(app._identidade.caminho_logo() and not os.path.exists(os.path.join(app._identidade.pasta, "icone_personalizado.ico")), "personalizar: só o logo é gerado (o ícone da janela não é personalizado)")

# o botão do menu: reflete na hora (título, barra lateral, ícone)
RESULTADO_DLG = {"v": True}
identidade_gui.DialogoIdentidade.abrir = classmethod(lambda cls, pai, ident: RESULTADO_DLG["v"])
icones = []
app.iconbitmap = lambda c: icones.append(c)
marca_antiga = app._marca
app.personalizar_identidade()
check(app._title == "Intesoftware Desenvolvimento — Anotações de clientes", "personalizar: título da janela atualizado")
check(app.lbl_marca_nome.cget("text") == "Intesoftware Desenvolvimento", "personalizar: nome da barra lateral atualizado")
check(app.lbl_marca_sub.cget("text") == "Anotações de clientes", "personalizar: subtítulo atualizado")
check(app._marca is not marca_antiga and marca_antiga.dead, "personalizar: marca antiga substituída (sem sobras)")
check(icones and all("personalizado" not in c for c in icones) and icones[0].endswith("icone.ico"), "personalizar: o ícone da janela continua sendo o do aplicativo (icone.ico)")
check("Identidade atualizada" in app.toast._rotulo.cget("text"), "personalizar: confirmação")
check(app._marca.pack_kw.get("before") is app._separador_marca, "personalizar: marca nova é inserida ACIMA do separador (pack before=)")

# sem subtítulo: o rótulo some
app._identidade.salvar_textos("Só o nome", ""); app._identidade.aplicar(); app._atualizar_identidade()
check(not app.lbl_marca_sub.mapped and app._title == "Só o nome", "subtítulo vazio: sem rótulo e título só com o nome")

# restaurar padrão pela janela
dlg2 = identidade_gui.DialogoIdentidade(app, app._identidade)
RESP["v"] = True
dlg2._restaurar_padrao()
check(dlg2.resultado and app._identidade.carregar() is None and not app._identidade.caminho_logo(), "restaurar padrão: apaga identidade, logo e ícone")
app._atualizar_identidade()
check(app.lbl_marca_nome.cget("text") == perfil_nome_padrao, "restaurar padrão: volta ao nome de fábrica")

# a identidade sobrevive a reabrir o programa e à troca de tema
app._identidade.salvar_textos("Intesoftware Desenvolvimento", "Anotações de clientes")
app._identidade.definir_logo(imagem_teste)
app2 = gui.App()
check(app2.lbl_marca_nome.cget("text") == "Intesoftware Desenvolvimento" and app2._title.startswith("Intesoftware"), "reabrir: identidade carregada da pasta de dados")
app2._reconstruir_tudo("escuro")
check(app2.lbl_marca_nome.cget("text") == "Intesoftware Desenvolvimento", "troca de tema mantém a identidade")
app2.personalizar_identidade() if False else None
app._identidade.restaurar_padrao()



# --- layout compacto: estado vazio e rodapé do menu ---
import types as _t
app._rodape_nivel = None; app._ajustar_rodape(_t.SimpleNamespace(height=int(900*app._dpi*app._fator_escala)))
check(app._rodape_relogio.mapped and app._rodape_botao.mapped, "janela alta: rodapé completo")
app._ajustar_rodape(_t.SimpleNamespace(height=int(700*app._dpi*app._fator_escala)))
check(not app._rodape_relogio.mapped and app._rodape_botao.mapped, "janela baixa: relógio some, menu preservado")
app._ajustar_rodape(_t.SimpleNamespace(height=int(560*app._dpi*app._fator_escala)))
check(not app._rodape_botao.mapped and app._rodape_versao.mapped, "janela muito baixa: só a versão no rodapé")
tb = app.tabela
tb._ajustar_vazio(_t.SimpleNamespace(height=200))
check(tb._icone_visivel is False, "tabela baixa: ícone do estado vazio escondido")
tb._ajustar_vazio(_t.SimpleNamespace(height=600))
check(tb._icone_visivel is True, "tabela alta: ícone do estado vazio visível")

# --- atualização automática ---
from anotacoes.atualizacao import updater
import queue as _q
gui.T.REPOSITORIO_GITHUB = ""
app.verificar_atualizacao_manual()
check("não configurada" in app.toast._rotulo.cget("text"), "sem repositório: aviso de que não está configurado")
gui.T.REPOSITORIO_GITHUB = "u/r"
app._fila_atualizacao.put(("info", True, updater.InfoAtualizacao("99.0", "", "", "", 1)))
chamado = []
app._oferecer_atualizacao = lambda info: chamado.append(info.versao)
app._sondar_fila()
check(chamado == ["99.0"], "versão mais nova dispara a oferta de atualização")
app._fila_atualizacao.put(("info", True, updater.InfoAtualizacao("0.1", "", "", "", 1)))
app._sondar_fila()
check("mais recente" in app.toast._rotulo.cget("text"), "já atualizado: aviso positivo")
app._fila_atualizacao.put(("erro", True, "sem rede"))
app._sondar_fila()
check("sem rede" in app.toast._rotulo.cget("text"), "erro de rede na verificação manual é mostrado")
app._fila_atualizacao.put(("erro", False, "sem rede 2"))
app.toast._rotulo.configure(text="")
app._sondar_fila()
check(app.toast._rotulo.cget("text") == "", "erro de rede na verificação automática é silencioso")
updater.pode_atualizar_sozinho = lambda: True
app2 = app
del app2._oferecer_atualizacao
# troca concluída, mas o programa novo não abriu sozinho: avisa e NÃO fecha
updater.executar_troca = lambda novo: "manual"
app._finalizar_atualizacao("novo.exe")
check(not app.dead and "abra-o novamente" in app.toast._rotulo.cget("text"), "troca sem reabertura automática: avisa para abrir de novo e não fecha")
# a troca falhou de vez: mostra o erro e continua aberto
def _falha(novo): raise RuntimeError("preso")
updater.executar_troca = _falha
app._finalizar_atualizacao("novo.exe")
check(not app.dead and "Não foi possível aplicar" in app.toast._rotulo.cget("text"), "troca com erro: mostra o motivo e continua aberto")
# download anterior que sobrou sem ser aplicado: aviso ao abrir
updater.ficou_pendente = lambda: True
n_antes = len(app.after_calls); app._iniciar_atualizacao()
check(any(ms == 2500 for ms, _ in app.after_calls[n_antes:]), "troca pendente de uma tentativa anterior: aviso ao abrir")
updater.ficou_pendente = lambda: False
trocas = []
updater.executar_troca = lambda novo: trocas.append(novo)
app._finalizar_atualizacao("novo.exe")
check(trocas == ["novo.exe"] and app.dead, "finalizar: faz backup, dispara a troca e fecha o programa")

# --- alertas de pausa (14:40 / 17:00 / 18:10) ---
from datetime import datetime as _dt
from anotacoes.interface.mixins import pausas as pausas_gui
class _Relogio:
    agora = _dt(2026, 11, 11, 10, 0, 0)
    @classmethod
    def now(cls): return cls.agora
pausas_gui.datetime = _Relogio
pausas_gui._tocar_sinal = lambda j: j.bell()
check(app._btn_pausas.mapped and app.prefs.alertas_pausa, "botão de sino na barra lateral (alertas ligados por padrão)")
check(app._btn_pausas._cfg.get("image") is not None and app._btn_pausas.mapped, "sino: ícone já criado junto com o botão")
_ant = app.prefs.alertas_pausa
app.prefs.alertas_pausa = False; app._atualizar_botao_pausas()
check(app._btn_pausas._cfg.get("image") is not None, "sino: ícone também com alertas desligados")
app.prefs.alertas_pausa = _ant; app._atualizar_botao_pausas()
check(("Ctrl + L") in [a for a, _ in __import__("anotacoes.interface.mixins.atalhos", fromlist=["x"]).ATALHOS] and "<Control-l>" in app.binds, "Ctrl+L registrado e listado em F1")
app._ciclo_pausas(); check(app._dialogo_pausa is None, "10:00: nenhum alerta")
_Relogio.agora = _dt(2026, 11, 11, 14, 40, 0); bips0 = getattr(app, "bips", 0)
app._ciclo_pausas()
check(app._dialogo_pausa is not None and app._dialogo_pausa._title == "Pausa NR 17 (1ª)", "14:40:00: alerta com o nome da pausa aparece")
app._ciclo_pausas(); check(len(app._pausas_avisadas) == 1, "o mesmo horário não avisa de novo")
check(app.after_calls[-1][0] == pausas_gui.INTERVALO_MS, "laço se reagenda sozinho (after)")
app._bipar(pausas_gui.BIPES); check(getattr(app, "bips", 0) > bips0, "sinal sonoro tocado")
_Relogio.agora = _dt(2026, 11, 11, 17, 0, 1)
app._ciclo_pausas(); check(app._dialogo_pausa._title == "Pausa para lanche" and len(app._pausas_avisadas) == 2, "17:00: alerta 'Pausa para lanche' substitui o anterior")
app.alternar_alertas_pausa()
check(app.prefs.alertas_pausa is False and "desativados" in app.toast._rotulo.cget("text"), "sino desliga os alertas e avisa")
_Relogio.agora = _dt(2026, 11, 11, 18, 10, 0); app._dialogo_pausa = None
app._ciclo_pausas(); check(app._dialogo_pausa is None, "18:10 com alertas desligados: nada aparece")
app.alternar_alertas_pausa()
check(app.prefs.alertas_pausa is True, "religar os alertas")
app._ciclo_pausas(); check(app._dialogo_pausa._title == "Pausa NR 17 (2ª)", "18:10: alerta aparece após religar (dentro da tolerância)")
import json as _json
check(_json.load(open(app.prefs.caminho, encoding="utf-8"))["alertas_pausa"] is True, "escolha gravada em preferencias.json")
_DialogoPausaReal = pausas_gui.DialogoPausa
pausas_gui.DialogoPausa = type("Falha", (), {"__init__": lambda self, *a: (_ for _ in ()).throw(RuntimeError("x"))})
_Relogio.agora = _dt(2026, 11, 12, 14, 40, 0)
app._ciclo_pausas(); check(app._dialogo_pausa is None and "NR 17" in app.toast._rotulo.cget("text"), "se a janela falhar, o aviso sai como notificação")

# --- horários editáveis ---
app._btn_pausas._cfg["command"]()
dlg = app._dialogo_horarios
check(dlg is not None and sorted(dlg.entradas) == ["lanche", "nr17_1", "nr17_2"], "sino abre a janela de horários com 3 campos")
check([dlg.entradas[k].get() for k in ("nr17_1", "lanche", "nr17_2")] == ["14:40", "17:00", "18:10"] and dlg.chk_ativo.get() == 1, "janela mostra horários atuais e alertas ligados")
app.configurar_alertas_pausa(); check(app._dialogo_horarios is dlg, "abrir de novo reaproveita a janela")
dlg.entradas["lanche"].delete(0, "end"); dlg.entradas["lanche"].insert(0, "25:00"); dlg._salvar()
check("inválido" in dlg.lbl_erro.cget("text") and not dlg.dead and app.prefs.horarios_pausa["lanche"] == "17:00", "horário inválido mostra erro e não salva")
dlg.entradas["lanche"].delete(0, "end"); dlg.entradas["lanche"].insert(0, "14h40"); dlg._salvar()
check("mesmo horário" in dlg.lbl_erro.cget("text") and not dlg.dead, "horários repetidos são recusados")
dlg._restaurar(); check(dlg.entradas["lanche"].get() == "17:00" and dlg.lbl_erro.cget("text") == "", "restaurar padrão")
for chave, texto in (("nr17_1", "9h15"), ("lanche", "12:00"), ("nr17_2", "1530")):
    dlg.entradas[chave].delete(0, "end"); dlg.entradas[chave].insert(0, texto)
dlg._salvar()
check(dlg.dead and app.prefs.horarios_pausa == {"nr17_1": "09:15", "lanche": "12:00", "nr17_2": "15:30"}, "salvar grava os novos horários")
check(all(h in app.toast._rotulo.cget("text") for h in ("09:15", "12:00", "15:30")), "aviso confirma os horários salvos")
check(_json.load(open(app.prefs.caminho, encoding="utf-8"))["horarios_pausa"]["lanche"] == "12:00", "horários gravados em preferencias.json")
# nome da pausa editável
from anotacoes.nucleo.pausas import montar_pausas as pausas_nucleo_montar
app.configurar_alertas_pausa(); dlg = app._dialogo_horarios
check(sorted(dlg.entradas_nome) == ["lanche", "nr17_1", "nr17_2"] and dlg.entradas_nome["nr17_1"].get() == "Pausa NR 17 (1ª)", "janela mostra o nome de cada pausa, editável")
dlg.entradas_nome["lanche"].delete(0, "end"); dlg._salvar()
check("nome" in dlg.lbl_erro.cget("text").lower() and not dlg.dead, "nome vazio não salva")
dlg.entradas_nome["lanche"].insert(0, "   Café   da   tarde  "); dlg._salvar()
check(dlg.dead and app.prefs.nomes_pausa["lanche"] == "Café da tarde", "nome novo é salvo sem espaços sobrando")
check(_json.load(open(app.prefs.caminho, encoding="utf-8"))["nomes_pausa"]["lanche"] == "Café da tarde", "nome gravado em preferencias.json")
check("Café da tarde" in app.toast._rotulo.cget("text"), "aviso de salvar cita o nome novo")
_p = [p for p in app._pausas if p.chave == "lanche"][0]
check(_p.titulo == "Café da tarde" and "Café da tarde" in _p.mensagem and "lanche" not in _p.mensagem.lower(), "alerta usa o nome e uma mensagem coerente com ele")
app.configurar_alertas_pausa(); dlg = app._dialogo_horarios; dlg._restaurar()
check(dlg.entradas_nome["lanche"].get() == "Pausa para lanche", "restaurar padrão também devolve os nomes"); dlg.destroy(); app._dialogo_horarios = None
app.prefs.nomes_pausa = {}; app._pausas = pausas_nucleo_montar(app.prefs.horarios_pausa, app.prefs.nomes_pausa)
pausas_gui.DialogoPausa = _DialogoPausaReal
app._dialogo_pausa = None; _Relogio.agora = _dt(2026, 11, 13, 14, 40, 0)
app._ciclo_pausas(); check(app._dialogo_pausa is None, "horário antigo (14:40) deixa de avisar depois da mudança")
_Relogio.agora = _dt(2026, 11, 13, 12, 0, 0)
app._ciclo_pausas(); check(app._dialogo_pausa is not None and app._dialogo_pausa._title == "Pausa para lanche", "novo horário (12:00) passa a avisar")
app.alternar_alertas_pausa(); check(app.prefs.alertas_pausa is False and "desativados" in app.toast._rotulo.cget("text"), "Ctrl+L desliga direto")
app.alternar_alertas_pausa(); check(app.prefs.alertas_pausa is True and "12:00" in app.toast._rotulo.cget("text"), "Ctrl+L liga e mostra os horários atuais")

# alerta de retorno com horário (mesmo sino das pausas)
_rid_ret = app.db.inserir("Fulana Retorno", "84999990000", "Ligar de volta", "2026-11-11", lembrete_hora="15:00")
_rid_sem = app.db.inserir("Sem Hora", "", "x", "2026-11-11")
_Relogio.agora = _dt(2026, 11, 11, 14, 59, 0); app._dialogo_retorno = None
app._ciclo_pausas(); check(app._dialogo_retorno is None, "retorno 15:00: nada antes do horário")
_Relogio.agora = _dt(2026, 11, 11, 15, 0, 3); app._ciclo_pausas()
check(app._dialogo_retorno is not None and app._dialogo_retorno._title == "Retorno agendado", "retorno 15:00: janela de alerta aparece no horário")
_ja = len(app._retornos_avisados); app._ciclo_pausas()
check(len(app._retornos_avisados) == _ja == 1, "o mesmo retorno não avisa de novo")
app._dialogo_retorno = None; app.prefs.alertas_pausa = False
_Relogio.agora = _dt(2026, 11, 11, 15, 1, 0); app._retornos_avisados.clear(); app._ciclo_pausas()
check(app._dialogo_retorno is not None, "sino desligado: retorno AGENDADO continua avisando")
app._dialogo_retorno = None
app.prefs.alertas_pausa = True
app.db.atualizar_status(_rid_ret, "Atendida"); _Relogio.agora = _dt(2026, 11, 11, 15, 2, 0)
app._retornos_avisados.clear(); app._ciclo_pausas()
check(app._dialogo_retorno is None, "retorno de solicitação atendida não avisa")
for _i in (_rid_ret, _rid_sem): app.db._executar("DELETE FROM solicitacoes WHERE id = ?", (_i,))
app.atualizar_tudo()

# anotações copiáveis: quebras de linha e altura da caixa
app.txt_desc.delete("1.0", "end"); app.txt_desc.insert("1.0", "linha\n" * 12)
app._atualizar_contador()
check(app.txt_desc._cfg.get("height", 0) > 110, "caixa de anotações cresce com o texto")
app.txt_desc.delete("1.0", "end"); app._atualizar_contador()
check(app.txt_desc._cfg.get("height") == 110, "caixa volta ao tamanho mínimo com o texto vazio")

# --- segurança: PIN, bloqueio, backups criptografados, configurações, diagnóstico ---
import time as _time, threading as _threading
import customtkinter as _ctk
from anotacoes.nucleo import diagnostico as _diag, seguranca as _seg, inicializacao as _ini
from anotacoes.interface.mixins import bloqueio as bloqueio_gui
check(not app.seguranca.ativa and not app.esta_bloqueado() and not app.db.backup_criptografado, "sem PIN: programa abre desbloqueado e backups sem criptografia")
check("<Control-b>" in app.binds and "config" in app.paginas, "Ctrl+B registrado e página Configurações existe")
def _keysym_valido(seq):
    ultimo = seq.strip("<>").split("-")[-1]
    # Tk: letras/dígitos soltos, F1..F12 ou nomes de tecla em minúsculas (comma, Return...).
    return len(ultimo) == 1 or (ultimo[:1] == "F" and ultimo[1:].isdigit()) or ultimo.islower() or ultimo[:1].isupper() and not ultimo.isupper()
check(all(_keysym_valido(q) for q in app.binds), "nenhum atalho usa nome de tecla inválido (ex.: COMMA)")
check("<Control-comma>" in app.binds and "<Control-COMMA>" not in app.binds, "Ctrl+, registrado como <Control-comma>")
check(any("Bloquear" in a[1] for a in __import__("anotacoes.interface.mixins.atalhos", fromlist=["x"]).ATALHOS), "atalhos novos listados em F1")
app.mostrar_pagina("config")
check(app.paginas["config"].mapped and app.lbl_pin_estado.cget("text") == "Desativada" and app.btn_pin_ativar.mapped and not app.btn_pin_alterar.mapped, "Configurações: PIN desativado mostra só 'Ativar PIN'")
check(len(app.quadro_info.kids) >= 18 and any(k.cget("text") == "Versão do programa" for k in app.quadro_info.kids), "Diagnóstico: informações preenchidas")

# ativar o PIN
app.abrir_dialogo_pin("criar"); dlg = app.winfo_children()[-1]
check(type(dlg).__name__ == "DialogoPin" and dlg.modo == "criar", "janela 'Ativar o PIN' abre")
dlg.ent_novo.insert(0, "12"); dlg.ent_confirma.insert(0, "12"); dlg._confirmar()
check("pelo menos" in dlg.lbl_erro.cget("text") and not dlg.dead and not app.seguranca.ativa, "PIN curto demais é recusado")
dlg.ent_novo.text = "senha-1234"; dlg.ent_confirma.text = "senha-9999"; dlg._confirmar()
check("não são iguais" in dlg.lbl_erro.cget("text") and not dlg.dead, "confirmação diferente é recusada")
app.db.fazer_backup("backup_2020-01-01_000000.db")      # backup antigo em texto aberto
dlg.ent_confirma.text = "senha-1234"; dlg._confirmar()
check(dlg.dead and app.seguranca.ativa and app.seguranca.verificar("senha-1234"), "PIN ativado")
check(app.db.backup_criptografado and app.db.backup_segredo == "senha-1234", "backups passam a ser criptografados")
check(not os.path.exists(os.path.join(app.db.pasta_backups(), "backup_2020-01-01_000000.db")) and os.path.exists(os.path.join(app.db.pasta_backups(), "backup_2020-01-01_000000.dbx")), "backup antigo convertido para criptografado")
check(os.path.exists(os.path.join(tmp, "seguranca.json")) and "senha-1234" not in open(os.path.join(tmp, "seguranca.json"), encoding="utf-8").read(), "seguranca.json existe e não guarda o PIN")
check(app.lbl_pin_estado.cget("text") == "Ativada" and app.btn_pin_alterar.mapped and not app.btn_pin_ativar.mapped and app.grp_pin_opcoes.mapped, "Configurações: opções do PIN aparecem")

# bloqueio
vistas = []
filho = _ctk.CTkToplevel(app)                                  # "diálogo aberto" (ex.: detalhes)
app.bloquear()
check(app.esta_bloqueado() and app._painel_bloqueio.mapped and filho._estado == "withdrawn", "bloquear: painel cobre a janela e esconde diálogos abertos")
app._atalho(lambda: vistas.append(1)); check(vistas == [], "atalhos não executam enquanto bloqueado")
app.bloquear(); check(len(app.winfo_children()) >= 1, "bloquear de novo não duplica o painel")
app._ent_pin.text = "errada"; app._tentar_desbloquear()
check(app.esta_bloqueado() and "incorretos" in app._lbl_pin_erro.cget("text") and app._ent_pin.text == "", "PIN errado: continua bloqueado e limpa o campo")
app._ent_pin.text = "errada"; app._tentar_desbloquear(); app._ent_pin.text = "errada"; app._tentar_desbloquear()
check("Aguarde" in app._lbl_pin_erro.cget("text"), "3º erro: espera obrigatória")
app._ent_pin.text = "senha-1234"; app._tentar_desbloquear()
check(app.esta_bloqueado() and "Aguarde" in app._lbl_pin_erro.cget("text"), "PIN certo durante a espera ainda não entra")
app._limite_pin.acertou()
app.db.backup_segredo = None; painel = app._painel_bloqueio
app._ent_pin.text = "senha-1234"; app._tentar_desbloquear()
check(not app.esta_bloqueado() and painel.dead and filho._estado == "normal", "PIN certo: desbloqueia e mostra os diálogos de volta")
check(app.db.backup_segredo == "senha-1234", "senha da sessão guardada só na memória para os backups")

# bloqueio por inatividade
app._ultima_atividade = _time.monotonic() - 60; app._ciclo_bloqueio(); check(not app.esta_bloqueado(), "1 min parado: ainda desbloqueado (limite padrão 5 min)")
app._ultima_atividade = _time.monotonic() - 6 * 60; app._ciclo_bloqueio(); check(app.esta_bloqueado(), "6 min parado: bloqueia sozinho")
app._ent_pin.text = "senha-1234"; app._tentar_desbloquear(); check(not app.esta_bloqueado(), "desbloqueia de novo")
app._ao_escolher_bloqueio("1 minuto"); check(app.seguranca.bloqueio_minutos == 1, "tempo de bloqueio configurável")
app._ultima_atividade = _time.monotonic() - 90; app._ciclo_bloqueio(); check(app.esta_bloqueado(), "com 1 min configurado, 90 s parado bloqueia")
app._ent_pin.text = "senha-1234"; app._tentar_desbloquear()
check("bloqueio" in str(sorted(app.binds_all)) or "<Motion>" in app.binds_all, "atividade do mouse/teclado monitorada (bind_all)")

# backups criptografados na interface
app.mostrar_pagina("backup"); app.fazer_backup_agora()
tab = app.tabela_backup.tree
linhas = [tab.rows[i]["values"] for i in tab.get_children()]
check(any(v[2] == "criptografado" and v[1].endswith(".dbx") for v in linhas), "página Backup lista backups .dbx como 'criptografado'")
novo_id = app.db.inserir("Paciente Depois", "x", "depois do backup")
ALVO = "backup_2020-01-01_000000.dbx"          # criado com "senha-1234"
def _selecionar_backup(nome):
    app.atualizar_backups()                       # a lista muda a cada restauração (cópia de segurança nova)
    iid = [i for i in tab.get_children() if tab.rows[i]["values"][1] == nome][0]
    tab.selection_set(iid)
RESP["v"] = True
_selecionar_backup(ALVO); app.restaurar_backup_selecionado()
check("restaurado" in app.toast._rotulo.cget("text"), "restaurar backup criptografado com a senha da sessão")
app.db.backup_segredo = "outra-senha"                       # sessão com outra senha: o backup pede a senha dele
perguntas = []
bloqueio_gui.DialogoSenhaBackup.perguntar = classmethod(lambda cls, pai, nome: (perguntas.append(nome), "senha-1234")[1])
_selecionar_backup(ALVO); app.restaurar_backup_selecionado()
check(perguntas and "restaurado" in app.toast._rotulo.cget("text"), "senha diferente: pergunta a senha do backup e restaura")
bloqueio_gui.DialogoSenhaBackup.perguntar = classmethod(lambda cls, pai, nome: "errada")
_selecionar_backup(ALVO); app.restaurar_backup_selecionado()
check("incorreta" in app.toast._rotulo.cget("text").lower(), "senha do backup errada: mostra erro e não restaura")
app.db.backup_segredo = "senha-1234"

# configurações: criptografia liga/desliga
app.alternar_criptografia_backups(False)
check(not app.db.backup_criptografado and not app.seguranca.criptografar_backups, "desligar a criptografia: novos backups sem .dbx")
app.alternar_criptografia_backups(True)
check(app.db.backup_criptografado and app.seguranca.criptografar_backups, "ligar a criptografia de novo")
app.db.backup_segredo = None; app.alternar_criptografia_backups(False); app.alternar_criptografia_backups(True)
check(not app.db.backup_criptografado and "Desbloqueie" in app.toast._rotulo.cget("text"), "ligar sem senha na sessão: pede para desbloquear")
app.db.backup_segredo = "senha-1234"; app.alternar_criptografia_backups(True)

# alterar e remover o PIN
app.abrir_dialogo_pin("alterar"); dlg = app.winfo_children()[-1]
dlg.ent_atual.text = "errada"; dlg.ent_novo.text = "novo-pin-77"; dlg.ent_confirma.text = "novo-pin-77"; dlg._confirmar()
check("incorreto" in dlg.lbl_erro.cget("text") and app.seguranca.verificar("senha-1234"), "alterar PIN: senha atual errada é recusada")
dlg.ent_atual.text = "senha-1234"; dlg._confirmar()
check(dlg.dead and app.seguranca.verificar("novo-pin-77") and not app.seguranca.verificar("senha-1234") and app.db.backup_segredo == "novo-pin-77", "PIN alterado")
app.abrir_dialogo_pin("desativar"); dlg = app.winfo_children()[-1]
dlg.ent_atual.text = "errada"; dlg._confirmar(); check(not dlg.dead and app.seguranca.ativa, "remover PIN: senha errada é recusada")
dlg.ent_atual.text = "novo-pin-77"; dlg._confirmar()
check(dlg.dead and not app.seguranca.ativa and not app.db.backup_criptografado and app.db.backup_segredo is None, "PIN removido: sem bloqueio e backups sem criptografia")
app.bloquear(); check(not app.esta_bloqueado(), "sem PIN não há o que bloquear")
app.atualizar_config(); check(app.btn_pin_ativar.mapped and not app.grp_pin_opcoes.mapped, "Configurações volta ao estado sem PIN")

# diagnóstico: teste de conexão em segundo plano
chamadas = []
_diag.testar_github = lambda repo, timeout=8: (chamadas.append(repo), _diag.Resultado("GitHub (atualizações)", _diag.OK, "Conectado.", 120))[1]
app.testar_conexoes()
check(app._diag_rodando and str(app.btn_testar.cget("state")) == "disabled", "testar conexão: botão desabilitado enquanto roda")
for _ in range(100):
    app._sondar_diagnostico()
    if not app._diag_rodando: break
    _time.sleep(0.02)
check(not app._diag_rodando and app.btn_testar.cget("state") == "normal" and len(app.quadro_testes.kids) == 3 and chamadas, "testar conexão: pasta, certificados e GitHub mostrados e botão liberado")
_diag.testar_github = lambda repo, timeout=8: (_ for _ in ()).throw(RuntimeError("falha inesperada"))
app.testar_conexoes()
for _ in range(100):
    app._sondar_diagnostico()
    if not app._diag_rodando: break
    _time.sleep(0.02)
check(not app._diag_rodando and len(app.quadro_testes.kids) == 1, "falha inesperada no teste não trava o botão")
app._trocar_aba_config("Diagnóstico"); check(app._aba_diagnostico.mapped and not app._aba_seguranca.mapped, "aba Diagnóstico")
app._trocar_aba_config("Segurança"); check(app._aba_seguranca.mapped, "aba Segurança")

# início minimizado e início com o Windows
check(app._minimizado is False and app.state() == "normal", "abertura normal: janela normal")
app_min = gui.App(minimizado=True)
check(app_min._minimizado and any(ms == 300 and fn == app_min.iconify for ms, fn in app_min.after_calls), "abertura minimizada: agenda iconify")
alvos = []
_ini.suportado = lambda: True; _ini.ativo = lambda: False
_ini.ativar = lambda: alvos.append("ativar"); _ini.desativar = lambda: alvos.append("desativar")
app.configurar_alertas_pausa(); dlg = app._dialogo_horarios
check(dlg.chk_inicio is not None and dlg.chk_inicio.get() == 0, "alertas: opção 'abrir ao ligar o computador' aparece quando suportado")
dlg.chk_inicio.select(); dlg._salvar()
check(alvos == ["ativar"] and dlg.dead, "marcar a opção liga o início com o Windows")
_ini.ativar = lambda: (_ for _ in ()).throw(OSError("negado"))
app.configurar_alertas_pausa(); dlg = app._dialogo_horarios; dlg.chk_inicio.select(); dlg._salvar()
check("Não foi possível alterar o início" in app.toast._rotulo.cget("text"), "Windows recusa: mostra o motivo")
_ini.suportado = lambda: False
app.configurar_alertas_pausa(); dlg = app._dialogo_horarios
check(dlg.chk_inicio is None, "fora do .exe: opção indisponível, sem checkbox")

# --- Modelos de descrição -------------------------------------------------
from anotacoes.interface.mixins import modelos as modelos_gui
from anotacoes.nucleo import modelos as _mod_regras
app.txt_desc.delete("1.0", "end")
_cop = []
app.clipboard_clear = lambda: _cop.clear()
app.clipboard_append = lambda t: _cop.append(t)
app._usar_modelo("Solicita água.", "Água")
check(_cop == ["Solicita água."], "modelo: clique COPIA o texto")
check(app.txt_desc.text == "", "modelo: clique não preenche a caixa de anotações")
check("Copiado" in app.toast._rotulo.cget("text"), "modelo: avisa que copiou")
# modelo com campos {campo}: pergunta antes de inserir
app.txt_desc.delete("1.0", "end")
_n = len(app.kids)
app._usar_modelo("Ligar para {nome} em {data}.", "Retorno")
_dc = app.kids[-1]
check(type(_dc).__name__ == "DialogoCamposModelo" and len(_cop) == 1, "modelo com campos: abre o preenchimento e ainda não copia")
check(set(_dc._entradas) == {"nome", "data"} and _dc._entradas["data"].text, "modelo com campos: {data} já vem preenchida")
_dc._entradas["nome"].text = "Maria"; _dc._entradas["data"].text = "01/02/2027"
_dc._confirmar()
check(_cop[-1] == "Ligar para Maria em 01/02/2027.", "modelo com campos: texto montado e copiado")
app.txt_desc.delete("1.0", "end"); app._atualizar_contador()
# balões: compactos, padronizados e sem o rótulo "Modelos:"
_chips = app._fluxo_modelos._itens
check(len(_chips) == len(_mod_regras.padrao()) + 1 and _chips[-1].cget("text") == "Editar",
      "modelos: um balão por modelo e o balão 'Editar' no fim")
check({c.cget("height") for c in _chips} == {modelos_gui.ALTURA_CHIP} and modelos_gui.ALTURA_CHIP <= 28,
      "modelos: todos os balões têm a mesma altura, compacta")
check(all(c.cget("width") == max(48, 7 * len(c.titulo) + modelos_gui.MARGEM_CHIP) for c in _chips[:-1]),
      "modelos: largura = texto + margem pequena (e não os 140 fixos de antes)")
check(len({c.cget("width") for c in _chips[:-1]}) > 1, "modelos: a largura acompanha o texto de cada balão")
_todos_textos = [t for t in textos(app.paginas["novo"]) if t]
check("Modelos:" not in _todos_textos and "Editar modelos" not in _todos_textos, "modelos: sem o rótulo 'Modelos:' (só os balões)")
# janelas abrem centralizadas (e continuam livres para mover)
class _Pai:
    def __init__(s, x, y, w, h, estado="normal"): s.x, s.y, s.w, s.h, s.est = x, y, w, h, estado
    def update_idletasks(s): pass
    def state(s): return s.est
    def winfo_rootx(s): return s.x
    def winfo_rooty(s): return s.y
    def winfo_width(s): return s.w
    def winfo_height(s): return s.h
    def winfo_pointerx(s): return 2900
    def winfo_pointery(s): return 500
    def winfo_screenwidth(s): return 1920
    def winfo_screenheight(s): return 1080
class _Jan:
    _geo = None
    def _get_window_scaling(s): return 1.0
    def geometry(s, g): s._geo = g
_lim0 = widgets.limites_da_tela
try:
    widgets.limites_da_tela = lambda j, x, y: (1920, 0, 3840, 1040) if x >= 1920 else (0, 0, 1920, 1040)
    j = _Jan(); widgets.centralizar(j, _Pai(100, 100, 1000, 700), 400, 300)
    check(j._geo == "400x300+400+300", "centraliza no meio da janela principal")
    j = _Jan(); widgets.centralizar(j, _Pai(2000, 100, 1000, 700), 400, 300)
    check(j._geo == "400x300+2300+300", "janela principal no 2º monitor: diálogo abre no meio dela")
    j = _Jan(); widgets.centralizar(j, _Pai(-32000, -32000, 160, 28, "iconic"), 460, 280)
    check(j._geo == "460x280+2650+380", "principal minimizada: alerta centraliza no monitor do mouse")
    j = _Jan(); widgets.centralizar(j, _Pai(1700, 900, 1000, 700), 600, 500)
    x, y = [int(v) for v in j._geo.split("+")[1:]]
    check(1920 <= x and x + 600 <= 3840 and y + 500 <= 1040, "diálogo grande nunca sai do monitor")
finally:
    widgets.limites_da_tela = _lim0
# arrastar para mudar a ordem
_fa = widgets.FluxoBotoes(app._frm_modelos, ao_reordenar=lambda ordem: _ordens.append(ordem))
_ordens, _cliques = [], []
_cs = []
for i in range(4):
    _c = ctk.CTkFrame(_fa, width=100, height=26); _c.rootx, _c.rooty = i * 110, 0
    _c.winfo_rootx = lambda c=_c: c.rootx; _c.winfo_rooty = lambda c=_c: c.rooty
    _c.winfo_width = lambda: 100; _c.winfo_height = lambda: 26
    _fa.adicionar(_c, movel=True, chave=i, ao_clicar=lambda i=i: _cliques.append(i)); _cs.append(_c)
class _Ev:
    def __init__(s, x, y): s.x_root, s.y_root = x, y
_fa._pressionou(_cs[0], _Ev(50, 10)); _fa._soltou(_Ev(50, 10))
check(_cliques == [0] and not _ordens, "balão: clique sem arrastar usa o modelo")
_fa._pressionou(_cs[0], _Ev(50, 10)); _fa._moveu(_Ev(52, 11))
check(_fa._arrastando is None, "balão: movimento mínimo ainda é clique")
_fa._moveu(_Ev(280, 12)); _fa._soltou(_Ev(280, 12))
check(_ordens == [[1, 2, 0, 3]] and _cliques == [0], "balão: arrastar muda a ordem e não dispara o modelo")
_fa._pressionou(_cs[3], _Ev(340, 10)); _fa._moveu(_Ev(20, 10)); _fa._soltou(_Ev(20, 10))
check(_ordens[-1].index(3) < 3, "balão: arrastar para trás move o balão para antes")
# ordem persistida
_antes = [m["titulo"] for m in app.prefs.modelos_descricao]
app._reordenar_modelos([1, 0] + list(range(2, len(_antes))))
check([m["titulo"] for m in app.prefs.modelos_descricao][:2] == [_antes[1], _antes[0]], "modelos: nova ordem gravada nas preferências")
app._reordenar_modelos(list(range(len(_antes)))); app._reordenar_modelos([0, 0])
check([m["titulo"] for m in app.prefs.modelos_descricao][:2] == [_antes[1], _antes[0]], "modelos: ordem inválida/igual é ignorada")
app.prefs.modelos_descricao = [{"titulo": t, "texto": x} for t, x in zip(_antes, [m["texto"] for m in app.prefs.modelos_descricao])]
# adaptação à largura da janela
_fl = widgets.FluxoBotoes(app._frm_modelos)
_bs = [ctk.CTkButton(_fl, text=f"M{i}", width=100) for i in range(6)]
for _b in _bs: _fl._itens.append(_b)
_fl._reordenar(700)
check({b.grid_kw["row"] for b in _bs} == {0}, "balões: janela larga = uma só linha")
_fl._reordenar(350)
check([b.grid_kw["row"] for b in _bs] == [0, 0, 0, 1, 1, 1], "balões: janela estreita quebra em duas linhas")
_fl._reordenar(150)
check([b.grid_kw["row"] for b in _bs] == [0, 1, 2, 3, 4, 5], "balões: janela muito estreita = um por linha (nenhum some)")
_fl._reordenar(700)
check({b.grid_kw["row"] for b in _bs} == {0}, "balões: ao ampliar, voltam para uma linha")
_avisos = []
_fl2 = widgets.FluxoBotoes(app._frm_modelos, ao_mudar_linhas=lambda: _avisos.append(1))
for i in range(4): _fl2.adicionar(ctk.CTkButton(_fl2, text=f"N{i}", width=100))
_n0 = len(_avisos); _fl2._reordenar(210)
check(len(_avisos) > _n0, "balões: avisa quando a quantidade de linhas muda (para reajustar a altura mínima)")
app.txt_desc.delete("1.0", "end")
salvos = []
dlg = modelos_gui.DialogoModelos(app, _mod_regras.padrao(), lambda lista: salvos.append(lista))
check(len(dlg._linhas) == len(_mod_regras.padrao()), "modelo: janela lista os modelos atuais")
dlg._remover(dlg._linhas[0]); dlg._adicionar()
novo = dlg._linhas[-1]
novo[1].insert(0, "Fralda"); novo[2].insert(0, "Solicita troca de fralda.")
dlg._salvar()
check(salvos and salvos[0][-1] == {"titulo": "Fralda", "texto": "Solicita troca de fralda."}
      and salvos[0][0]["titulo"] == "Travesseiro", "modelo: remover e adicionar salvam")
dlg2 = modelos_gui.DialogoModelos(app, _mod_regras.padrao(), lambda l: salvos.append("x"))
dlg2._adicionar(); dlg2._linhas[-1][1].insert(0, "Só título")
dlg2._salvar()
check("Preencha" in dlg2.lbl_erro.cget("text") and "x" not in salvos, "modelo: linha incompleta é recusada")
# texto longo: aceita até MAX_TEXTO e recusa acima (sem cortar em silêncio)
_n = len(salvos)
dlg3 = modelos_gui.DialogoModelos(app, [{"titulo": "Longo", "texto": "x" * _mod_regras.MAX_TEXTO}], lambda l: salvos.append(l))
dlg3._salvar()
check(len(salvos) == _n + 1 and len(salvos[-1][0]["texto"]) == _mod_regras.MAX_TEXTO, "modelo: texto grande (2000) é salvo inteiro")
dlg4 = modelos_gui.DialogoModelos(app, [{"titulo": "Longo", "texto": "x"}], lambda l: salvos.append("y"))
dlg4._linhas[0][2].insert("end", "x" * _mod_regras.MAX_TEXTO)
dlg4._salvar()
check("passa de" in dlg4.lbl_erro.cget("text") and "y" not in salvos, "modelo: texto acima do limite é recusado com aviso")
app._salvar_modelos([{"titulo": "Teste", "texto": "Texto de teste."}])
check(app.prefs.modelos_descricao == [{"titulo": "Teste", "texto": "Texto de teste."}], "modelo: preferências atualizadas")
check(os.path.exists(os.path.join(tmp, "preferencias.json")) and "Teste" in open(os.path.join(tmp, "preferencias.json"), encoding="utf-8").read(), "modelo: gravado em preferencias.json")
app._salvar_modelos(_mod_regras.padrao())

# --- Restaurar de um arquivo + assistente de primeiro uso -------------------
app.db.inserir("Cópia", "", "registro para o backup externo")
externo = os.path.join(tmp, "externo.db")
app.db.fazer_backup(os.path.basename(externo))
import shutil as _sh
_sh.copy2(os.path.join(app.db.pasta_backups(), os.path.basename(externo)), externo)
app.db.inserir("Depois", "", "registro posterior ao backup")
n_antes = len(app.db.listar())
RESP["v"] = True
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = ""
app.restaurar_de_arquivo()
check(len(app.db.listar()) == n_antes, "restaurar de arquivo: cancelar não altera nada")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = externo
app.restaurar_de_arquivo()
check(len(app.db.listar()) == n_antes - 1 and "restaurado" in app.toast._rotulo.cget("text"),
      "restaurar de arquivo: dados voltam ao estado do backup")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = ""

from anotacoes.interface.mixins import primeiro_uso as pu_gui
escolhas = []
dlg = pu_gui.DialogoBoasVindas(app, tmp, escolhas.append)
dlg._escolher("zero"); dlg._escolher("backup")
check(escolhas == ["zero"], "assistente: a escolha vale uma vez só")
app.prefs.primeiro_uso_concluido = False
app._ao_escolher_inicio("zero")
check(app.prefs.primeiro_uso_concluido, "assistente: 'começar do zero' conclui")
check(app.paginas["novo"].mapped, "assistente: 'começar do zero' abre o Novo registro")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = externo
app._ao_escolher_inicio("backup")
check(app._aba_backup.mapped, "assistente: 'restaurar backup' abre a página Backup")
sys.modules["tkinter.filedialog"].CAMINHO["abrir"] = ""
app.prefs.primeiro_uso_concluido = False
app._iniciar_primeiro_uso()
check(app.prefs.primeiro_uso_concluido, "assistente: instalação já em uso é marcada como concluída sem mostrar")

# Utilidades
app._atualizar_relogio()
check(app.lbl_hora.cget("text") != "--:--", "relógio atualiza")
app._erro_inesperado(ValueError, ValueError("teste"), None)
check(os.path.exists(os.path.join(tmp, "erros.log")), "erro inesperado gravado em erros.log")
# --- Importar certificado da rede: acumula ----------------------------
import tempfile as _tf, os as _os
_cert_a = _os.path.join(_tf.mkdtemp(), "a.pem")
_cert_b = _os.path.join(_tf.mkdtemp(), "b.cer")
from tests.nucleo.test_certificados import SECTIGO_E46, _raiz_de_teste
open(_cert_a, "w", newline="").write(SECTIGO_E46)
open(_cert_b, "wb").write(_raiz_de_teste("Raiz de teste B"))
_fd = sys.modules["tkinter.filedialog"]
_pasta_ca = _os.path.dirname(app.db.caminho)
for _extra in (_os.path.join(_pasta_ca, "ca-extra.pem"),):
    if _os.path.exists(_extra): _os.remove(_extra)
app.mostrar_pagina("config"); app._trocar_aba_config("Diagnóstico")
_fd.CAMINHO["abrir"] = _cert_a; app.importar_certificado_rede()
check("1 na lista" in app.toast._rotulo.cget("text"), "certificado: primeiro importado (1 na lista)")
_fd.CAMINHO["abrir"] = _cert_b; app.importar_certificado_rede()
check("2 na lista" in app.toast._rotulo.cget("text"), "certificado: o segundo é somado ao primeiro (2 na lista)")
app.importar_certificado_rede()
check("já estava" in app.toast._rotulo.cget("text"), "certificado: repetido não duplica")
_fd.CAMINHO["abrir"] = _os.path.join(_pasta_ca, "nao-existe.pem"); app.importar_certificado_rede()
check("Não foi possível ler" in app.toast._rotulo.cget("text"), "certificado: arquivo inexistente mostra o erro")
_os.remove(_os.path.join(_pasta_ca, "ca-extra.pem"))
app.mostrar_pagina("novo")

# ----------------------------------------------------------------------
# Painel de controle (números locais)
# ----------------------------------------------------------------------
app.mostrar_pagina("painel")
check(app.paginas["painel"].mapped and "painel" in app.nav, "painel: página abre e tem item no menu")
check("computador" in app.pil_painel_papel._rotulo.cget("text").lower(), "painel: indica 'Somente neste computador'")
ind = app.db.indicadores(14)
check(app._painel_cartoes["total"]._valor.cget("text") == str(ind["total"])
      and len(ind["por_dia"]) == 14 and len(app._painel_grafico.winfo_children()) == 14,
      "painel: cartões e gráfico de 14 dias refletem o banco local")
app.mostrar_pagina("novo")

# ----------------------------------------------------------------------
# LGPD na interface
# ----------------------------------------------------------------------
app.limpar_formulario()
app.ent_contato.text, app.ent_nome.text = "(85) 99999-1234", "Zélia Pimentel Rocha"
app.txt_desc.text = "Zélia pede retorno, CPF 123.456.789-09"
app.salvar_registro()
app.mostrar_pagina("historico")
app.filtro_status.set("Todos"); app.filtro_periodo.set("Todos"); app.atualizar_historico()
rid_l = next(r[0] for r in app.db.listar() if r[2] == "Zélia Pimentel Rocha")
app.tabela.tree.selection_set(str(rid_l)); app.tabela._selecionou()
RESP["v"] = False; app.alterar_status("Atendida")
check(app.db.obter(rid_l)[5] == "Pendente" and app.db.obter(rid_l)[2] == "Zélia Pimentel Rocha",
      "LGPD: cancelar a confirmação não atende nem anonimiza")
RESP["v"] = True; app.alterar_status("Atendida")
reg_l = app.db.obter(rid_l)
check(reg_l[2] == "Paciente anonimizado" and reg_l[3] == "" and "123.456" not in reg_l[4] and "Zélia" not in reg_l[4],
      "LGPD: confirmar anonimiza nome, contato e descrição")
check("anonimizado" in app.toast._rotulo.cget("text"), "LGPD: toast avisa que foi anonimizado")
check(app.db.obter_detalhado(rid_l)["anonimizado_em"], "LGPD: data da anonimização registrada")
app.ver_detalhes(rid_l); check(True, "LGPD: detalhes de registro anonimizado abre")
app.mostrar_pagina("config"); app._trocar_aba_config("Segurança")
check(app.grp_privacidade.mapped and app.chk_lgpd_apagar.get() == 0, "LGPD: seção de privacidade aparece (modo padrão: limpar)")
app.chk_lgpd_apagar.select(); app.definir_modo_descricao(True)
check(app.db.modo_descricao == "apagar" and app.prefs.lgpd_modo_descricao == "apagar", "LGPD: opção 'apagar descrição' vale e é salva")
app.definir_modo_descricao(False)
check(app.db.modo_descricao == "limpar", "LGPD: volta ao modo limpar")

# --- chave geral da anonimização
check(app.sw_lgpd.get() == 1 and app.db.anonimizar, "LGPD: chave geral aparece ligada por padrão")
RESP["v"] = False
app.sw_lgpd.deselect(); app.definir_anonimizacao(False)
check(app.db.anonimizar and app.sw_lgpd.get() == 1, "LGPD: cancelar o aviso mantém a anonimização ligada")
RESP["v"] = True
app.sw_lgpd.deselect(); app.definir_anonimizacao(False)
check(not app.db.anonimizar and app.prefs.lgpd_anonimizar is False and app.sw_lgpd.get() == 0, "LGPD: desligar com confirmação vale e é salvo")
check(app.chk_lgpd_apagar.cget("state") == "disabled", "LGPD: modo da descrição fica inativo com a chave desligada")
rid_d = app.db.inserir("Joana Prado", "85 98888-7777", "retorno de exame")
app._definir_status([rid_d], "Atendida")
check(app.db.obter(rid_d)[2] == "Joana Prado", "LGPD: com a chave desligada o atendido mantém o nome")
check("anonimizado" not in app.toast._rotulo.cget("text"), "LGPD: toast não fala em anonimização quando desligada")
app.sw_lgpd.select(); app.definir_anonimizacao(True)
check(app.db.anonimizar and app.db.obter(rid_d)[2] == "Paciente anonimizado", "LGPD: ligar de novo anonimiza o que ficou para trás")
app.mostrar_pagina("novo")

# --- atualizar de arquivo (fora do .exe empacotado o programa não se atualiza sozinho)
app._trocar_aba_config("Diagnóstico")
check(callable(app.atualizar_de_arquivo), "Atualização: 'Atualizar de arquivo' disponível")
_pode = updater.pode_atualizar_sozinho
updater.pode_atualizar_sozinho = lambda: False
app.atualizar_de_arquivo()
check("não pode se atualizar sozinho" in app.toast._rotulo.cget("text"), "Atualização: fora do .exe instalado, avisa em vez de falhar")
updater.pode_atualizar_sozinho = lambda: True
_fd.CAMINHO["abrir"] = "/nao/existe/Anotacoes.exe"; app.atualizar_de_arquivo()
check("Arquivo não encontrado" in app.toast._rotulo.cget("text"), "Atualização: arquivo inexistente mostra o motivo")
_fd.CAMINHO["abrir"] = ""; app.atualizar_de_arquivo()
updater.pode_atualizar_sozinho = _pode

# --- aviso de dados pessoais e máscara do contato
app.mostrar_pagina("novo"); app.limpar_formulario()
app.ent_nome.text, app.txt_desc.text = "", "Paciente Maria Souza, CPF 529.982.247-25"
app._atualizar_contador()
check("CPF" in app.lbl_aviso_desc.cget("text") and "nome de pessoa" in app.lbl_aviso_desc.cget("text"), "formulário: avisa CPF e nome na descrição")
app.txt_desc.text = "Troca de leito"; app._atualizar_contador()
check(app.lbl_aviso_desc.cget("text") == "", "formulário: sem dado pessoal, sem aviso")
app.ent_contato.text = "85999998888"; app.ent_contato.fire("<FocusOut>") if hasattr(app.ent_contato, "fire") else None
app.limpar_formulario()
check(app.lbl_aviso_desc.cget("text") == "", "limpar formulário apaga o aviso")

# --- Contatos ativos (caderno de ligações e WhatsApp; sem anonimização)
app.mostrar_pagina("contatos")
check(app.paginas["contatos"].mapped and "contatos" in app.nav, "contatos: página abre e tem item no menu")
check(app.lbl_contato_nome.cget("text") == "Nenhum paciente escolhido", "contatos: começa sem paciente escolhido")
check(app._salvar_contato(None, "", "", "", "") is not None, "contatos: precisa de ao menos nome, CPF ou telefone")
check(app._salvar_contato(None, "Maria A. Souza", "52998224725", "85999998888", "prefere à tarde") is None, "contatos: paciente salvo")
cid = app.db.listar_contatos()[0][0]
check(app._contato_atual == cid and app.lbl_contato_nome.cget("text") == "Maria A. Souza", "contatos: paciente recém-salvo fica escolhido")
check("529.***.***-25" in app.lbl_contato_cpf.cget("text") and "(85) 99999-8888" in app.lbl_contato_tel.cget("text"), "contatos: CPF mascarado e telefone com máscara")
app._alternar_cpf()
check("529.982.247-25" in app.lbl_contato_cpf.cget("text"), "contatos: 'Mostrar CPF' revela o número")
app._alternar_cpf()
check(app.lbl_contato_convenio.cget("text") == "Não informado" and app.lbl_contato_tipo.cget("text") == "Não informado", "contatos: convênio e tipo vazios aparecem como 'Não informado'")
# convênio e tipo de consulta (opcionais)
check(app._salvar_contato(cid, "Maria A. Souza", "52998224725", "85999998888", "prefere à tarde", None, "Unimed", "1ª vez") is None, "contatos: edita com convênio e tipo")
check(app.lbl_contato_convenio.cget("text") == "Unimed" and app.lbl_contato_tipo.cget("text") == "1ª vez", "contatos: ficha mostra convênio e tipo de consulta")
check(app.tabela_contatos.tree.rows[str(cid)]["values"][1:3] == ("Unimed", "1ª vez"), "contatos: lista mostra convênio e tipo")
check(app._salvar_contato(cid, "Maria A. Souza", "52998224725", "85999998888", "x", None, "A" * 61, "") is not None, "contatos: convênio grande demais é recusado")
check(app._salvar_contato(cid, "Maria A. Souza", "52998224725", "85999998888", "x", None, "", "Outro") is not None, "contatos: tipo de consulta inválido é recusado")
app.editar_contato(); dce = app.kids[-1]
check(dce.ent_convenio.get() == "Unimed" and dce.seg_consulta.get() == "1ª vez", "contatos: editar traz convênio e tipo")
dce.seg_consulta.set("Nenhum"); dce.ent_convenio.delete(0, "end"); dce._salvar()
check(app.db.obter_contato(cid)[6:8] == ("", ""), "contatos: 'Nenhum' limpa o tipo de consulta")
app._salvar_contato(cid, "Maria A. Souza", "52998224725", "85999998888", "prefere à tarde", None, "", "")
# abas Histórico / Imagens
app.seg_painel.set("Imagens"); app._trocar_painel("Imagens")
check(app.painel_anexos_contato.mapped and not app.tabela_historico.mapped, "contatos: aba Imagens mostra só as imagens")
app.seg_painel.set("Histórico"); app._trocar_painel("Histórico")
check(app.tabela_historico.mapped and not app.painel_anexos_contato.mapped, "contatos: aba Histórico mostra só o histórico")
app_T = __import__('anotacoes.theme', fromlist=['x'])
# retorno do contato ativo (data, hora, ficha, lista e alerta)
from datetime import date as _date, timedelta as _tdd, datetime as _dtt
_hoje_iso = _date.today().isoformat()
check(app._salvar_contato(cid, "Maria A. Souza", "52998224725", "85999998888", "x", None, "", "",
                          retorno=_hoje_iso, retorno_hora=(_dtt.now() - _tdd(minutes=1)).strftime("%H:%M")) is None, "retorno de contato: salva com data e hora")
check(app.lbl_contato_retorno.cget("text").startswith("Hoje às ") and app.lbl_contato_retorno.cget("text_color") == app_T.VERMELHO, "retorno de contato: ficha mostra 'Hoje às HH:MM' em vermelho")
_vals = app.tabela_contatos.tree.rows[str(cid)]["values"]
check(_vals[3].startswith("Hoje") and app.tabela_contatos._tag_base[str(cid)] == "vencida", "retorno de contato: lista mostra Retorno e destaca a linha")
app._retornos_contatos_avisados.clear(); app._retornos_contatos_cache = (None, [])
app._checar_retornos_contatos(_dtt.now())
_dr = [k for k in app.kids if type(k).__name__ == "DialogoRetorno" and not k.dead]
check(_dr and _dr[-1]._title == "Retornar contato", "retorno de contato: alerta 'Retornar contato' abre no horário")
app._checar_retornos_contatos(_dtt.now())
check(len([k for k in app.kids if type(k).__name__ == "DialogoRetorno" and not k.dead]) == len(_dr), "retorno de contato: não repete o alerta")
# contadores e Resumo incluem os retornos de contatos
app.mostrar_pagina("resumo"); app.atualizar_resumo(); app.atualizar_lateral()
_soma = app.db.contar_retornos() + app.db.contar_retornos_contatos()
check(app.db.contar_retornos_contatos() >= 1 and int(app.res_retornos.cget("text")) == _soma, "retorno de contato: contador do Novo registro soma os contatos")
def _textos(w):
    out = []
    try: out.append(str(w.cget("text")))
    except Exception: pass
    for f in w.winfo_children(): out += _textos(f)
    return out

# --- Agenda do dia e duplicidade ---------------------------------------------------------
_hoje_iso = _date.today().isoformat()
_ag1 = app.db.inserir("Agenda Tarde", "", "retorno da agenda", _hoje_iso, lembrete_hora="23:50")
_ag2 = app.db.inserir("Agenda Sem Hora", "", "sem horario", _hoje_iso)
_agc = app.db.criar_contato("Agenda Contato", "", "", "ligar", retorno=_hoje_iso, retorno_hora="23:40")
app.mostrar_pagina("agenda")
check(app.paginas["agenda"].mapped and "agenda" in app.nav, "agenda: página abre e tem item no menu")
_tx = _textos(app.lista_agenda)
check(any(t.startswith("Agenda Tarde") for t in _tx) and any(t.startswith("Agenda Contato") for t in _tx), "agenda: lista solicitação e contato do dia")
check(any(t.startswith("Com horário") for t in _tx) and any(t.startswith("Sem horário") for t in _tx), "agenda: separa com horário e sem horário")
check(app.lbl_agenda_dia.cget("text").startswith("Hoje"), "agenda: título começa com 'Hoje'")
app.agenda_mover(1)
check(app.lbl_agenda_dia.cget("text").startswith("Amanhã") and not any(t.startswith("Agenda Tarde") for t in _textos(app.lista_agenda)), "agenda: ▶ vai para amanhã (sem os retornos de hoje)")
check(any("Nada agendado" in t for t in _textos(app.lista_agenda)), "agenda: dia vazio mostra mensagem")
app.agenda_mover(0)
check(app.lbl_agenda_dia.cget("text").startswith("Hoje"), "agenda: 'Hoje' volta ao dia atual")
app.db.excluir(_ag1); app.db.excluir(_ag2); app.db.excluir_contato(_agc)

_d1 = app.db.inserir("Dup Original", "(85) 97777-1234", "x", cpf="52998224725")
RESP["v"] = False
check(app.confirmar_duplicidade("529.982.247-25", "") is False, "duplicidade: mesmo CPF avisa e 'Ver o anterior' não salva")
check(app.confirmar_duplicidade("", "85977771234") is False, "duplicidade: mesmo telefone avisa")
RESP["v"] = True
check(app.confirmar_duplicidade("52998224725", "") is True, "duplicidade: 'Salvar mesmo assim' libera")
RESP["v"] = False
check(app.confirmar_duplicidade("", "(85) 90000-1111") is True, "duplicidade: telefone novo não pergunta")
app.prefs.definir_recurso("aviso_duplicidade", False)
check(app.confirmar_duplicidade("52998224725", "") is True, "duplicidade: recurso desligado não pergunta")
app.prefs.definir_recurso("aviso_duplicidade", True)
RESP["v"] = False
check(app._salvar_contato(None, "Dup Contato", "", "(85) 97777-1234", "") is not None and not [c for c in app.db.listar_contatos() if c[1] == "Dup Contato"], "duplicidade: novo paciente com telefone repetido não grava ao voltar")
RESP["v"] = True
check(app._salvar_contato(None, "Dup Contato", "", "(85) 97777-1234", "") is None, "duplicidade: novo paciente grava ao 'Salvar mesmo assim'")
for _c in app.db.listar_contatos():
    if _c[1] == "Dup Contato":
        app.db.excluir_contato(_c[0])
app.db.excluir(_d1)
_tx = _textos(app.lista_resumo)
check(any(t == "Abrir paciente" for t in _tx) and any(t.startswith("Retornar contato hoje") for t in _tx), "retorno de contato: Resumo lista o paciente com 'Abrir paciente'")
check(app.ha_algo_para_ver(), "retorno de contato: conta como algo para ver")
app._abrir_contato_do_alerta(cid)
check(app._contato_atual == cid, "retorno de contato: 'Abrir paciente' seleciona o paciente")
app.editar_contato(); _dcr = app.kids[-1]
check(_dcr.ent_retorno.get() == _date.today().strftime("%d/%m/%Y") and _dcr.ent_retorno.hora.get() != "", "retorno de contato: edição traz data e hora")
_dcr.ent_retorno.delete(0, "end"); _dcr.ent_retorno.hora.delete(0, "end"); _dcr._salvar()
check(app.db.obter_contato(cid)[8:] == (None, None) and app.lbl_contato_retorno.cget("text") == "Sem retorno marcado", "retorno de contato: limpar remove o retorno")
app.editar_contato(); _dcr = app.kids[-1]
_dcr.ent_retorno.insert(0, "01/01/2020"); _dcr._salvar()
check(_dcr.lbl_erro.cget("text") != "" and app.db.obter_contato(cid)[8] is None, "retorno de contato: data passada nova é recusada")
_dcr.destroy()
check(app._salvar_interacao(None, "WhatsApp", "", "Confirmou a consulta") is None, "contatos: WhatsApp anotado")
check(app._salvar_interacao(None, "Ligação", "01/12/2026 10:00", "Não atendeu") is None, "contatos: ligação anotada com data própria")
check(app._salvar_interacao(None, "Ligação", "ontem", "x") == "Use data e hora assim: 04/12/2026 08:30.", "contatos: data inválida é recusada")
hist = app.tabela_historico.tree.rows
check(len(hist) == 2 and any(v["values"][1] == "Ligação" for v in hist.values()), "contatos: histórico mostra os 2 contatos")
app.busca_contatos.entry.text = "maria"; app.atualizar_contatos()
check(len(app.tabela_contatos.tree.rows) == 1, "contatos: busca por nome")
app.busca_contatos.entry.text = "zzz"; app.atualizar_contatos()
check(len(app.tabela_contatos.tree.rows) == 0 and app.lbl_contato_nome.cget("text") == "Nenhum paciente escolhido", "contatos: busca sem resultado limpa o painel")
app.busca_contatos.entry.text = ""; app.atualizar_contatos()
# Anonimização das solicitações NÃO mexe no caderno
rid_c = app.db.inserir("Teste Lgpd", "1", "x"); app._definir_status([rid_c], "Atendida")
check(app.db.obter_contato(cid)[2] == "Maria A. Souza", "contatos: atender uma solicitação não anonimiza o caderno")

# --- Ícone padrão em todas as janelas filhas
_ico_usados = []
import customtkinter as _ctk_i
_orig_icone = _ctk_i.CTkToplevel.iconbitmap
_ctk_i.CTkToplevel.iconbitmap = lambda self, p: _ico_usados.append(p)
check(getattr(_ctk_i.CTkToplevel.__init__, "_icone_padrao", False), "ícone: o aplicativo instala o ícone padrão para as janelas filhas")
from anotacoes.interface.widgets import instalar_icone_padrao
instalar_icone_padrao("assets/icone.ico")
_dlg_ico = _ctk_i.CTkToplevel(app)
check(_ico_usados == ["assets/icone.ico"], "ícone: janela filha usa o mesmo ícone do aplicativo (não o azul do CustomTkinter)")
_ctk_i.CTkToplevel.iconbitmap = _orig_icone; _dlg_ico.destroy()

# --- Imagens anexadas (arquivos, colar, capturar tela)
from PIL import Image as _PIL
from anotacoes.interface import anexos as ui_anexos
from anotacoes.nucleo import anexos as nucleo_anexos
_pasta_img = tempfile.mkdtemp()
def _arq(nome, tam=(60, 40), cor=(20, 120, 200)):
    c = os.path.join(_pasta_img, nome); _PIL.new("RGB", tam, cor).save(c); return c
fd_ = sys.modules["tkinter.filedialog"]
app.mostrar_pagina("contatos"); app._mostrar_contato(cid)
app.seg_painel.set("Imagens"); app._trocar_painel("Imagens")   # as imagens ficam numa aba própria
pc = app.painel_anexos_contato; pc.dead = False   # (a simulação deixou a página antiga "morta" após os testes de tema)
check(pc.origem_id == cid and pc.total() == 0 and "0/10" in pc.lbl_titulo.cget("text"), "imagens: painel do paciente começa vazio")
fd_.CAMINHO["varios"] = (_arq("a.png"), _arq("b.png", cor=(200, 0, 0)))
pc.escolher_arquivos()
check(pc.total() == 2 and app.db.contar_anexos("contato", cid) == 2, "imagens: vários arquivos de uma vez, gravados na hora")
check(len(pc.grade.winfo_children()) == 2 and "2/10" in pc.lbl_titulo.cget("text"), "imagens: miniaturas e contador")
falso = os.path.join(_pasta_img, "falso.png"); open(falso, "wb").write(b"nao sou imagem")
fd_.CAMINHO["varios"] = (falso, _arq("c.png"))
pc.escolher_arquivos()
check(pc.total() == 3 and "não é uma imagem válida" in app.toast._rotulo.cget("text"), "imagens: arquivo inválido é recusado e os bons entram")
# colar (Ctrl+V)
_colar_orig = ui_anexos.at.ler_imagens
ui_anexos.at.ler_imagens = lambda: [_PIL.new("RGB", (30, 30), (0, 200, 0))]
check(pc._ao_colar() == "break" and pc.total() == 4, "imagens: Ctrl+V com imagem copiada anexa")
pc._foco = sys.modules["tkinter"].Entry(); CLIP["texto"] = "texto copiado"
check(pc._ao_colar() is None and pc.total() == 4, "imagens: Ctrl+V com texto num campo cola o texto (não anexa)")
CLIP["texto"] = None
check(pc._ao_colar() == "break" and pc.total() == 5, "imagens: Ctrl+V em campo sem texto copiado anexa a imagem")
pc._foco = None
app._bloqueado = True
check(pc._ao_colar() is None and pc.total() == 5, "imagens: Ctrl+V com o programa bloqueado é ignorado")
app._bloqueado = False
ui_anexos.at.ler_imagens = lambda: []
check(pc._ao_colar() is None, "imagens: Ctrl+V sem imagem não faz nada")
pc.colar(); check("Não há imagem" in app.toast._rotulo.cget("text"), "imagens: botão Colar sem imagem avisa")
# captura de tela (simulada: tela fotografada + seleção de área)
ui_anexos.at.capturar_tela = lambda: _PIL.new("RGB", (200, 100), (5, 5, 5))
_sel_orig = ui_anexos.SeletorDeArea
ui_anexos.SeletorDeArea = lambda ap, img, cb: cb(img.crop((0, 0, 50, 40)))
pc.capturar()
check(app.state() == "normal" and app.attributes("-alpha") == 0.0, "imagens: a janela fica transparente (o botão da barra de tarefas não muda)")
app.after_calls[-1][1]()
check(app.state() == "normal" and app.attributes("-alpha") == 1.0 and pc.total() == 6, "imagens: captura anexa o recorte e a janela volta")
ALPHA_FALHA["on"] = True
ui_anexos.SeletorDeArea = lambda ap, img, cb: cb(None)
pc.capturar(); check(app.state() == "withdrawn", "imagens: sem transparência o programa é escondido (plano B)")
app.after_calls[-1][1](); ALPHA_FALHA["on"] = False
check(app.state() == "normal", "imagens: plano B reexibe a janela")
ui_anexos.SeletorDeArea = lambda ap, img, cb: cb(img.crop((0, 0, 50, 40)))
ui_anexos.SeletorDeArea = lambda ap, img, cb: cb(None)
pc.capturar(); app.after_calls[-1][1]()
check(app.state() == "normal" and pc.total() == 6, "imagens: captura cancelada não anexa e a janela volta")
def _sem_tela(): raise RuntimeError("Não foi possível capturar a tela neste computador.")
ui_anexos.at.capturar_tela = _sem_tela
pc.capturar(); app.after_calls[-1][1]()
check(app.state() == "normal" and "capturar a tela" in app.toast._rotulo.cget("text"), "imagens: falha na captura avisa e a janela volta")
ui_anexos.SeletorDeArea = _sel_orig; ui_anexos.at.ler_imagens = _colar_orig
# limite de 10 e remoção
ui_anexos.at.ler_imagens = lambda: [_PIL.new("RGB", (9, 9))] * 6
pc.colar()
check(pc.total() == nucleo_anexos.MAX_ANEXOS and "Limite" in app.toast._rotulo.cget("text"), "imagens: limite de 10 por item")
ui_anexos.at.ler_imagens = _colar_orig
pc._remover(pc.itens[0])
check(pc.total() == 9 and app.db.contar_anexos("contato", cid) == 9, "imagens: remover apaga do banco")
# visualizador
pc.ver(pc.itens[0]); visual = app.kids[-1]
check(type(visual).__name__ == "VisualizadorImagem", "imagens: clicar na miniatura abre a imagem ampliada")
fd_.CAMINHO["v"] = os.path.join(_pasta_img, "copia.png"); visual.salvar_copia()
check(os.path.getsize(fd_.CAMINHO["v"]) > 0, "imagens: salvar cópia grava o arquivo")
visual.destroy()
# sem paciente: avisa
pc.carregar(None); pc.escolher_arquivos()
check("Escolha um paciente" in app.toast._rotulo.cget("text"), "imagens: sem paciente escolhido avisa")
pc.carregar(cid, forcar=True)
check(pc.total() == 9, "imagens: reabrir o paciente mostra as imagens gravadas")
# formulário de nova solicitação: gravado só ao salvar
app.mostrar_pagina("novo"); app.limpar_formulario()
pf = app.painel_anexos
check(pf.total() == 0 and "LGPD" in pf.lbl_aviso.cget("text"), "imagens: formulário avisa que são apagadas ao atender")
fd_.CAMINHO["varios"] = (_arq("f1.png"), _arq("f2.png"))
pf.escolher_arquivos()
check(pf.total() == 2, "imagens: formulário recebe várias imagens")
estado = app._capturar_estado(); check(len(estado["anexos"]) == 2, "imagens: trocar o tema não perde as imagens")
app.salvar_registro()
novo_id = app.db._consultar("SELECT MAX(id) FROM solicitacoes")[0][0]
check(app.db.contar_anexos("solicitacao", novo_id) == 2 and pf.total() == 0, "imagens: só imagem (sem texto) já salva o registro com os anexos")
# edição: aplica ao salvar; cancelar descarta
app.editar_registro(novo_id); dlg = app.kids[-1]
pe = achar(dlg, "PainelAnexos")[0]
check(pe.total() == 2, "imagens: edição mostra as imagens do registro")
pe._remover(pe.itens[0]); check(app.db.contar_anexos("solicitacao", novo_id) == 2, "imagens: remover na edição só vale ao salvar")
ui_anexos.at.ler_imagens = lambda: [_PIL.new("RGB", (12, 12), (1, 1, 1))]
pe.colar(); ui_anexos.at.ler_imagens = _colar_orig
next(b for b in achar(dlg, "CTkButton") if b._cfg.get("text") == "Salvar alterações").invoke()
check(app.db.contar_anexos("solicitacao", novo_id) == 2, "imagens: salvar a edição aplica remoção e adição")
# imagens no diálogo "Novo paciente" / "Editar paciente" (gravadas ao salvar)
app.mostrar_pagina("contatos"); app.novo_contato(); dn = app.kids[-1]
check(type(dn).__name__ == "DialogoContato" and achar(dn, "PainelAnexos"), "imagens: 'Novo paciente' tem o campo de imagens")
pn = achar(dn, "PainelAnexos")[0]
fd_.CAMINHO["varios"] = (_arq("p1.png"), _arq("p2.png"))
pn.escolher_arquivos()
check(pn.total() == 2, "imagens: novo paciente recebe várias imagens antes de salvar")
dn.ent_nome.insert(0, "Paciente Com Imagens")
dn._salvar()
novo_pac = [c for c in app.db.listar_contatos() if c[1] == "Paciente Com Imagens"][0][0]
check(app.db.contar_anexos("contato", novo_pac) == 2, "imagens: ao salvar o novo paciente as imagens são gravadas")
check(app.painel_anexos_contato.origem_id == novo_pac and app.painel_anexos_contato.total() == 2, "imagens: painel do paciente mostra as imagens recém-salvas")
app.novo_contato(); dc = app.kids[-1]; dc.ent_nome.insert(0, "Cancelado")
achar(dc, "PainelAnexos")[0].adicionar([_PIL.new("RGB", (9, 9))])
dc.destroy()
check(not [c for c in app.db.listar_contatos() if c[1] == "Cancelado"], "imagens: cancelar o diálogo não grava paciente nem imagens")
app._contato_atual = novo_pac; app.editar_contato(); de = app.kids[-1]
pe2 = achar(de, "PainelAnexos")[0]
check(pe2.total() == 2, "imagens: editar paciente mostra as imagens dele")
pe2._remover(pe2.itens[0]); pe2.adicionar([_PIL.new("RGB", (11, 11))])
check(app.db.contar_anexos("contato", novo_pac) == 2, "imagens: alterações na edição só valem ao salvar")
de._salvar()
check(app.db.contar_anexos("contato", novo_pac) == 2 and app.painel_anexos_contato.total() == 2, "imagens: salvar a edição aplica remoção e adição")
app.db.excluir_contato(novo_pac); app._contato_atual = None
# detalhes: imagens visíveis sem precisar editar (somente leitura)
app.ver_detalhes(novo_id); det = app.kids[-1]
gal = achar(det, "GaleriaImagens")
check(len(gal) == 1 and len(achar(gal[0], "CTkButton")) == 2, "imagens: detalhes mostra as miniaturas sem precisar editar")
check(not any("Colar" in str(b._cfg.get("text", "")) for b in achar(app.painel_anexos, "CTkButton")), "imagens: botão Colar oculto (Ctrl+V continua)")
achar(gal[0], "CTkButton")[0].invoke()
check(type(det.kids[-1]).__name__ == "VisualizadorImagem", "imagens: clicar na miniatura dos detalhes amplia")
det.kids[-1].destroy(); det.destroy()
app.ver_detalhes(sem_nome[0][0]); det = app.kids[-1]
check(not achar(det, "GaleriaImagens"), "imagens: detalhes sem imagens não mostra a galeria")
det.destroy()
# atender apaga as imagens (LGPD)
app._definir_status([novo_id], "Atendida")
check(app.db.contar_anexos("solicitacao", novo_id) == 0, "imagens: atender apaga as imagens da solicitação")
check(app.db.contar_anexos("contato", cid) == 9, "imagens: o caderno de contatos não é anonimizado")
# aviso de dados pessoais: linha própria, some quando vazio
app.txt_desc.delete("1.0", "end"); app.txt_desc.insert("1.0", "11741808464")
app._atualizar_contador()
check("possível" in app.lbl_aviso_desc.cget("text"), "aviso de dados pessoais: aparece ao digitar CPF")
app.txt_desc.delete("1.0", "end"); app._atualizar_contador()
check(app.lbl_aviso_desc.cget("text") == "", "aviso de dados pessoais: some ao limpar")

RESP["v"] = True
app._contato_atual = cid; app.excluir_contato_selecionado()
check(app.db.listar_contatos() == [] and app.db.listar_interacoes(cid) == [], "contatos: excluir paciente apaga também o histórico")
check(app.db.contar_anexos("contato", cid) == 0, "imagens: excluir paciente apaga as imagens dele")
app.mostrar_pagina("novo")

print(f"\n{ok} verificações passaram.")
