"""Testes da anonimização LGPD (nucleo/lgpd.py e sua integração com o banco)."""

import glob
import os
import sqlite3
import tempfile
import unittest
from datetime import date

from anotacoes.nucleo import lgpd, seguranca
from anotacoes.nucleo.database import (
    STATUS_ATENDIDA,
    STATUS_PENDENTE,
    Database,
)

HOJE = date(2026, 12, 2)


class TestAnonimizarTexto(unittest.TestCase):
    def limpo(self, texto, *nomes):
        return lgpd.anonimizar_texto(texto, nomes, HOJE)

    def test_cpf_com_e_sem_pontuacao(self):
        self.assertNotIn("123", self.limpo("CPF 123.456.789-09 ok"))
        self.assertNotIn("12345678909", self.limpo("cpf 12345678909"))
        self.assertIn("[CPF removido]", self.limpo("CPF 123.456.789-09"))

    def test_cnpj(self):
        self.assertEqual(self.limpo("empresa 12.345.678/0001-90"), "empresa [CNPJ removido]")

    def test_telefones(self):
        for tel in ("(85) 99999-8888", "85 99999-8888", "99999-8888", "3333-4444",
                    "+55 85 99999 8888", "85999998888"):
            with self.subTest(tel=tel):
                saida = self.limpo(f"ligar {tel} hoje")
                self.assertNotRegex(saida, r"\d{4}")
                self.assertTrue(saida.startswith("ligar [") and saida.endswith("] hoje"), saida)

    def test_email(self):
        self.assertEqual(self.limpo("mande para ana.silva@exemplo.com.br"),
                         "mande para [e-mail removido]")

    def test_numeros_de_documento_e_prontuario(self):
        saida = self.limpo("prontuário 1234567, RG 12.345.678-9, SUS 898 0012 3456 7890")
        self.assertNotRegex(saida, r"\d{5}")
        self.assertIn("prontuário", saida)

    def test_data_de_nascimento(self):
        self.assertNotIn("1950", self.limpo("Nasc: 12/03/1950, pede água"))
        self.assertNotIn("1980", self.limpo("nascimento 05/06/1980"))
        self.assertNotIn("1975", self.limpo("data 01/02/1975"))      # ano antigo: removida

    def test_datas_recentes_e_numeros_curtos_ficam(self):
        saida = self.limpo("Retorno em 10/12/2026 às 14:40, cama 12, 3 cobertores")
        self.assertEqual(saida, "Retorno em 10/12/2026 às 14:40, cama 12, 3 cobertores")

    def test_data_iso_nao_vira_numero(self):
        self.assertEqual(self.limpo("retorno 2026-12-15"), "retorno 2026-12-15")

    def test_palavras_do_nome_informado_sem_acento_nem_caixa(self):
        saida = self.limpo("joao silva pediu; JOÃO voltou; Silvana veio", "João da Silva")
        self.assertNotIn("joao", saida.lower())
        self.assertNotIn("silva ", saida.lower().replace("silvana", ""))
        self.assertIn("Silvana", saida)            # só palavra inteira: Silvana não é Silva

    def test_nome_composto_com_inicial_maiuscula(self):
        saida = self.limpo("Solicita água. Maria de Souza ligou.")
        self.assertNotIn("Maria", saida)
        self.assertNotIn("Souza", saida)
        self.assertIn("Solicita água.", saida)

    def test_nome_depois_de_tratamento_ou_parentesco(self):
        self.assertNotIn("Joana", self.limpo("A filha Joana ligou"))
        self.assertNotIn("Pedro", self.limpo("falar com Sr. Pedro"))

    def test_palavras_comuns_com_maiuscula_sobrevivem(self):
        self.assertEqual(self.limpo("Solicita Água e Travesseiro"),
                         "Solicita Água e Travesseiro")

    def test_texto_vazio_ou_none(self):
        self.assertEqual(lgpd.anonimizar_texto(None), "")
        self.assertEqual(lgpd.anonimizar_texto(""), "")

    def test_descricao_nunca_fica_vazia(self):
        self.assertEqual(lgpd.descricao_anonimizada("Maria", "Maria", ""),
                         "[nome removido]")
        self.assertEqual(lgpd.descricao_anonimizada("", "", ""), "")          # nada escrito
        self.assertEqual(lgpd.descricao_anonimizada("98765-4321", "", ""), "[telefone removido]")

    def test_modo_apagar(self):
        self.assertEqual(lgpd.descricao_anonimizada("Solicita água", "Ana", "1", lgpd.MODO_APAGAR),
                         lgpd.TEXTO_DESCRICAO_APAGADA)

    def test_modo_valido(self):
        self.assertEqual(lgpd.modo_valido("apagar"), "apagar")
        self.assertEqual(lgpd.modo_valido("qualquer"), "limpar")
        self.assertEqual(lgpd.modo_valido(None), "limpar")


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.tmp.name, "teste.db")
        self.db = Database(self.caminho)

    def tearDown(self):
        self.tmp.cleanup()

    def bytes_do_banco(self) -> bytes:
        """Tudo o que está em disco ao lado do banco (.db, -wal, -shm)."""
        dados = b""
        for arq in glob.glob(self.caminho + "*"):
            with open(arq, "rb") as f:
                dados += f.read()
        return dados

    def linha(self, rid):
        conn = sqlite3.connect(self.caminho)
        try:
            return conn.execute("SELECT nome_paciente, contato, descricao, status, "
                                "anonimizado_em, lembrete FROM solicitacoes WHERE id = ?",
                                (rid,)).fetchone()
        finally:
            conn.close()


