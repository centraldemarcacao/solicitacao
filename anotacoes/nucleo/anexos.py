"""
anexos.py
---------
IMAGENS ANEXADAS a uma solicitação ou a um paciente do caderno de contatos ativos
(foto de documento, print de conversa de WhatsApp, captura de tela...).

Cada imagem é reduzida e regravada (PNG ou JPEG) antes de entrar no banco: isso limita o tamanho do
arquivo e REMOVE os metadados (EXIF, GPS, nome da câmera). Os dados ficam só neste computador, dentro
do mesmo banco, e portanto entram nos backups.

LGPD: a imagem pode mostrar dados do paciente. Por isso, quando uma solicitação é anonimizada
(marcada como "Atendida"), as imagens dela são APAGADAS junto, também dos backups. As imagens do
caderno de contatos seguem a regra do caderno (sem anonimização) e saem junto com o paciente.
"""

import io
import os
from typing import Optional

ORIGEM_SOLICITACAO = "solicitacao"
ORIGEM_CONTATO = "contato"
ORIGENS = (ORIGEM_SOLICITACAO, ORIGEM_CONTATO)

MAX_ANEXOS = 10                     # imagens por item
MAX_LADO = 1600                     # maior lado, em pixels, depois de reduzir
MAX_ARQUIVO_BYTES = 25 * 1024 * 1024  # arquivo de origem (antes de reduzir)
MAX_PIXELS = 60_000_000             # PNG/BMP/etc. acima disso são recusadas ("bomba" de descompressão)
MAX_PIXELS_JPEG = 300_000_000       # fotos de celular de 200 MP entram: o JPEG é lido já reduzido
MAX_NOME = 120
QUALIDADE_JPEG = 85
EXTENSOES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")

ANEXOS_SQL = """
CREATE TABLE IF NOT EXISTS anexos (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    origem    TEXT    NOT NULL CHECK (origem IN ('solicitacao', 'contato')),
    origem_id INTEGER NOT NULL,
    nome      TEXT    NOT NULL DEFAULT '',
    criado_em TEXT    NOT NULL,
    formato   TEXT    NOT NULL CHECK (formato IN ('PNG', 'JPEG')),
    largura   INTEGER NOT NULL,
    altura    INTEGER NOT NULL,
    dados     BLOB    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_anexos_origem ON anexos (origem, origem_id);

-- Apagar o item apaga as imagens dele (qualquer caminho: lixeira, exclusão definitiva, paciente).
DROP TRIGGER IF EXISTS trg_anexos_solicitacao_apagada;
CREATE TRIGGER trg_anexos_solicitacao_apagada
AFTER DELETE ON solicitacoes
BEGIN
    DELETE FROM anexos WHERE origem = 'solicitacao' AND origem_id = OLD.id;
END;

DROP TRIGGER IF EXISTS trg_anexos_contato_apagado;
CREATE TRIGGER trg_anexos_contato_apagado
AFTER DELETE ON contatos_pacientes
BEGIN
    DELETE FROM anexos WHERE origem = 'contato' AND origem_id = OLD.id;
END;
"""


class Imagem:
    """Resultado de `preparar_imagem`: bytes prontos para gravar + metadados."""
    __slots__ = ("nome", "formato", "largura", "altura", "dados")

    def __init__(self, nome: str, formato: str, largura: int, altura: int, dados: bytes):
        self.nome, self.formato = nome, formato
        self.largura, self.altura, self.dados = largura, altura, dados

    @property
    def tamanho(self) -> int:
        return len(self.dados)


def _pil():
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS_JPEG
    return Image


def _limitar_tamanho(img, nome: str) -> None:
    """Recusa imagens gigantes ANTES de decodificar (evita travar/estourar a memória). JPEG grande
    (foto de celular) é decodificado já reduzido ("draft"), então só o resultado conta."""
    if getattr(img, "format", None) == "JPEG" and hasattr(img, "draft"):
        img.draft("RGB", (MAX_LADO, MAX_LADO))
    if img.width * img.height > MAX_PIXELS:
        raise ValueError(f"“{nome_seguro(nome)}” tem resolução alta demais "
                         f"({img.width} × {img.height} px).")


def nome_seguro(nome: str, padrao: str = "imagem") -> str:
    """Só o nome do arquivo (sem pastas), sem caracteres de controle, com tamanho limitado."""
    base = os.path.basename(str(nome or "").replace("\\", "/")).strip()
    base = "".join(c for c in base if c.isprintable())
    return (base or padrao)[:MAX_NOME]


