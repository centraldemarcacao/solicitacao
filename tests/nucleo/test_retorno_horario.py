"""Horário do retorno, alerta no horário e quebras de linha dos modelos."""

import os
import sqlite3
import tempfile
import unittest
from datetime import datetime

from anotacoes.nucleo import modelos as regras
from anotacoes.nucleo.database import Database
from anotacoes.nucleo.pausas import marcar_retorno_avisado, retorno_devido


class TestHorarioDoRetorno(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.db = Database(os.path.join(self.pasta.name, "t.db"))
        self.addCleanup(self.pasta.cleanup)

    def test_grava_e_normaliza_o_horario(self):
        rid = self.db.inserir("A", "", "x", "2026-11-11", lembrete_hora="1430")
        self.assertEqual(self.db.obter_detalhado(rid)["lembrete_hora"], "14:30")

    def test_horario_sem_data_e_ignorado(self):
        rid = self.db.inserir("A", "", "x", None, lembrete_hora="14:30")
        self.assertIsNone(self.db.obter_detalhado(rid)["lembrete_hora"])

    def test_horario_invalido(self):
        with self.assertRaises(ValueError):
            self.db.inserir("A", "", "x", "2026-11-11", lembrete_hora="25:99")

    def test_atualizar_mantem_define_e_limpa(self):
        rid = self.db.inserir("A", "", "x", "2026-11-11", lembrete_hora="09:00")
        self.db.atualizar(rid, "A", "", "y")                       # omitido: mantém
        self.assertEqual(self.db.obter_detalhado(rid)["lembrete_hora"], "09:00")
        self.db.atualizar(rid, "A", "", "y", "2026-11-12", lembrete_hora="10:15")
        d = self.db.obter_detalhado(rid)
        self.assertEqual((d["lembrete"], d["lembrete_hora"]), ("2026-11-12", "10:15"))
        self.db.atualizar(rid, "A", "", "y", None)                 # sem data: sem horário
        self.assertIsNone(self.db.obter_detalhado(rid)["lembrete_hora"])

    def test_anonimizar_apaga_o_horario(self):
        rid = self.db.inserir("A", "", "x", "2026-11-11", lembrete_hora="09:00")
        self.db.atualizar_status(rid, "Atendida")
        d = self.db.obter_detalhado(rid)
        self.assertIsNone(d["lembrete"])
        self.assertIsNone(d["lembrete_hora"])

    def test_retornos_com_horario(self):
        a = self.db.inserir("A", "", "x", "2026-11-11", lembrete_hora="15:00")
        b = self.db.inserir("B", "", "x", "2026-11-11", lembrete_hora="09:00")
        self.db.inserir("C", "", "x", "2026-11-11")                 # sem horário
        self.db.inserir("D", "", "x", "2026-11-12", lembrete_hora="08:00")   # outro dia
        itens = self.db.retornos_com_horario("2026-11-11")
        self.assertEqual([i[0] for i in itens], [b, a])

    def test_banco_antigo_ganha_a_coluna(self):
        caminho = os.path.join(self.pasta.name, "velho.db")
        conn = sqlite3.connect(caminho)
        conn.execute("CREATE TABLE solicitacoes (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "data_hora TEXT NOT NULL, nome_paciente TEXT NOT NULL, contato TEXT, "
                     "descricao TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pendente')")
        conn.commit()
        conn.close()
        db = Database(caminho)
        rid = db.inserir("A", "", "x", "2026-11-11", lembrete_hora="08:05")
        self.assertEqual(db.obter_detalhado(rid)["lembrete_hora"], "08:05")


class TestAlertaDeRetorno(unittest.TestCase):
    ITENS = [(7, "15:00", "A", "", "x")]

    def test_no_horario_e_dentro_da_tolerancia(self):
        avisados = set()
        self.assertIsNone(retorno_devido(datetime(2026, 11, 11, 14, 59, 59), self.ITENS, avisados))
        self.assertEqual(retorno_devido(datetime(2026, 11, 11, 15, 0, 0), self.ITENS, avisados)[0], 7)
        self.assertIsNotNone(retorno_devido(datetime(2026, 11, 11, 15, 14, 0), self.ITENS, avisados))
        self.assertIsNone(retorno_devido(datetime(2026, 11, 11, 15, 20, 0), self.ITENS, avisados))

    def test_nao_repete_e_novo_horario_avisa_de_novo(self):
        avisados, agora = set(), datetime(2026, 11, 11, 15, 0, 5)
        marcar_retorno_avisado(avisados, self.ITENS[0], agora.date())
        self.assertIsNone(retorno_devido(agora, self.ITENS, avisados))
        self.assertIsNotNone(retorno_devido(agora, [(7, "14:59", "A", "", "x")], avisados))

    def test_horario_estragado_e_ignorado(self):
        self.assertIsNone(retorno_devido(datetime(2026, 11, 11, 15, 0), [(1, "xx", "", "", "")], set()))


class TestQuebrasDeLinhaDosModelos(unittest.TestCase):
    def test_campos_colados_voltam_a_ter_uma_linha_cada(self):
        self.assertEqual(
            regras.quebrar_campos("Favor preencher os campos abaixo:Data solicitada:Nome do paciente:"),
            "Favor preencher os campos abaixo:\nData solicitada:\nNome do paciente:")

    def test_nao_mexe_em_horas_links_nem_em_texto_ja_quebrado(self):
        self.assertEqual(regras.quebrar_campos("Ligar às 14:30 ou http://x"), "Ligar às 14:30 ou http://x")
        self.assertEqual(regras.quebrar_campos("A:B\nC:D"), "A:B\nC:D")

    def test_validar_preserva_e_aplica_quebras(self):
        r = regras.validar_modelos([{"titulo": "T", "texto": "Dados:\nNome:"},
                                    {"titulo": "U", "texto": "X:Y:"}])
        self.assertEqual([m["texto"] for m in r], ["Dados:\nNome:", "X:\nY:"])


if __name__ == "__main__":
    unittest.main()
