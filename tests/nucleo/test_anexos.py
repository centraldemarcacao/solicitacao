"""Imagens anexadas (nucleo/anexos.py e nucleo/area_transferencia.py)."""

import io
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from PIL import Image

from anotacoes.nucleo import anexos as na
from anotacoes.nucleo import area_transferencia as at
from anotacoes.nucleo.database import Database, STATUS_ATENDIDA


def png_bytes(tamanho=(40, 30), cor=(200, 30, 30), modo="RGB"):
    saida = io.BytesIO()
    Image.new(modo, tamanho, cor).save(saida, "PNG")
    return saida.getvalue()


def foto_ruidosa(tamanho=(400, 300)):
    """Imagem com ruído: comprime melhor em JPEG do que em PNG (como uma foto)."""
    img = Image.effect_noise(tamanho, 60).convert("RGB")
    return img


class TestPrepararImagem(unittest.TestCase):
    def test_png_simples_de_bytes(self):
        img = na.preparar_imagem(png_bytes(), "print.png")
        self.assertEqual((img.largura, img.altura, img.nome), (40, 30, "print.png"))
        self.assertIn(img.formato, ("PNG", "JPEG"))
        self.assertGreater(img.tamanho, 0)

    def test_imagem_grande_e_reduzida(self):
        img = na.preparar_imagem(Image.new("RGB", (4000, 2000), (10, 120, 200)))
        self.assertEqual(max(img.largura, img.altura), na.MAX_LADO)
        self.assertEqual(img.largura / img.altura, 2)

    def test_transparencia_vira_png(self):
        img = na.preparar_imagem(Image.new("RGBA", (20, 20), (0, 0, 0, 0)))
        self.assertEqual(img.formato, "PNG")

    def test_foto_vira_jpeg(self):
        img = na.preparar_imagem(foto_ruidosa())
        self.assertEqual(img.formato, "JPEG")

    def test_metadados_exif_sao_descartados(self):
        original = Image.new("RGB", (30, 30), (1, 2, 3))
        exif = Image.Exif()
        exif[0x010F] = "FabricanteSecreto"
        exif[0x0132] = "2026:01:01 10:00:00"
        saida = io.BytesIO()
        original.save(saida, "JPEG", exif=exif)
        self.assertIn(b"FabricanteSecreto", saida.getvalue())
        img = na.preparar_imagem(saida.getvalue())
        self.assertNotIn(b"FabricanteSecreto", img.dados)
        self.assertEqual(len(na.abrir_para_exibir(img.dados).getexif()), 0)

    def test_rotacao_do_celular_e_aplicada(self):
        original = Image.new("RGB", (60, 20), (9, 9, 9))
        exif = Image.Exif()
        exif[0x0112] = 6                                    # girar 90°
        saida = io.BytesIO()
        original.save(saida, "JPEG", exif=exif)
        img = na.preparar_imagem(saida.getvalue())
        self.assertEqual((img.largura, img.altura), (20, 60))

    def test_arquivo_por_caminho_e_nome_seguro(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "foto.png")
            with open(caminho, "wb") as f:
                f.write(png_bytes())
            self.assertEqual(na.preparar_imagem(caminho).nome, "foto.png")
        self.assertEqual(na.nome_seguro("..\\..\\x\\y.png"), "y.png")
        self.assertEqual(na.nome_seguro(""), "imagem")
        self.assertEqual(len(na.nome_seguro("a" * 500)), na.MAX_NOME)

    def test_arquivo_invalido_e_recusado(self):
        with self.assertRaises(ValueError):
            na.preparar_imagem(b"isto nao e uma imagem", "doc.png")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "x.png")
            with open(caminho, "wb") as f:
                f.write(b"MZ\x90\x00 programa")
            with self.assertRaises(ValueError):
                na.preparar_imagem(caminho)

    def test_arquivo_grande_demais_e_recusado(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "x.png")
            with open(caminho, "wb") as f:
                f.write(b"0")
            with mock.patch.object(na, "MAX_ARQUIVO_BYTES", 0):
                with self.assertRaises(ValueError):
                    na.preparar_imagem(caminho)

    def test_miniatura_cabe_no_lado(self):
        img = na.preparar_imagem(Image.new("RGB", (800, 400)))
        mini = na.miniatura(img.dados, 96)
        self.assertEqual(max(mini.size), 96)

    def test_formatar_tamanho(self):
        self.assertEqual(na.formatar_tamanho(500), "500 B")
        self.assertEqual(na.formatar_tamanho(2048), "2 KB")
        self.assertEqual(na.formatar_tamanho(3 * 1024 * 1024), "3.0 MB")


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.tmp.name, "t.db")
        self.db = Database(self.caminho)

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def imagem(nome="a.png"):
        return na.preparar_imagem(png_bytes(), nome)

    def linhas_anexos(self, caminho=None):
        conn = sqlite3.connect(caminho or self.caminho)
        try:
            return conn.execute("SELECT origem, origem_id FROM anexos").fetchall()
        finally:
            conn.close()


