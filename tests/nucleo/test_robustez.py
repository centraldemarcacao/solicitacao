"""Robustez: arquivos de preferências estranhos, imagens gigantes, itens apagados e o autoteste."""

import io
import json
import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from anotacoes import theme as T
from anotacoes.nucleo import anexos as na
from anotacoes.nucleo import autoteste
from anotacoes.nucleo.database import Database
from anotacoes.nucleo.preferencias import Preferencias


def salvar(img, formato, **opcoes):
    saida = io.BytesIO()
    img.save(saida, formato, **opcoes)
    return saida.getvalue()


class TestPreferenciasEstranhas(unittest.TestCase):
    def test_tema_com_tipo_errado_cai_no_claro(self):
        for valor in ([1], {"a": 1}, [], None, 5, "inexistente"):
            self.assertEqual(T.aplicar_tema(valor), "claro", valor)
        self.assertEqual(T.aplicar_tema("escuro"), "escuro")
        T.aplicar_tema("claro")

    def test_nenhuma_propriedade_quebra_com_valor_errado(self):
        chaves = ["tema", "janela", "ordem", "filtro_status", "filtro_periodo", "alertas_pausa",
                  "horarios_pausa", "nomes_pausa", "prazos_retorno", "modelos_descricao",
                  "lgpd_modo_descricao", "lgpd_anonimizar", "primeiro_uso_concluido"]
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "p.json")
            for valor in (None, 5, "x", [1], {"a": 1}, True, [], {}, [[1]], ["", " "], 1.5):
                with open(caminho, "w", encoding="utf-8") as arq:
                    json.dump({c: valor for c in chaves}, arq)
                prefs = Preferencias(caminho)
                for nome in ("alertas_pausa", "horarios_pausa", "nomes_pausa", "prazos_retorno",
                             "modelos_descricao", "lgpd_modo_descricao", "lgpd_anonimizar",
                             "primeiro_uso_concluido"):
                    getattr(prefs, nome)
                T.aplicar_tema(prefs.get("tema", "claro"))
        T.aplicar_tema("claro")


class TestImagensGigantes(unittest.TestCase):
    def test_png_de_milhoes_de_pixels_e_recusado_antes_de_decodificar(self):
        bomba = salvar(Image.new("1", (9000, 9000)), "PNG")      # ~10 KB, 81 milhões de pixels
        self.assertLess(len(bomba), 50_000)
        with self.assertRaises(ValueError) as erro:
            na.preparar_imagem(bomba, "bomba.png")
        self.assertIn("resolução alta demais", str(erro.exception))

    def test_foto_jpeg_de_celular_grande_entra_reduzida(self):
        foto = salvar(Image.new("RGB", (12000, 9000), (120, 80, 40)), "JPEG", quality=50)
        img = na.preparar_imagem(foto, "foto.jpg")
        self.assertEqual(max(img.largura, img.altura), na.MAX_LADO)
        self.assertEqual(round(img.largura / img.altura, 2), round(12000 / 9000, 2))

    def test_modos_de_cor_incomuns(self):
        for modo in ("1", "L", "LA", "P", "CMYK", "I", "F", "I;16", "YCbCr"):
            try:
                dados = salvar(Image.new(modo, (30, 20)), "TIFF")
                Image.open(io.BytesIO(dados)).load()     # versões do Pillow diferem em alguns modos
            except (OSError, ValueError):
                continue
            img = na.preparar_imagem(dados, f"{modo}.tif")
            self.assertEqual((img.largura, img.altura), (30, 20), modo)


class TestItemInexistente(unittest.TestCase):
    def test_nao_anexa_imagem_a_item_apagado_ou_inexistente(self):
        with tempfile.TemporaryDirectory() as pasta:
            db = Database(os.path.join(pasta, "t.db"))
            img = na.preparar_imagem(salvar(Image.new("RGB", (9, 9)), "PNG"), "a.png")
            with self.assertRaises(ValueError):
                db.adicionar_anexo(na.ORIGEM_SOLICITACAO, 999, img)
            with self.assertRaises(ValueError):
                db.adicionar_anexo(na.ORIGEM_CONTATO, 999, img)
            self.assertEqual(db._consultar("SELECT COUNT(*) FROM anexos")[0][0], 0)


class TestAutoteste(unittest.TestCase):
    def test_modulos_e_banco_obrigatorios_passam(self):
        resultado = autoteste.executar()
        obrigatorios = [(n, d) for n, obrig, ok, d in resultado if obrig and not ok]
        self.assertEqual(obrigatorios, [])
        self.assertTrue(any(n == "banco de dados" and ok for n, _o, ok, _d in resultado))

    def test_main_grava_relatorio_e_devolve_codigo(self):
        with tempfile.TemporaryDirectory() as pasta:
            relatorio = os.path.join(pasta, "r.txt")
            with mock.patch.object(autoteste, "nome_do_relatorio", return_value=relatorio):
                self.assertEqual(autoteste.main(), 0)
            with open(relatorio, encoding="utf-8") as arq:
                self.assertIn("RESULTADO: OK", arq.read())

    def test_modulo_obrigatorio_faltando_falha(self):
        with tempfile.TemporaryDirectory() as pasta:
            relatorio = os.path.join(pasta, "r.txt")
            falso = (("modulo_que_nao_existe_xyz", True),)
            with mock.patch.object(autoteste, "nome_do_relatorio", return_value=relatorio), \
                    mock.patch.object(autoteste, "MODULOS", falso):
                self.assertEqual(autoteste.main(), 1)
            with open(relatorio, encoding="utf-8") as arq:
                self.assertIn("RESULTADO: FALHOU", arq.read())


if __name__ == "__main__":
    unittest.main()
