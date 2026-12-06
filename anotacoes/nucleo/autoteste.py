"""
autoteste.py
------------
`Anotacoes.exe --autoteste`: confere, SEM abrir janela, se o programa carregou tudo o que precisa.

Serve para pegar o erro clássico do executável: um módulo usado só em certas telas (captura de tela,
criptografia, certificados) que o PyInstaller deixou de empacotar e só quebraria na mão do usuário.
O resultado vai para um arquivo de texto (o .exe sem janela não tem console) e o código de saída é
0 (tudo certo) ou 1 (algo falhou). O Publicar versão roda isto no .exe antes de publicar.
"""

import importlib
import io
import os
import tempfile
from typing import List, Tuple

# (módulo, obrigatório). tkinter/customtkinter só existem onde há interface.
MODULOS = (
    ("sqlite3", True),
    ("ssl", True),
    ("PIL.Image", True),
    ("PIL.ImageOps", True),
    ("PIL.ImageEnhance", True),
    ("PIL.ImageGrab", True),
    ("cryptography.hazmat.primitives.ciphers.aead", True),
    ("certifi", True),
    ("tkinter", False),
    ("tkinter.filedialog", False),
    ("tkinter.messagebox", False),
    ("customtkinter", False),
    ("PIL.ImageTk", False),
    ("PIL._tkinter_finder", False),
)


def nome_do_relatorio() -> str:
    return os.path.join(tempfile.gettempdir(), "anotacoes_autoteste.txt")


def _importar(nome: str) -> Tuple[bool, str]:
    try:
        importlib.import_module(nome)
        return True, "ok"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _banco_com_imagem(pasta: str) -> Tuple[bool, str]:
    """Cria um banco, grava e lê uma imagem, atende (anonimiza) e faz backup."""
    from PIL import Image
    from anotacoes.nucleo import anexos
    from anotacoes.nucleo.database import STATUS_ATENDIDA, Database
    saida = io.BytesIO()
    Image.new("RGB", (64, 48), (10, 120, 200)).save(saida, "PNG")
    db = Database(os.path.join(pasta, "autoteste.db"))
    rid = db.inserir("Paciente Teste", "(85) 99999-0000", "descrição")
    aid = db.adicionar_anexo(anexos.ORIGEM_SOLICITACAO, rid,
                             anexos.preparar_imagem(saida.getvalue(), "t.png"))
    if not db.obter_anexo(aid):
        return False, "imagem não foi lida de volta"
    anexos.miniatura(db.obter_anexo(aid)[2], 32)
    db.atualizar_status(rid, STATUS_ATENDIDA)
    if db.contar_anexos(anexos.ORIGEM_SOLICITACAO, rid) != 0:
        return False, "a anonimização não apagou a imagem"
    db.fazer_backup()
    return True, "banco, imagem, anonimização e backup"


def _certificados() -> Tuple[bool, str]:
    import certifi
    return (os.path.isfile(certifi.where()), certifi.where())


def executar() -> List[Tuple[str, bool, bool, str]]:
    """[(item, obrigatório, ok, detalhe)]"""
    itens = [(f"importar {m}", obrig, *_importar(m)) for m, obrig in MODULOS]
    with tempfile.TemporaryDirectory(prefix="anotacoes_autoteste_") as pasta:
        for nome, funcao in (("banco de dados", lambda: _banco_com_imagem(pasta)),
                             ("certificados (certifi)", _certificados)):
            try:
                ok, detalhe = funcao()
            except Exception as exc:
                ok, detalhe = False, f"{type(exc).__name__}: {exc}"
            itens.append((nome, True, ok, detalhe))
    return itens


def main() -> int:
    itens = executar()
    linhas = []
    falhou = False
    for nome, obrigatorio, ok, detalhe in itens:
        # Na interface (exe) tudo é obrigatório; fora dela, tkinter pode não existir (servidor, CI).
        exigido = obrigatorio or _no_executavel()
        falhou = falhou or (exigido and not ok)
        linhas.append(f"[{'OK' if ok else 'ERRO'}] {nome}: {detalhe}")
    texto = "\n".join(linhas) + f"\nRESULTADO: {'FALHOU' if falhou else 'OK'}\n"
    try:
        with open(nome_do_relatorio(), "w", encoding="utf-8") as arq:
            arq.write(texto)
    except OSError:
        pass
    try:
        print(texto)
    except Exception:
        pass
    return 1 if falhou else 0


def _no_executavel() -> bool:
    import sys
    return bool(getattr(sys, "frozen", False))
