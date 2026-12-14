"""Caderno de contatos ativos (nucleo/contatos.py): pacientes e histórico de ligações/WhatsApp."""

import os
import sqlite3
import tempfile
import unittest

from anotacoes.nucleo import contatos as nc
from anotacoes.nucleo.database import Database, STATUS_ATENDIDA
from anotacoes.nucleo.util import formatar_cpf, mascarar_cpf


class BaseContatos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.tmp.name, "t.db")
        self.db = Database(self.caminho)

    def tearDown(self):
        self.tmp.cleanup()


class TestPacientes(BaseContatos):
    def test_criar_formata_e_busca(self):
        cid = self.db.criar_contato("Maria A. Souza", "52998224725", "85999998888", "tarde")
        c = self.db.obter_contato(cid)
        self.assertEqual((c[2], c[3], c[4], c[5]),
                         ("Maria A. Souza", "529.982.247-25", "(85) 99999-8888", "tarde"))
        self.db.criar_contato("José Lima", "", "(85) 98888-2222")
        self.assertEqual(len(self.db.listar_contatos()), 2)
        self.assertEqual([r[1] for r in self.db.listar_contatos("jose")], ["José Lima"])        # sem acento
        self.assertEqual([r[1] for r in self.db.listar_contatos("5299")], ["Maria A. Souza"])   # CPF
        self.assertEqual([r[1] for r in self.db.listar_contatos("99999")], ["Maria A. Souza"])  # telefone
        self.assertEqual(self.db.listar_contatos("100%"), [])                                   # % é texto

    def test_validacao(self):
        with self.assertRaises(ValueError):
            self.db.criar_contato("", "", "", "só observação")          # ao menos um identificador
        with self.assertRaises(ValueError):
            self.db.criar_contato("A" * (nc.MAX_NOME_CONTATO + 1), "", "")
        self.assertTrue(self.db.criar_contato("", "", "(85) 3333-4444"))  # só o telefone basta

    def test_convenio_e_tipo_de_consulta(self):
        cid = self.db.criar_contato("Ana", "", "1", "", "  Unimed   Fortaleza ", "Tratamento")
        c = self.db.obter_contato(cid)
        self.assertEqual(c[6:], ("Unimed Fortaleza", "Tratamento"))
        self.assertEqual(self.db.listar_contatos()[0][7:], ("Unimed Fortaleza", "Tratamento"))
        self.assertEqual([r[1] for r in self.db.listar_contatos("unimed")], ["Ana"])   # busca por convênio
        self.assertEqual(self.db.listar_contatos("sus"), [])
        self.assertTrue(self.db.atualizar_contato(cid, "Ana", "", "1", "", "SUS", ""))
        self.assertEqual(self.db.obter_contato(cid)[6:], ("SUS", ""))
        self.assertEqual(self.db.obter_contato(self.db.criar_contato("Bia", "", "2"))[6:], ("", ""))
        for tipo in nc.TIPOS_CONSULTA:
            self.assertTrue(self.db.criar_contato("T", "", "3", "", "", tipo))
        with self.assertRaises(ValueError):
            self.db.criar_contato("X", "", "1", "", "", "Retorno")
        with self.assertRaises(ValueError):
            self.db.criar_contato("X", "", "1", "", "C" * (nc.MAX_CONVENIO + 1))

    def test_banco_antigo_ganha_as_colunas(self):
        caminho = os.path.join(self.tmp.name, "antigo.db")
        conn = sqlite3.connect(caminho)
        conn.executescript("CREATE TABLE contatos_pacientes (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                           "criado_em TEXT NOT NULL, nome TEXT NOT NULL DEFAULT '', cpf TEXT NOT NULL "
                           "DEFAULT '', telefone TEXT NOT NULL DEFAULT '', observacao TEXT NOT NULL DEFAULT '');"
                           "INSERT INTO contatos_pacientes (criado_em, nome) VALUES ('2026-01-01 10:00:00', 'Velho');")
        conn.commit(); conn.close()
        db = Database(caminho)
        self.assertEqual(db.obter_contato(1)[2:], ("Velho", "", "", "", "", ""))

    def test_atualizar_e_excluir(self):
        cid = self.db.criar_contato("Ana", "", "1")
        self.assertTrue(self.db.atualizar_contato(cid, "Ana Lima", "", "2", "nova"))
        self.assertEqual(self.db.obter_contato(cid)[2], "Ana Lima")
        self.db.registrar_interacao(cid, nc.TIPO_LIGACAO, "x")
        self.assertTrue(self.db.excluir_contato(cid))
        self.assertIsNone(self.db.obter_contato(cid))
        self.assertEqual(self.db.listar_interacoes(cid), [])          # histórico some junto
        self.assertFalse(self.db.excluir_contato(cid))