class TestAnonimizacaoNoBanco(BaseBanco):
    def novo(self, nome="Maria Aparecida Souza", contato="(85) 99999-8888",
             desc="Paciente Maria Aparecida pede retorno. CPF 123.456.789-09", lembrete=None):
        return self.db.inserir(nome, contato, desc, lembrete=lembrete)

    def test_marcar_atendida_anonimiza(self):
        rid = self.novo(lembrete="2030-01-01")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        nome, contato, desc, status, anon, lembrete = self.linha(rid)
        self.assertEqual(status, STATUS_ATENDIDA)
        self.assertEqual(nome, "Paciente anonimizado")
        self.assertEqual(contato, "")
        self.assertIsNone(lembrete)
        self.assertIsNotNone(anon)
        for proibido in ("Maria", "Aparecida", "Souza", "123.456", "99999"):
            self.assertNotIn(proibido, desc)

    def test_pendente_permanece_intacto(self):
        rid = self.novo()
        outro = self.novo("Joana", "111", "outra")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(self.linha(outro)[:3], ("Joana", "111", "outra"))
        self.assertIsNone(self.linha(outro)[4])

    def test_nada_do_paciente_fica_no_arquivo_do_banco(self):
        rid = self.novo("Zeferina Quixabeira", "zefe@exemplo.org", "Zeferina Quixabeira ligou")
        self.assertIn(b"Quixabeira", self.bytes_do_banco())       # confere o método de busca
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        dados = self.bytes_do_banco()
        for resto in (b"Quixabeira", b"Zeferina", b"zefe@exemplo"):
            self.assertNotIn(resto, dados)

    def test_lote_anonimiza_todos_de_uma_vez(self):
        ids = [self.novo(f"Pessoa{i} Sobrenome{i}", "1", f"Pessoa{i} pediu") for i in range(5)]
        self.assertEqual(self.db.atualizar_status_varios(ids, STATUS_ATENDIDA), 5)
        for rid in ids:
            self.assertEqual(self.linha(rid)[0], "Paciente anonimizado")
        self.assertEqual(self.db.contar_anonimizados(), 5)

    def test_marcar_de_novo_nao_altera_nada(self):
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        antes = self.linha(rid)
        self.assertEqual(self.db.atualizar_status_varios([rid], STATUS_ATENDIDA), 0)
        self.assertEqual(self.linha(rid), antes)

    def test_registro_atendido_nao_aceita_edicao(self):
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertFalse(self.db.atualizar(rid, "Maria Aparecida Souza", "1", "voltou o nome"))
        self.assertEqual(self.linha(rid)[0], "Paciente anonimizado")

    def test_reabrir_nao_traz_o_nome_de_volta_e_editar_zera_a_marca(self):
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.db.atualizar_status(rid, STATUS_PENDENTE)
        nome, _c, _d, status, anon, _l = self.linha(rid)
        self.assertEqual((nome, status), ("Paciente anonimizado", STATUS_PENDENTE))
        self.assertIsNotNone(anon)
        self.assertTrue(self.db.atualizar(rid, "Outro Paciente", "2", "novo pedido"))
        self.assertIsNone(self.linha(rid)[4])         # dado novo: sem marca de anonimizado
        self.db.atualizar_status(rid, STATUS_ATENDIDA)  # e anonimiza de novo ao atender
        self.assertEqual(self.linha(rid)[0], "Paciente anonimizado")

    def test_modo_apagar_descricao(self):
        db = Database(os.path.join(self.tmp.name, "apagar.db"), modo_descricao="apagar")
        rid = db.inserir("Ana Lima", "1", "Ana Lima pediu algo muito específico")
        db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(db.obter(rid)[4], lgpd.TEXTO_DESCRICAO_APAGADA)

    def test_registro_na_lixeira_tambem_e_anonimizado_ao_abrir(self):
        rid = self.novo()
        self.db.excluir(rid)
        conn = sqlite3.connect(self.caminho)
        conn.execute("DROP TRIGGER trg_lgpd_atendida")        # simula um status vindo de fora
        conn.execute("UPDATE solicitacoes SET status = 'Atendida'")
        conn.commit(); conn.close()
        self.assertEqual(self.linha(rid)[0], "Maria Aparecida Souza")
        Database(self.caminho)                                  # reabrir aplica a regra
        self.assertEqual(self.linha(rid)[0], "Paciente anonimizado")

    def test_rede_de_seguranca_do_banco_apaga_se_algo_escapar(self):
        rid = self.novo()
        conn = sqlite3.connect(self.caminho)
        conn.execute("UPDATE solicitacoes SET status = 'Atendida' WHERE id = ?", (rid,))
        conn.commit(); conn.close()
        nome, contato, desc, _s, anon, _l = self.linha(rid)
        self.assertEqual((nome, contato, desc),
                         ("Paciente anonimizado", "", lgpd.TEXTO_DESCRICAO_APAGADA))
        self.assertIsNotNone(anon)

    def test_rede_de_seguranca_na_insercao_direta(self):
        conn = sqlite3.connect(self.caminho)
        conn.execute("INSERT INTO solicitacoes (data_hora, nome_paciente, contato, descricao, "
                     "status) VALUES ('2026-01-01 10:00:00', 'Fulano Tal', '1', 'x', 'Atendida')")
        conn.commit()
        nome = conn.execute("SELECT nome_paciente FROM solicitacoes").fetchone()[0]
        conn.close()
        self.assertEqual(nome, "Paciente anonimizado")

    def test_busca_nao_encontra_mais_o_nome(self):
        rid = self.novo("Epaminondas Tupinambá", "1", "pede água")
        self.assertEqual(len(self.db.listar("epaminondas")), 1)
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(self.db.listar("epaminondas"), [])

    def test_detalhes_trazem_a_data_da_anonimizacao(self):
        rid = self.novo()
        self.assertIsNone(self.db.obter_detalhado(rid)["anonimizado_em"])
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertTrue(self.db.obter_detalhado(rid)["anonimizado_em"])


