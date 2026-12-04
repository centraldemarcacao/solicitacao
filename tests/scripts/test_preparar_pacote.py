import importlib.util
import json
import os
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("preparar_pacote", os.path.join(RAIZ, "scripts", "preparar_pacote.py"))
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)


class TestPacote(unittest.TestCase):
    def test_pacote_e_publicacao_sao_aceitos_pelo_atualizador(self):
        from anotacoes.atualizacao import updater
        with tempfile.TemporaryDirectory() as t:
            exe = os.path.join(t, "Anotacoes.exe")
            with open(exe, "wb") as f:
                f.write(b"MZ falso")
            pacote = pp.montar(exe, os.path.join(t, "pacote"), "9.9.9")
            for n in ("Anotacoes.exe", "SHA256.txt", "versao.json", "configuracao.exemplo.json",
                      "LEIA-ME.txt", "implantar_equipe.ps1", os.path.join("certificados", "LEIA-ME.txt")):
                self.assertTrue(os.path.isfile(os.path.join(pacote, n)), n)
            rede = os.path.join(t, "rede")
            os.makedirs(rede)
            pp.publicar(pacote, rede)
            self.assertEqual(sorted(os.listdir(rede)), ["Anotacoes.exe", "SHA256.txt", "versao.json"])
            info = updater.buscar_na_pasta(rede)
            self.assertEqual(info.versao, "9.9.9")
            self.assertEqual(json.load(open(os.path.join(pacote, "versao.json")))["versao"], "9.9.9")
            with open(os.path.join(pacote, "SHA256.txt")) as f:
                self.assertIn(pp.sha256(exe), f.read())

    def test_versao_lida_do_tema(self):
        from anotacoes import theme
        self.assertEqual(pp.versao_do_programa(), theme.VERSAO)


if __name__ == "__main__":
    unittest.main()
