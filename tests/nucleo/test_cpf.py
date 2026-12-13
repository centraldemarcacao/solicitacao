"""CPF opcional: validação, máscara, gravação, busca e anonimização."""

import os
import tempfile
import unittest

from anotacoes.nucleo.historico_campos import HistoricoDeCampos
from anotacoes.nucleo.cpf import cpf_valido, formatar_cpf, somente_digitos, validar_cpf
from anotacoes.nucleo.database import Database

CPF_OK = "52998224725"          # CPF válido de exemplo (dígitos verificadores corretos)


class TestFuncoesDeCpf(unittest.TestCase):
    def test_validacao(self):
        self.assertTrue(cpf_valido(CPF_OK))
        self.assertFalse(cpf_valido("52998224726"))        # dígito errado
        self.assertFalse(cpf_valido("11111111111"))        # repetidos
        self.assertFalse(cpf_valido("123"))

    def test_validar_cpf(self):
        self.assertIsNone(validar_cpf(None))
        self.assertIsNone(validar_cpf("  "))
        self.assertEqual(validar_cpf("529.982.247-25"), CPF_OK)
        with self.assertRaises(ValueError):
            validar_cpf("529.982.247")
        with self.assertRaises(ValueError):
            validar_cpf("529.982.247-26")

    def test_mascara_progressiva(self):
        self.assertEqual(formatar_cpf("5299"), "529.9")
        self.assertEqual(formatar_cpf("5299822"), "529.982.2")
        self.assertEqual(formatar_cpf(CPF_OK), "529.982.247-25")
        self.assertEqual(formatar_cpf("52998224725999"), "529.982.247-25")
        self.assertEqual(somente_digitos("529.982.247-25"), CPF_OK)


class TestCpfNoBanco(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.db = Database(os.path.join(self.pasta.name, "t.db"))

    def test_grava_opcional_e_valida(self):
        a = self.db.inserir("A", "", "x")
        b = self.db.inserir("B", "", "x", cpf="529.982.247-25")
        self.assertIsNone(self.db.obter_detalhado(a)["cpf"])
        self.assertEqual(self.db.obter_detalhado(b)["cpf"], CPF_OK)
        with self.assertRaises(ValueError):
            self.db.inserir("C", "", "x", cpf="123")

    def test_atualizar_mantem_troca_e_limpa(self):
        rid = self.db.inserir("A", "", "x", cpf=CPF_OK)
        self.db.atualizar(rid, "A", "", "y")
        self.assertEqual(self.db.obter_detalhado(rid)["cpf"], CPF_OK)
        self.db.atualizar(rid, "A", "", "y", cpf=None)
        self.assertIsNone(self.db.obter_detalhado(rid)["cpf"])

    def test_busca_por_cpf_com_ou_sem_pontuacao(self):
        rid = self.db.inserir("Fulano", "", "x", cpf=CPF_OK)
        self.db.inserir("Outro", "", "y")
        for termo in ("529.982.247-25", "52998224725", "982.247"):
            self.assertEqual([r[0] for r in self.db.listar(filtro=termo)], [rid], termo)

    def test_anonimizacao_apaga_o_cpf(self):
        rid = self.db.inserir("Fulano", "8499", "x", cpf=CPF_OK)
        self.db.atualizar_status(rid, "Atendida")
        d = self.db.obter_detalhado(rid)
        self.assertIsNone(d["cpf"])
        self.assertEqual(self.db.listar(filtro="52998224725"), [])
        bruto = self.db._consultar("SELECT cpf FROM solicitacoes WHERE id = ?", (rid,))
        self.assertEqual(bruto, [(None,)])

    def test_anonimizacao_em_lote_e_ao_ligar_o_modo(self):
        ids = [self.db.inserir(f"P{i}", "", "x", cpf=CPF_OK) for i in range(3)]
        self.db.atualizar_status_varios(ids[:2], "Atendida")
        self.assertEqual([self.db.obter_detalhado(i)["cpf"] for i in ids], [None, None, CPF_OK])

    def test_cpf_fica_se_a_anonimizacao_estiver_desligada(self):
        self.db.definir_anonimizacao(False)
        rid = self.db.inserir("Fulano", "", "x", cpf=CPF_OK)
        self.db.atualizar_status(rid, "Atendida")
        self.assertEqual(self.db.obter_detalhado(rid)["cpf"], CPF_OK)


class _Campo:
    """Entry de mentira com a parte da API que o histórico usa."""
    def __init__(self, texto="", show=""):
        self.texto, self._show = texto, show
    def get(self): return self.texto
    def delete(self, a, b=None): self.texto = ""
    def insert(self, i, t): self.texto += t
    def icursor(self, i): pass
    def cget(self, k): return self._show
    def __str__(self): return ".campo"


class TestHistoricoDeCampos(unittest.TestCase):
    def test_desfazer_e_refazer_a_digitacao(self):
        h, c = HistoricoDeCampos(), _Campo("")
        h.registrar(c)
        for texto in ("a", "ab", "abc"):
            c.texto = texto
            h.registrar(c)
        self.assertTrue(h.mover(c, -1)); self.assertEqual(c.texto, "ab")
        self.assertTrue(h.mover(c, -1)); self.assertEqual(c.texto, "a")
        self.assertTrue(h.mover(c, +1)); self.assertEqual(c.texto, "ab")
        c.texto = "abX"; h.registrar(c)                        # digitar descarta o "refazer"
        self.assertFalse(h.mover(c, +1))
        self.assertTrue(h.mover(c, -1)); self.assertEqual(c.texto, "ab")

    def test_mudanca_por_codigo_recomeca_sem_restaurar_lixo(self):
        h, c = HistoricoDeCampos(), _Campo("antigo")
        h.registrar(c); c.texto = "antigo2"; h.registrar(c)
        c.texto = ""                                          # limpar_formulario()
        self.assertFalse(h.mover(c, -1))
        self.assertEqual(c.texto, "")

    def test_senha_nunca_e_registrada(self):
        h, c = HistoricoDeCampos(), _Campo("1234", show="•")
        h.registrar(c); c.texto = "12345"; h.registrar(c)
        self.assertFalse(h.mover(c, -1))
        self.assertEqual(c.texto, "12345")


if __name__ == "__main__":
    unittest.main()