class TestBackupsAnonimizados(BaseBanco):
    def test_backup_antigo_e_limpo_quando_o_registro_e_atendido(self):
        rid = self.db.inserir("Teodora Ximenes", "(85) 98888-7777", "Teodora Ximenes pede água")
        antigo = self.db.fazer_backup("backup_antigo.db")
        with open(antigo, "rb") as f:
            self.assertIn(b"Ximenes", f.read())
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        with open(antigo, "rb") as f:
            dados = f.read()
        self.assertNotIn(b"Ximenes", dados)
        self.assertNotIn(b"98888", dados)
        self.assertEqual(self.db._contar_em(antigo), 1)      # o backup continua válido

    def test_backup_novo_ja_sai_sem_dados(self):
        rid = self.db.inserir("Ubirajara Wanderley", "1", "x")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        novo = self.db.fazer_backup("backup_novo.db")
        with open(novo, "rb") as f:
            self.assertNotIn(b"Wanderley", f.read())

    @unittest.skipUnless(seguranca.criptografia_disponivel(), "sem criptografia")
    def test_backup_criptografado_e_limpo_com_o_pin_da_sessao(self):
        self.db.backup_criptografado = True
        self.db.backup_segredo = "senha-forte-123"
        rid = self.db.inserir("Valdomiro Yamamoto", "1", "Valdomiro pediu")
        cifrado = self.db.fazer_backup("backup_cifrado.dbx")
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        temp = os.path.join(self.tmp.name, "aberto.db")
        seguranca.descriptografar_arquivo(cifrado, temp, "senha-forte-123")
        with open(temp, "rb") as f:
            self.assertNotIn(b"Yamamoto", f.read())

    @unittest.skipUnless(seguranca.criptografia_disponivel(), "sem criptografia")
    def test_backup_criptografado_espera_o_pin_e_depois_e_limpo(self):
        self.db.backup_criptografado = True
        self.db.backup_segredo = "senha-forte-123"
        rid = self.db.inserir("Wilhelmina Zanotti", "1", "x")
        cifrado = self.db.fazer_backup("backup_cifrado.dbx")
        self.db.backup_segredo = None                      # programa bloqueado
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        antes = open(cifrado, "rb").read()
        self.db.backup_segredo = "senha-forte-123"         # desbloqueou
        self.assertEqual(self.db.sanitizar_backups(), 1)
        self.assertNotEqual(open(cifrado, "rb").read(), antes)
        temp = os.path.join(self.tmp.name, "aberto.db")
        seguranca.descriptografar_arquivo(cifrado, temp, "senha-forte-123")
        self.assertNotIn(b"Zanotti", open(temp, "rb").read())

    def test_restaurar_backup_antigo_reanonimiza_os_atendidos(self):
        rid = self.db.inserir("Xenofonte Barbosa", "1", "x")
        antigo = os.path.join(self.tmp.name, "externo.db")      # cópia fora da pasta de backups
        self.db.fazer_backup("backup_ref.db")
        import shutil
        shutil.copy(os.path.join(self.db.pasta_backups(), "backup_ref.db"), antigo)
        conn = sqlite3.connect(antigo)                           # simula backup de versão antiga
        conn.execute("UPDATE solicitacoes SET status = 'Atendida'")
        conn.commit(); conn.close()
        self.db.restaurar_backup(antigo)
        self.assertEqual(self.linha(rid)[0], "Paciente anonimizado")
        self.assertNotIn(b"Barbosa", self.bytes_do_banco())

    def test_sanitizar_ignora_arquivo_que_nao_e_banco(self):
        lixo = os.path.join(self.db.pasta_backups(), "backup_quebrado.db")
        with open(lixo, "wb") as f:
            f.write(b"isto nao e um banco")
        self.assertEqual(self.db.sanitizar_backups(), 0)         # não levanta erro