def preparar_imagem(origem, nome: str = "") -> Imagem:
    """Converte um caminho de arquivo, `bytes` ou imagem do Pillow em `Imagem` pronta para o banco.

    Reduz para no máximo MAX_LADO px, corrige a rotação do celular, descarta os metadados e usa PNG
    (com transparência ou poucas cores: prints, telas) ou JPEG (fotos). Levanta ValueError com
    mensagem em português se o arquivo não for uma imagem válida ou for grande demais."""
    Image = _pil()
    from PIL import ImageOps

    try:
        if isinstance(origem, (str, os.PathLike)):
            caminho = os.fspath(origem)
            nome = nome or os.path.basename(caminho)
            if os.path.getsize(caminho) > MAX_ARQUIVO_BYTES:
                raise ValueError(
                    f"“{nome_seguro(nome)}” é grande demais (máximo "
                    f"{MAX_ARQUIVO_BYTES // (1024 * 1024)} MB).")
            with open(caminho, "rb") as arq:
                bruto = arq.read()
            img = Image.open(io.BytesIO(bruto))
        elif isinstance(origem, (bytes, bytearray)):
            if len(origem) > MAX_ARQUIVO_BYTES:
                raise ValueError("A imagem é grande demais.")
            img = Image.open(io.BytesIO(bytes(origem)))
        else:                                   # imagem do Pillow (colar / capturar)
            img = origem
        _limitar_tamanho(img, nome)
        img.load()
    except ValueError:
        raise
    except (OSError, Image.DecompressionBombError, Image.UnidentifiedImageError) as exc:
        raise ValueError(f"“{nome_seguro(nome)}” não é uma imagem válida.") from exc

    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    if getattr(img, "is_animated", False):
        img.seek(0)                             # GIF/WEBP animado: só o primeiro quadro
    if max(img.size) > MAX_LADO:
        img = img.copy()
        img.thumbnail((MAX_LADO, MAX_LADO), Image.LANCZOS)
    largura, altura = img.size
    if largura < 1 or altura < 1:
        raise ValueError("A imagem está vazia.")

    tem_alfa = img.mode in ("RGBA", "LA") or "transparency" in img.info
    saida = io.BytesIO()
    if tem_alfa:
        img.convert("RGBA").save(saida, "PNG", optimize=True)
        formato = "PNG"
    else:
        rgb = img.convert("RGB")
        png = io.BytesIO()
        rgb.save(png, "PNG", optimize=True)
        jpg = io.BytesIO()
        rgb.save(jpg, "JPEG", quality=QUALIDADE_JPEG, optimize=True)
        # Prints/telas ficam menores e nítidos em PNG; fotos, em JPEG.
        usar_png = png.tell() <= jpg.tell() * 1.2
        saida, formato = (png, "PNG") if usar_png else (jpg, "JPEG")
    if not nome:
        nome = "imagem"
    return Imagem(nome_seguro(nome), formato, largura, altura, saida.getvalue())


def abrir_para_exibir(dados: bytes):
    """Imagem do Pillow a partir dos bytes gravados (para miniatura e visualização)."""
    Image = _pil()
    img = Image.open(io.BytesIO(dados))
    img.load()
    return img


def miniatura(dados: bytes, lado: int = 96):
    """Imagem do Pillow reduzida para caber em `lado` x `lado` (mantém a proporção)."""
    Image = _pil()
    img = abrir_para_exibir(dados).convert("RGBA")
    img.thumbnail((lado, lado), Image.LANCZOS)
    return img


def formatar_tamanho(qtd: int) -> str:
    if qtd < 1024:
        return f"{qtd} B"
    if qtd < 1024 * 1024:
        return f"{qtd / 1024:.0f} KB"
    return f"{qtd / (1024 * 1024):.1f} MB"


class AnexosMixin:
    """Métodos de `Database` para as imagens anexadas (usa `_conectar`, `_consultar`)."""

    @staticmethod
    def _validar_origem(origem: str, origem_id) -> tuple:
        if origem not in ORIGENS:
            raise ValueError("Origem de anexo inválida.")
        try:
            return origem, int(origem_id)
        except (TypeError, ValueError):
            raise ValueError("Item inválido para anexar a imagem.") from None

    def contar_anexos(self, origem: str, origem_id: int) -> int:
        origem, origem_id = self._validar_origem(origem, origem_id)
        return int(self._consultar(
            "SELECT COUNT(*) FROM anexos WHERE origem = ? AND origem_id = ?",
            (origem, origem_id))[0][0])

    def adicionar_anexo(self, origem: str, origem_id: int, imagem: Imagem) -> int:
        """Grava a imagem. Levanta ValueError se o item já tem MAX_ANEXOS imagens."""
        from anotacoes.nucleo.database import agora
        origem, origem_id = self._validar_origem(origem, origem_id)
        tabela = "solicitacoes" if origem == ORIGEM_SOLICITACAO else "contatos_pacientes"
        conn = self._conectar()
        try:
            if not conn.execute(f"SELECT 1 FROM {tabela} WHERE id = ?", (origem_id,)).fetchone():
                raise ValueError("O item não existe mais (foi excluído): a imagem não foi anexada.")
            total = conn.execute(
                "SELECT COUNT(*) FROM anexos WHERE origem = ? AND origem_id = ?",
                (origem, origem_id)).fetchone()[0]
            if total >= MAX_ANEXOS:
                raise ValueError(f"Limite de {MAX_ANEXOS} imagens por item.")
            cur = conn.execute(
                "INSERT INTO anexos (origem, origem_id, nome, criado_em, formato, largura, "
                "altura, dados) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (origem, origem_id, imagem.nome, agora(), imagem.formato, imagem.largura,
                 imagem.altura, sqlite3_blob(imagem.dados)))
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def listar_anexos(self, origem: str, origem_id: int) -> list:
        """[(id, nome, criado_em, formato, largura, altura, tamanho)] do mais antigo ao mais novo
        (sem carregar os bytes das imagens)."""
        origem, origem_id = self._validar_origem(origem, origem_id)
        return self._consultar(
            "SELECT id, nome, criado_em, formato, largura, altura, LENGTH(dados) FROM anexos "
            "WHERE origem = ? AND origem_id = ? ORDER BY id", (origem, origem_id))

    def obter_anexo(self, anexo_id: int) -> Optional[tuple]:
        """(nome, formato, dados) ou None."""
        linhas = self._consultar(
            "SELECT nome, formato, dados FROM anexos WHERE id = ?", (int(anexo_id),))
        return (linhas[0][0], linhas[0][1], bytes(linhas[0][2])) if linhas else None

    def excluir_anexo(self, anexo_id: int) -> bool:
        conn = self._conectar()
        try:
            cur = conn.execute("DELETE FROM anexos WHERE id = ?", (int(anexo_id),))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def sqlite3_blob(dados: bytes):
    import sqlite3
    return sqlite3.Binary(dados)
