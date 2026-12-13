"""
arrastar_soltar.py
------------------
Arrastar arquivos do Explorador do Windows para a janela (sem biblioteca extra): a janela passa
a aceitar arquivos (`DragAcceptFiles`) e a mensagem WM_DROPFILES é lida por um "subclass" do
procedimento da janela, feito com ctypes. Fora do Windows não faz nada (`disponivel()` é False).

Tudo é à prova de falhas: qualquer erro aqui só desliga o recurso, nunca derruba o programa.
O retorno de chamada roda na thread da interface (o laço de mensagens do Tk).
"""

import logging
import sys
from typing import Callable, Dict, List

log = logging.getLogger(__name__)

WM_DROPFILES = 0x0233
WM_COPYGLOBALDATA = 0x0049
WM_NCDESTROY = 0x0082
GWL_WNDPROC = -4
MSGFLT_ALLOW = 1
_TODOS = 0xFFFFFFFF

_registros: Dict[int, dict] = {}     # hwnd -> {"antigo", "proc", "ao_soltar"} (mantém a ref viva)
_api = None


def disponivel() -> bool:
    return sys.platform == "win32"


def _carregar_api():
    """Declara as funções do Windows com os tipos certos (essencial em 64 bits)."""
    global _api
    if _api is not None:
        return _api
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    long_ptr = ctypes.c_ssize_t
    proc_tipo = ctypes.WINFUNCTYPE(long_ptr, wintypes.HWND, wintypes.UINT,
                                   wintypes.WPARAM, wintypes.LPARAM)
    definir = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
    definir.argtypes = [wintypes.HWND, ctypes.c_int, long_ptr]
    definir.restype = long_ptr
    chamar = user32.CallWindowProcW
    chamar.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
                       wintypes.WPARAM, wintypes.LPARAM]
    chamar.restype = long_ptr
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    shell32.DragAcceptFiles.restype = None
    shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragFinish.argtypes = [wintypes.HANDLE]
    shell32.DragFinish.restype = None
    try:
        filtro = user32.ChangeWindowMessageFilterEx
        filtro.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.DWORD, ctypes.c_void_p]
        filtro.restype = wintypes.BOOL
    except AttributeError:          # Windows muito antigo
        filtro = None
    _api = {"ctypes": ctypes, "user32": user32, "shell32": shell32, "definir": definir,
            "chamar": chamar, "proc_tipo": proc_tipo, "filtro": filtro}
    return _api


def ler_arquivos(hdrop) -> List[str]:
    """Caminhos contidos no HDROP de uma mensagem WM_DROPFILES (e libera o HDROP)."""
    api = _carregar_api()
    shell32, ctypes = api["shell32"], api["ctypes"]
    caminhos: List[str] = []
    try:
        total = shell32.DragQueryFileW(hdrop, _TODOS, None, 0)
        for i in range(total):
            tamanho = shell32.DragQueryFileW(hdrop, i, None, 0)
            buffer = ctypes.create_unicode_buffer(tamanho + 1)
            shell32.DragQueryFileW(hdrop, i, buffer, tamanho + 1)
            if buffer.value:
                caminhos.append(buffer.value)
    finally:
        shell32.DragFinish(hdrop)
    return caminhos


def hwnds_da_janela(widget) -> List[int]:
    """HWNDs que precisam aceitar arquivos: o da janela Tk e o da moldura (pai) dela."""
    api = _carregar_api()
    interno = int(widget.winfo_id())
    lista = [interno]
    pai = api["user32"].GetParent(interno)
    if pai:
        lista.append(int(pai))
    return lista


def aceitar_arquivos(hwnds: List[int], ao_soltar: Callable[[List[str]], None]) -> bool:
    """Faz cada hwnd aceitar arquivos soltos. `ao_soltar(caminhos)` roda na thread da interface.
    Retorna True se pelo menos um hwnd foi configurado. Chamar de novo troca o retorno de chamada."""
    if not disponivel():
        return False
    try:
        api = _carregar_api()
    except Exception:
        log.warning("Arrastar e soltar indisponível", exc_info=True)
        return False
    ok = False
    for hwnd in hwnds:
        try:
            if hwnd in _registros:
                _registros[hwnd]["ao_soltar"] = ao_soltar
                ok = True
                continue
            registro = {"ao_soltar": ao_soltar, "antigo": None, "proc": None}

            def procedimento(h, msg, wparam, lparam, _r=registro, _api=api):
                try:
                    if msg == WM_DROPFILES:
                        caminhos = ler_arquivos(wparam)
                        if caminhos:
                            _r["ao_soltar"](caminhos)
                        return 0
                    if msg == WM_NCDESTROY:
                        _api["definir"](h, GWL_WNDPROC, _r["antigo"])
                        _registros.pop(int(h or 0), None)
                except Exception:
                    log.warning("Falha ao receber arquivos arrastados", exc_info=True)
                return _api["chamar"](_r["antigo"], h, msg, wparam, lparam)

            proc = api["proc_tipo"](procedimento)
            registro["proc"] = proc
            ponteiro = api["ctypes"].cast(proc, api["ctypes"].c_void_p).value
            antigo = api["definir"](hwnd, GWL_WNDPROC, ponteiro)
            if not antigo:
                continue
            registro["antigo"] = antigo
            _registros[hwnd] = registro
            api["shell32"].DragAcceptFiles(hwnd, True)
            if api["filtro"] is not None:       # programa "como administrador": libera a mensagem
                for mensagem in (WM_DROPFILES, WM_COPYGLOBALDATA):
                    api["filtro"](hwnd, mensagem, MSGFLT_ALLOW, None)
            ok = True
        except Exception:
            log.warning("Não foi possível ativar arrastar e soltar em %s", hwnd, exc_info=True)
    return ok


def simular_soltura(hwnd: int, caminhos: List[str]) -> None:
    """Só para testes: envia à janela uma WM_DROPFILES como o Explorador enviaria."""
    import struct
    api = _carregar_api()
    ctypes = api["ctypes"]
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    texto = ("\0".join(caminhos) + "\0\0").encode("utf-16-le")
    dados = struct.pack("<IiiII", 20, 0, 0, 0, 1) + texto        # DROPFILES + lista de caminhos
    memoria = kernel32.GlobalAlloc(0x0002 | 0x0040, len(dados))   # MOVEABLE | ZEROINIT
    ponteiro = kernel32.GlobalLock(memoria)
    ctypes.memmove(ponteiro, dados, len(dados))
    kernel32.GlobalUnlock(memoria)
    enviar = api["user32"].SendMessageW
    enviar.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    enviar.restype = ctypes.c_ssize_t
    enviar(hwnd, WM_DROPFILES, memoria, 0)