class TestMigracaoDeBancoComNuvem(BaseBanco):
    """Bancos da versão 2.x (com colunas e gatilhos da sincronização com o Supabase)."""

    def criar_banco_v2(self):
        caminho = os.path.join(self.tmp.name, "v2.db")
        conn = sqlite3.connect(caminho)
        conn.executescript("""
            CREATE TABLE solicitacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, data_hora TEXT NOT NULL,
                nome_paciente TEXT NOT NULL, contato TEXT, descricao TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pendente' CHECK (status IN ('Pendente','Atendida')),
                editado_em TEXT, excluido_em TEXT, lembrete TEXT,
                prioridade TEXT NOT NULL DEFAULT 'Normal',
                uuid TEXT, atualizado_em TEXT, sujo INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE remocoes (uuid TEXT PRIMARY KEY, atualizado_em TEXT NOT NULL);
            CREATE UNIQUE INDEX idx_solicitacoes_uuid ON solicitacoes (uuid);
            CREATE TRIGGER trg_sync_alterar AFTER UPDATE OF nome_paciente ON solicitacoes
            BEGIN UPDATE solicitacoes SET atualizado_em = 'x', sujo = 1 WHERE id = NEW.id; END;
            INSERT INTO solicitacoes (data_hora, nome_paciente, contato, descricao, status, uuid,
                                      atualizado_em)
            VALUES ('2026-01-05 10:00:00', 'Antonieta Brandao', '85 98888 7777',
                    'Antonieta Brandao pediu', 'Atendida', 'abc', '2026-01-05 10:00:00.000'),
                   ('2026-01-06 10:00:00', 'Bento Cruz', '1', 'pendente', 'Pendente', 'def',
                    '2026-01-06 10:00:00.000');
        """)
        conn.commit(); conn.close()
        return caminho

    def test_remove_restos_da_nuvem_e_anonimiza_os_atendidos(self):
        caminho = self.criar_banco_v2()
        db = Database(caminho)
        conn = sqlite3.connect(caminho)
        colunas = {c[1] for c in conn.execute("PRAGMA table_info(solicitacoes)")}
        tabelas = {t[0] for t in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        gatilhos = {t[0] for t in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        conn.close()
        self.assertFalse({"uuid", "sujo", "atualizado_em"} & colunas)
        self.assertFalse({"meta", "remocoes"} & tabelas)
        self.assertFalse({g for g in gatilhos if g.startswith("trg_sync")})
        regs = {r[2]: r for r in db.listar()}
        self.assertIn("Paciente anonimizado", regs)
        self.assertIn("Bento Cruz", regs)                         # pendente intacto
        with open(caminho, "rb") as f:
            dados = f.read()
        self.assertNotIn(b"Antonieta", dados)
        self.assertNotIn(b"98888", dados)
        Database(caminho)                                         # reabrir não quebra


class TestAvisoEMascara(unittest.TestCase):
    def test_detecta_dados_pessoais(self):
        d = lgpd.detectar_dados_pessoais
        self.assertIn("CPF", d("CPF 123.456.789-09 pede retorno"))
        self.assertIn("CPF", d("529.982.247-25"))
        self.assertIn("CPF", d("52998224725"))                     # 11 dígitos de CPF válido
        self.assertNotIn("CPF", d("85999998888"))                  # celular, não CPF válido
        self.assertIn("telefone", d("ligar 85 99999-8888"))
        self.assertIn("e-mail", d("fulano@x.com"))
        self.assertIn("nome de pessoa", d("Solicita Maria Souza"))
        self.assertIn("nome de pessoa", d("paciente José"))
        self.assertIn("nome de pessoa", d("pediu para falar com joana", ("Joana Prado",)))
        self.assertEqual(d("Solicita Água e Travesseiro, retorno amanhã"), [])
        self.assertEqual(d(""), [])

    def test_mascara_do_contato(self):
        from anotacoes.nucleo.util import formatar_contato as f
        self.assertEqual(f("85999998888"), "(85) 99999-8888")
        self.assertEqual(f("(85)33334444"), "(85) 3333-4444")
        self.assertEqual(f("999998888"), "99999-8888")
        self.assertEqual(f("ramal 2345"), "ramal 2345")
        self.assertEqual(f("2345"), "2345")
        self.assertEqual(f("a@b.com"), "a@b.com")
        self.assertEqual(f("52998224725"), "52998224725")           # CPF válido: não vira telefone
        self.assertEqual(f(""), "")


class TestChaveGeralDaAnonimizacao(BaseBanco):
    def novo(self, nome="Maria Aparecida Souza"):
        return self.db.inserir(nome, "(85) 99999-8888", "CPF 123.456.789-09 pede retorno")

    def test_desligada_atender_mantem_os_dados(self):
        self.db.definir_anonimizacao(False)
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        nome, contato, desc, status, anon, _ = self.linha(rid)
        self.assertEqual((nome, status, anon), ("Maria Aparecida Souza", STATUS_ATENDIDA, None))
        self.assertIn("123.456.789-09", desc)

    def test_desligada_nao_ha_gatilhos_e_reabrir_nao_anonimiza(self):
        self.db.definir_anonimizacao(False)
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        db2 = Database(self.caminho, anonimizar=False)
        self.assertFalse(db2.anonimizar)
        self.assertEqual(self.linha(rid)[0], "Maria Aparecida Souza")
        conn = sqlite3.connect(self.caminho)
        try:
            gatilhos = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_lgpd%'")]
        finally:
            conn.close()
        self.assertEqual(gatilhos, [])

    def test_atendido_sem_anonimizar_pode_ser_editado(self):
        self.db.definir_anonimizacao(False)
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertTrue(self.db.atualizar(rid, "Maria Souza", "(85) 90000-0000", "texto novo"))

    def test_religar_anonimiza_o_que_ficou_para_tras(self):
        self.db.definir_anonimizacao(False)
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.assertEqual(self.db.contar_atendidos_identificaveis(), 1)
        self.assertEqual(self.db.definir_anonimizacao(True), 1)
        nome, contato, desc, status, anon, _ = self.linha(rid)
        self.assertEqual((nome, contato), ("Paciente anonimizado", ""))
        self.assertIsNotNone(anon)
        self.assertNotIn("123.456.789-09", desc)
        self.assertNotIn(b"Aparecida", self.bytes_do_banco())
        self.assertEqual(self.db.contar_atendidos_identificaveis(), 0)

    def test_desligar_nao_desfaz_o_que_ja_foi_anonimizado(self):
        rid = self.novo()
        self.db.atualizar_status(rid, STATUS_ATENDIDA)
        self.db.definir_anonimizacao(False)
        self.assertEqual(self.linha(rid)[0], "Paciente anonimizado")
        self.assertFalse(self.db.atualizar(rid, "Outro", "1", "x"))   # anonimizado: continua travado

    def test_ligada_e_o_padrao(self):
        self.assertTrue(self.db.anonimizar)
        self.assertEqual(self.db.definir_anonimizacao(True), 0)       # sem mudança: nada a fazer


class TestPreferenciaEConfiguracao(unittest.TestCase):
    def test_preferencia_padrao_ligada_e_so_desliga_com_false(self):
        from anotacoes.nucleo.preferencias import Preferencias
        with tempfile.TemporaryDirectory() as t:
            p = Preferencias(os.path.join(t, "p.json"))
            self.assertTrue(p.lgpd_anonimizar)
            p.dados["lgpd_anonimizar"] = "talvez"
            self.assertTrue(p.lgpd_anonimizar)
            p.lgpd_anonimizar = False
            self.assertFalse(p.lgpd_anonimizar)

    def test_trava_da_ti(self):
        from unittest import mock
        from anotacoes.nucleo import configuracao
        for conteudo, esperado in (({"anonimizacao": True}, True), ({"anonimizacao": False}, False),
                                   ({"anonimizacao": "sim"}, None), ({}, None)):
            with mock.patch.object(configuracao, "carregar", return_value=conteudo):
                self.assertEqual(configuracao.anonimizacao_travada(), esperado)


if __name__ == "__main__":
    unittest.main()