class TestHistorico(BaseContatos):
    def test_registrar_ordenar_editar_apagar(self):
        cid = self.db.criar_contato("Ana", "", "1")
        a = self.db.registrar_interacao(cid, "Ligação", "não atendeu", "2026-12-01 10:00:00")
        b = self.db.registrar_interacao(cid, "WhatsApp", "respondeu", "2026-12-03 09:00:00")
        self.assertEqual([h[0] for h in self.db.listar_interacoes(cid)], [b, a])   # mais recente primeiro
        lista = self.db.listar_contatos()[0]
        self.assertEqual((lista[5], lista[6]), ("2026-12-03 09:00:00", 2))
        self.assertTrue(self.db.atualizar_interacao(a, "WhatsApp", "editado", "2026-12-02 08:00:00"))
        self.assertEqual(self.db.obter_interacao(a)[2:4], ("WhatsApp", "editado"))
        self.assertTrue(self.db.excluir_interacao(a))
        self.assertEqual(len(self.db.listar_interacoes(cid)), 1)

    def test_validacoes(self):
        cid = self.db.criar_contato("Ana", "", "1")
        with self.assertRaises(ValueError):
            self.db.registrar_interacao(cid, "Telegrama", "x")
        with self.assertRaises(ValueError):
            self.db.registrar_interacao(cid, "Ligação", "x", "ontem")
        with self.assertRaises(ValueError):
            self.db.registrar_interacao(9999, "Ligação", "x")             # paciente inexistente
        rid = self.db.registrar_interacao(cid, "Ligação", "")              # observação é opcional
        self.assertEqual(self.db.obter_interacao(rid)[3], "")


class TestSemAnonimizacao(BaseContatos):
    def test_anonimizar_solicitacoes_nao_toca_no_caderno(self):
        cid = self.db.criar_contato("Maria", "52998224725", "85999998888", "obs")
        self.db.registrar_interacao(cid, "Ligação", "falou com Maria, CPF 529.982.247-25")
        rid = self.db.inserir("Maria", "85999998888", "pedido")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(self.db.obter_contato(cid)[2:4], ("Maria", "529.982.247-25"))
        self.assertIn("529.982.247-25", self.db.listar_interacoes(cid)[0][3])
        db2 = Database(self.caminho)                                        # reabrir (invariante LGPD)
        self.assertEqual(db2.obter_contato(cid)[2], "Maria")

    def test_backup_inclui_o_caderno(self):
        cid = self.db.criar_contato("Maria", "", "85999998888")
        caminho = self.db.fazer_backup()
        conn = sqlite3.connect(caminho)
        try:
            self.assertEqual(conn.execute("SELECT nome FROM contatos_pacientes").fetchall(), [("Maria",)])
        finally:
            conn.close()
        self.assertTrue(cid)

    def test_banco_antigo_ganha_as_tabelas(self):
        conn = sqlite3.connect(self.caminho)
        conn.executescript("DROP TABLE contatos_historico; DROP TABLE contatos_pacientes;")
        conn.close()
        db = Database(self.caminho)
        self.assertTrue(db.criar_contato("Ana", "", "1"))


class TestCpf(unittest.TestCase):
    def test_formatar_e_mascarar(self):
        self.assertEqual(formatar_cpf("52998224725"), "529.982.247-25")
        self.assertEqual(formatar_cpf("529.982.247-25"), "529.982.247-25")
        self.assertEqual(formatar_cpf("abc"), "abc")
        self.assertEqual(mascarar_cpf("529.982.247-25"), "529.***.***-25")
        self.assertEqual(mascarar_cpf(""), "")


if __name__ == "__main__":
    unittest.main()