class TestBanco(BaseBanco):
    def test_adicionar_listar_obter_excluir(self):
        rid = self.db.inserir("Ana", "1", "x")
        a1 = self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem("um.png"))
        a2 = self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem("dois.png"))
        lista = self.db.listar_anexos(na.ORIGEM_SOLICITACAO, rid)
        self.assertEqual([l[0] for l in lista], [a1, a2])
        self.assertEqual([l[1] for l in lista], ["um.png", "dois.png"])
        self.assertEqual(self.db.contar_anexos(na.ORIGEM_SOLICITACAO, rid), 2)
        nome, formato, dados = self.db.obter_anexo(a1)
        self.assertEqual(nome, "um.png")
        self.assertEqual(na.abrir_para_exibir(dados).size, (40, 30))
        self.assertTrue(self.db.excluir_anexo(a1))
        self.assertFalse(self.db.excluir_anexo(a1))
        self.assertIsNone(self.db.obter_anexo(a1))
        self.assertEqual(self.db.contar_anexos(na.ORIGEM_SOLICITACAO, rid), 1)

    def test_limite_por_item_e_origem_invalida(self):
        rid = self.db.inserir("Ana", "1", "x")
        for _ in range(na.MAX_ANEXOS):
            self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        with self.assertRaises(ValueError):
            self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        with self.assertRaises(ValueError):
            self.db.adicionar_anexo("outra", rid, self.imagem())
        with self.assertRaises(ValueError):
            self.db.listar_anexos(na.ORIGEM_CONTATO, "abc")

    def test_imagens_de_origens_diferentes_nao_se_misturam(self):
        rid = self.db.inserir("Ana", "1", "x")
        cid = self.db.criar_contato("Ana", "", "1")
        self.assertEqual(rid, cid)                       # mesmo número, origens diferentes
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        self.assertEqual(self.db.contar_anexos(na.ORIGEM_CONTATO, cid), 0)

    def test_apagar_definitivamente_a_solicitacao_apaga_as_imagens(self):
        rid = self.db.inserir("Ana", "1", "x")
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        self.db.excluir(rid)                              # lixeira: ainda pode restaurar
        self.assertEqual(self.db.contar_anexos(na.ORIGEM_SOLICITACAO, rid), 1)
        self.db.apagar_definitivamente([rid])
        self.assertEqual(self.linhas_anexos(), [])

    def test_excluir_paciente_do_caderno_apaga_as_imagens(self):
        cid = self.db.criar_contato("Ana", "", "1")
        outro = self.db.criar_contato("Bia", "", "2")
        self.db.adicionar_anexo(na.ORIGEM_CONTATO, cid, self.imagem())
        self.db.adicionar_anexo(na.ORIGEM_CONTATO, outro, self.imagem())
        self.db.excluir_contato(cid)
        self.assertEqual(self.linhas_anexos(), [(na.ORIGEM_CONTATO, outro)])

    def test_imagens_permanecem_ao_reabrir_o_banco(self):
        rid = self.db.inserir("Ana", "1", "x")
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        self.assertEqual(Database(self.caminho).contar_anexos(na.ORIGEM_SOLICITACAO, rid), 1)

    def test_banco_antigo_sem_a_tabela_ganha_a_tabela(self):
        antigo = os.path.join(self.tmp.name, "antigo.db")
        conn = sqlite3.connect(antigo)
        conn.execute("CREATE TABLE solicitacoes (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "data_hora TEXT NOT NULL, nome_paciente TEXT NOT NULL, contato TEXT, "
                     "descricao TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pendente')")
        conn.commit(); conn.close()
        db = Database(antigo)
        self.assertEqual(db.contar_anexos(na.ORIGEM_SOLICITACAO, 1), 0)


