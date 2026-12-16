"""Agenda do dia e checagem de duplicidade (nucleo/agenda.py)."""

import os
import tempfile
import unittest

from anotacoes.nucleo import agenda as ag
from anotacoes.nucleo.database import Database, STATUS_ATENDIDA


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(os.path.join(self.tmp.name, "t.db"))

    def tearDown(self):
        self.tmp.cleanup()


class TestAgenda(Base):
    def test_ordem_atrasados_horario_e_sem_horario(self):
        self.db.inserir("Sem hora", "", "x", "2026-12-16")
        self.db.inserir("Tarde", "", "x", "2026-12-16", lembrete_hora="15:00")
        self.db.inserir("Manha", "", "x", "2026-12-16", lembrete_hora="08:30")
        self.db.inserir("Velho", "", "x", "2026-12-10")
        self.db.inserir("Amanha", "", "x", "2026-12-17", lembrete_hora="09:00")
        self.db.criar_contato("Contato 10h", "", "85999990000", retorno="2026-12-16",
                              retorno_hora="10:00")
        self.db.criar_contato("Contato velho", "", "85999990001", retorno="2026-12-15")
        itens = ag.montar_agenda(self.db, "2026-12-16", "2026-12-16")
        self.assertEqual([i.nome for i in itens],
                         ["Velho", "Contato velho", "Manha", "Contato 10h", "Tarde", "Sem hora"])
        self.assertEqual([i.atrasado for i in itens], [True, True, False, False, False, False])
        self.assertEqual({i.origem for i in itens}, {ag.ORIGEM_SOLICITACAO, ag.ORIGEM_CONTATO})

    def test_outro_dia_nao_mostra_atrasados(self):
        self.db.inserir("Velho", "", "x", "2026-12-10")
        self.db.inserir("Amanha", "", "x", "2026-12-17", lembrete_hora="09:00")
        itens = ag.montar_agenda(self.db, "2026-12-17", "2026-12-16")
        self.assertEqual([i.nome for i in itens], ["Amanha"])
        self.assertEqual(ag.montar_agenda(self.db, "2026-12-18", "2026-12-16"), [])

    def test_atendida_e_excluida_ficam_fora(self):
        a = self.db.inserir("A", "", "x", "2026-12-16")
        b = self.db.inserir("B", "", "x", "2026-12-16")
        self.db.atualizar_status(a, STATUS_ATENDIDA)
        self.db.excluir(b)
        self.assertEqual(ag.montar_agenda(self.db, "2026-12-16", "2026-12-16"), [])


class TestDuplicidade(Base):
    def test_telefone_comparavel(self):
        self.assertEqual(ag.telefone_comparavel("(85) 99999-8888"), "85999998888")
        self.assertEqual(ag.telefone_comparavel("+55 85 99999-8888"), "85999998888")
        self.assertEqual(ag.telefone_comparavel("1234"), "")
        self.assertEqual(ag.telefone_comparavel("maria@x.com"), "")
        self.assertTrue(ag.mesmo_telefone("99999-8888", "(85) 99999-8888"))
        self.assertFalse(ag.mesmo_telefone("(85) 99999-8888", "(85) 98888-7777"))

    def test_acha_por_cpf_e_telefone_em_solicitacoes_e_contatos(self):
        rid = self.db.inserir("Maria", "(85) 99999-8888", "x", cpf="52998224725")
        cid = self.db.criar_contato("José", "", "(85) 98888-2222")
        por_cpf = ag.procurar_duplicados(self.db, cpf="529.982.247-25")
        self.assertEqual([(d.origem, d.id, d.motivo) for d in por_cpf],
                         [(ag.ORIGEM_SOLICITACAO, rid, "CPF")])
        por_tel = ag.procurar_duplicados(self.db, telefone="85999998888")
        self.assertEqual([(d.id, d.motivo) for d in por_tel], [(rid, "telefone")])
        achado = ag.procurar_duplicados(self.db, telefone="85 98888-2222")
        self.assertEqual([(d.origem, d.id) for d in achado], [(ag.ORIGEM_CONTATO, cid)])

    def test_sem_dados_ou_ignorando_o_proprio(self):
        rid = self.db.inserir("Maria", "(85) 99999-8888", "x")
        self.assertEqual(ag.procurar_duplicados(self.db), [])
        self.assertEqual(ag.procurar_duplicados(self.db, cpf="123"), [])
        self.assertEqual(ag.procurar_duplicados(
            self.db, telefone="85999998888", ignorar_solicitacao=rid), [])

    def test_atendida_anonimizada_nao_duplica(self):
        rid = self.db.inserir("Maria", "(85) 99999-8888", "x", cpf="52998224725")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(ag.procurar_duplicados(
            self.db, cpf="52998224725", telefone="85999998888"), [])

    def test_excluida_nao_duplica(self):
        rid = self.db.inserir("Maria", "(85) 99999-8888", "x")
        self.db.excluir(rid)
        self.assertEqual(ag.procurar_duplicados(self.db, telefone="85999998888"), [])


if __name__ == "__main__":
    unittest.main()
