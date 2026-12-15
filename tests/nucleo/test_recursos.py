"""Chaves liga/desliga (recursos) e regras de tempo/alerta dos urgentes."""

import os
import tempfile
import unittest
from datetime import datetime, timedelta

from anotacoes.nucleo import recursos as rec
from anotacoes.nucleo.preferencias import Preferencias

AGORA = datetime(2026, 12, 14, 15, 0, 0)


def registro(rid, atras_min):
    quando = (AGORA - timedelta(minutes=atras_min)).strftime(rec.FORMATO)
    return (rid, quando, f"P{rid}", "", "d", "Pendente", None, "Urgente")


class TestTempo(unittest.TestCase):
    def test_rotulos(self):
        casos = {0: "menos de 1 min", 35: "35 min", 60: "1h", 200: "3h20", 305: "5h05",
                 24 * 60: "1 dia", 3 * 24 * 60 + 10: "3 dias"}
        for minutos, texto in casos.items():
            self.assertEqual(rec.rotulo_tempo(timedelta(minutes=minutos)), texto)

    def test_tempo_decorrido(self):
        self.assertEqual(rec.tempo_decorrido("2026-12-14 14:00:00", AGORA), timedelta(hours=1))
        self.assertIsNone(rec.tempo_decorrido("lixo", AGORA))
        self.assertIsNone(rec.tempo_decorrido(None, AGORA))
        self.assertEqual(rec.tempo_decorrido("2026-12-14 16:00:00", AGORA), timedelta(0))  # relógio atrasado

    def test_urgente_parado(self):
        self.assertFalse(rec.urgente_parado(registro(1, 119)[1], AGORA, 2))
        self.assertTrue(rec.urgente_parado(registro(1, 120)[1], AGORA, 2))
        self.assertFalse(rec.urgente_parado("lixo", AGORA, 2))

    def test_limite_valido(self):
        self.assertEqual(rec.limite_valido(4), 4)
        for ruim in (None, "4", 3, 0, -1, True, [2], 2.0):
            self.assertEqual(rec.limite_valido(ruim), rec.LIMITE_URGENTE_PADRAO, ruim)


class TestAvisos(unittest.TestCase):
    def test_avisa_uma_vez_e_lembra_depois_do_limite(self):
        regs = [registro(1, 150), registro(2, 30), registro(3, 400)]
        avisados = {}
        saida = rec.urgentes_para_avisar(regs, AGORA, 2, avisados)
        self.assertEqual([r[0] for r in saida], [3, 1])            # mais antiga primeiro; a de 30 min não
        self.assertEqual(rec.urgentes_para_avisar(regs, AGORA, 2, avisados), [])   # já avisadas
        depois = AGORA + timedelta(hours=1, minutes=59)
        ids = [r[0] for r in rec.urgentes_para_avisar(regs, depois, 2, avisados)]
        self.assertEqual(ids, [2])          # só a nº 2 cruzou o limite agora; 1 e 3 ainda não repetem
        depois = AGORA + timedelta(hours=2)
        ids = [r[0] for r in rec.urgentes_para_avisar(regs, depois, 2, avisados)]
        self.assertEqual(sorted(ids), [1, 3])   # 2h depois do primeiro aviso: lembra de novo

    def test_esquece_atendidas(self):
        avisados = {}
        rec.urgentes_para_avisar([registro(1, 500)], AGORA, 2, avisados)
        self.assertIn(1, avisados)
        rec.urgentes_para_avisar([], AGORA, 2, avisados)
        self.assertEqual(avisados, {})

    def test_data_ilegivel_nao_quebra(self):
        ruim = (9, "???", "x", "", "", "Pendente", None, "Urgente")
        self.assertEqual(rec.urgentes_para_avisar([ruim], AGORA, 2, {}), [])


class TestPreferencias(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.tmp.name, "p.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_padroes_ligados(self):
        p = Preferencias(self.caminho)
        for r in rec.RECURSOS:
            self.assertEqual(p.recurso(r.chave), r.padrao)
        self.assertEqual(p.urgente_limite_horas, 2)

    def test_grava_e_le(self):
        p = Preferencias(self.caminho)
        p.definir_recurso(rec.ALERTA_URGENTE, False)
        p.definir_recurso(rec.ALERTAS_PAUSA, False)       # usa a preferência antiga
        p.urgente_limite_horas = 8
        self.assertTrue(p.salvar())
        q = Preferencias(self.caminho)
        self.assertFalse(q.recurso(rec.ALERTA_URGENTE))
        self.assertTrue(q.recurso(rec.URGENTES_NO_TOPO))
        self.assertFalse(q.alertas_pausa)
        self.assertEqual(q.urgente_limite_horas, 8)

    def test_valores_corrompidos_voltam_ao_padrao(self):
        p = Preferencias(self.caminho)
        p.dados.update({"recursos": {"alerta_urgente": "sim", "tempo_urgente": 0}, "urgente_limite_horas": "x"})
        self.assertTrue(p.recurso(rec.ALERTA_URGENTE))
        self.assertTrue(p.recurso(rec.TEMPO_URGENTE))
        self.assertEqual(p.urgente_limite_horas, 2)
        p.dados["recursos"] = [1, 2]
        self.assertTrue(p.recurso(rec.ALERTA_URGENTE))
        p.definir_recurso(rec.TEMPO_URGENTE, False)         # conserta a estrutura
        self.assertFalse(p.recurso(rec.TEMPO_URGENTE))

    def test_recurso_desconhecido(self):
        p = Preferencias(self.caminho)
        self.assertFalse(p.recurso("nao_existe"))
        with self.assertRaises(KeyError):
            p.definir_recurso("nao_existe", True)


class TestDefinirPrioridade(unittest.TestCase):
    def test_marca_e_desmarca_so_pendentes(self):
        from anotacoes.nucleo.database import Database
        with tempfile.TemporaryDirectory() as d:
            db = Database(os.path.join(d, "t.db"))
            a, b, c = (db.inserir(n, "1", "x") for n in ("A", "B", "C"))
            db.atualizar_status(c, "Atendida")
            self.assertEqual(db.definir_prioridade([a, b, c], "Urgente"), 2)   # atendida fica de fora
            self.assertEqual(db.obter(a)[7], "Urgente")
            self.assertEqual(db.obter(c)[7], "Normal")
            self.assertEqual(db.definir_prioridade([a, b], "Urgente"), 0)      # nada muda
            self.assertEqual(db.definir_prioridade([a], "Normal"), 1)
            self.assertEqual(db.definir_prioridade([], "Urgente"), 0)
            with self.assertRaises(ValueError):
                db.definir_prioridade([a], "Máxima")


if __name__ == "__main__":
    unittest.main()