class TestLgpd(BaseBanco):
    def test_atender_apaga_as_imagens_da_solicitacao(self):
        rid = self.db.inserir("Maria Souza", "(85) 99999-1111", "pedido")
        outro = self.db.inserir("José", "1", "y")
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, outro, self.imagem())
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(self.linhas_anexos(), [(na.ORIGEM_SOLICITACAO, outro)])

    def test_atender_em_lote_apaga_as_imagens(self):
        ids = [self.db.inserir(f"P{i}", "1", "x") for i in range(3)]
        for i in ids:
            self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, i, self.imagem())
        self.db.atualizar_status_varios(ids, STATUS_ATENDIDA)
        self.assertEqual(self.linhas_anexos(), [])

    def test_rede_de_seguranca_do_banco_tambem_apaga(self):
        rid = self.db.inserir("Maria Souza", "1", "x")
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        conn = sqlite3.connect(self.caminho)                 # status vindo de fora do programa
        conn.execute("UPDATE solicitacoes SET status = 'Atendida' WHERE id = ?", (rid,))
        conn.commit(); conn.close()
        self.assertEqual(self.linhas_anexos(), [])

    def test_ao_abrir_apaga_imagens_de_atendidas_antigas(self):
        rid = self.db.inserir("Maria Souza", "1", "x")
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        conn = sqlite3.connect(self.caminho)
        conn.execute("DROP TRIGGER trg_lgpd_atendida")
        conn.execute("UPDATE solicitacoes SET status = 'Atendida'")
        conn.commit(); conn.close()
        self.assertEqual(len(self.linhas_anexos()), 1)
        Database(self.caminho)
        self.assertEqual(self.linhas_anexos(), [])

    def test_gatilho_de_banco_antigo_e_atualizado(self):
        """Bancos da v3.4 têm o gatilho SEM a limpeza de imagens: ao abrir, ele é recriado."""
        conn = sqlite3.connect(self.caminho)
        conn.execute("DROP TRIGGER trg_lgpd_atendida")
        conn.execute(
            "CREATE TRIGGER trg_lgpd_atendida AFTER UPDATE OF status ON solicitacoes "
            "WHEN NEW.status = 'Atendida' AND NEW.anonimizado_em IS NULL BEGIN "
            "UPDATE solicitacoes SET nome_paciente='x' WHERE id = NEW.id; END;")
        conn.commit(); conn.close()
        db = Database(self.caminho)
        rid = db.inserir("Ana", "1", "x")
        db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        conn = sqlite3.connect(self.caminho)
        conn.execute("UPDATE solicitacoes SET status='Atendida' WHERE id=?", (rid,))
        conn.commit(); conn.close()
        self.assertEqual(self.linhas_anexos(), [])

    def test_anonimizacao_desligada_mantem_as_imagens(self):
        db = Database(os.path.join(self.tmp.name, "livre.db"), anonimizar=False)
        rid = db.inserir("Ana", "1", "x")
        db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(db.contar_anexos(na.ORIGEM_SOLICITACAO, rid), 1)

    def test_ligar_a_anonimizacao_apaga_as_imagens_dos_atendidos(self):
        db = Database(os.path.join(self.tmp.name, "livre.db"), anonimizar=False)
        rid = db.inserir("Ana", "1", "x")
        db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        db.atualizar_status(rid, STATUS_ATENDIDA)
        db.definir_anonimizacao(True)
        self.assertEqual(db.contar_anexos(na.ORIGEM_SOLICITACAO, rid), 0)

    def test_imagens_do_caderno_de_contatos_nao_sao_anonimizadas(self):
        cid = self.db.criar_contato("Ana", "", "1")
        self.db.adicionar_anexo(na.ORIGEM_CONTATO, cid, self.imagem())
        rid = self.db.inserir("Ana", "1", "x")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(self.db.contar_anexos(na.ORIGEM_CONTATO, cid), 1)

    def test_backup_antigo_perde_as_imagens_do_atendido(self):
        rid = self.db.inserir("Maria Souza", "1", "x")
        self.db.adicionar_anexo(na.ORIGEM_SOLICITACAO, rid, self.imagem())
        copia = self.db.fazer_backup()                    # cópia com a solicitação ainda pendente
        self.assertEqual(len(self.linhas_anexos(copia)), 1)
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.db.sanitizar_backups()
        self.assertEqual(self.linhas_anexos(copia), [])

    def test_backup_de_versao_sem_anexos_nao_quebra_a_limpeza(self):
        rid = self.db.inserir("Maria Souza", "1", "x")
        copia = self.db.fazer_backup()
        conn = sqlite3.connect(copia)
        conn.executescript("DROP TRIGGER IF EXISTS trg_anexos_solicitacao_apagada;"
                           "DROP TRIGGER IF EXISTS trg_anexos_contato_apagado;"
                           "DROP TRIGGER IF EXISTS trg_lgpd_atendida;"
                           "DROP TRIGGER IF EXISTS trg_lgpd_atendida_nova;"
                           "DROP TABLE anexos;")
        conn.commit(); conn.close()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.db.sanitizar_backups()                       # não pode levantar erro


