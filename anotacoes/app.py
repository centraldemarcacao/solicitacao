"""
app.py
------
Inicialização do programa. Use `python main.py` (ou `python -m anotacoes`).
"""

import logging
import sys

log = logging.getLogger(__name__)


def _identificar_aplicativo() -> None:
    """No Windows, agrupa a janela com o ícone correto na barra de tarefas."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ligacontraocancer.solicitacoes"
        )
    except Exception:
        log.debug("Falha ignorada em _identificar_aplicativo()", exc_info=True)


def main(argv=None) -> None:
    _identificar_aplicativo()
    argv = sys.argv[1:] if argv is None else argv

    if "--autoteste" in argv:                  # CI/TI: confere os módulos do .exe, sem janela
        from anotacoes.nucleo import autoteste
        sys.exit(autoteste.main())

    if "--verificar-conexao" in argv:          # para a TI / Agendador de Tarefas: sem janela
        sys.exit(verificar_conexao())

    # Uma janela só: com "Iniciar com o Windows", é fácil abrir o programa duas vezes.
    from anotacoes.nucleo import instancia
    if not instancia.adquirir():
        _avisar_ja_aberto()
        return

    from anotacoes.interface.janela import App

    app = App(minimizado="--minimizado" in argv)
    app.mainloop()


def _avisar_ja_aberto() -> None:
    try:
        from tkinter import Tk, messagebox
        raiz = Tk()
        raiz.withdraw()
        messagebox.showinfo("Programa já aberto",
                            "O programa já está aberto neste computador "
                            "(procure-o na barra de tarefas).")
        raiz.destroy()
    except Exception:
        log.debug("Falha ignorada em _avisar_ja_aberto()", exc_info=True)


def verificar_conexao() -> int:
    """Testa pasta de atualização, certificados e GitHub e imprime o resultado.
    Código de saída: 0 = tudo certo (ou apenas avisos), 1 = algum teste falhou."""
    from anotacoes.nucleo import diagnostico
    from anotacoes.nucleo.configuracao import origens_de_atualizacao

    o = origens_de_atualizacao()
    marcas = {diagnostico.OK: "[ OK ]", diagnostico.AVISO: "[AVISO]",
              diagnostico.ERRO: "[ERRO]", diagnostico.PULADO: "[ -- ]"}
    falhou = False
    for r in diagnostico.verificar_tudo(o["repositorio"], o["pasta"], o["github"]):
        print(f"{marcas.get(r.estado, '[?]')} {r.nome}: {r.mensagem}")
        falhou = falhou or r.estado == diagnostico.ERRO
    return 1 if falhou else 0
