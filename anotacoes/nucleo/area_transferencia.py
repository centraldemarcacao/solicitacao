"""
area_transferencia.py
---------------------
Lê IMAGENS da área de transferência (Ctrl+V) e captura a tela, sem depender do Tk (testável).

No Windows, `ImageGrab.grabclipboard()` devolve uma imagem (print, "Copiar imagem" do navegador,
Ferramenta de Captura) ou uma lista de arquivos (copiados no Explorer). Em outros sistemas pode
não estar disponível: nesse caso devolve vazio, sem erro.
"""

import logging
import os

from anotacoes.nucleo.anexos import EXTENSOES

log = logging.getLogger(__name__)


def ler_imagens() -> list:
    """Imagens do Pillow e/ou caminhos de arquivos de imagem que estão na área de transferência.
    Lista vazia se não houver imagem (ex.: só texto) ou se o sistema não permitir a leitura."""
    try:
        from PIL import ImageGrab
        conteudo = ImageGrab.grabclipboard()
    except Exception:
        log.debug("Área de transferência indisponível para imagens", exc_info=True)
        return []
    if conteudo is None:
        return []
    if isinstance(conteudo, (list, tuple)):
        return [c for c in map(str, conteudo)
                if c.lower().endswith(EXTENSOES) and os.path.isfile(c)]
    return [conteudo]


def capturar_tela():
    """Imagem do Pillow com a tela inteira (monitor principal). Levanta RuntimeError se o sistema
    não permitir a captura."""
    try:
        from PIL import ImageGrab
        return ImageGrab.grab().convert("RGB")
    except Exception as exc:
        raise RuntimeError(f"Não foi possível capturar a tela neste computador: {exc}") from exc