class TestAreaDeTransferencia(unittest.TestCase):
    def test_imagem_na_area(self):
        img = Image.new("RGB", (5, 5))
        with mock.patch("PIL.ImageGrab.grabclipboard", return_value=img):
            self.assertEqual(at.ler_imagens(), [img])

    def test_lista_de_arquivos_filtra_so_imagens_existentes(self):
        with tempfile.TemporaryDirectory() as pasta:
            boa, texto = os.path.join(pasta, "a.PNG"), os.path.join(pasta, "b.txt")
            for c in (boa, texto):
                open(c, "wb").close()
            fantasma = os.path.join(pasta, "c.png")
            with mock.patch("PIL.ImageGrab.grabclipboard", return_value=[boa, texto, fantasma]):
                self.assertEqual(at.ler_imagens(), [boa])

    def test_sem_imagem_ou_sem_suporte_devolve_vazio(self):
        with mock.patch("PIL.ImageGrab.grabclipboard", return_value=None):
            self.assertEqual(at.ler_imagens(), [])
        with mock.patch("PIL.ImageGrab.grabclipboard", side_effect=NotImplementedError):
            self.assertEqual(at.ler_imagens(), [])

    def test_captura_de_tela_falha_com_mensagem(self):
        with mock.patch("PIL.ImageGrab.grab", side_effect=OSError("sem tela")):
            with self.assertRaises(RuntimeError):
                at.capturar_tela()
        with mock.patch("PIL.ImageGrab.grab", return_value=Image.new("RGBA", (4, 4))):
            self.assertEqual(at.capturar_tela().mode, "RGB")


if __name__ == "__main__":
    unittest.main()
