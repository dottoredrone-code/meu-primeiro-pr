from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import tempfile
import unittest
import zipfile
from pathlib import Path

from torralles_studio import acervo
from torralles_studio.banco import Banco
from torralles_studio.biblioteca import LICENCAS, Biblioteca, conferir_licenca

DURACOES = {"whoosh": 1.0, "ambience": 30.0, "door": 2.0, "stinger": 40.0, "rain": 12.0, "impact": 6.0}


def _medir(arq, tipo):
    """Duração pelo conteúdo do arquivo (o teste grava a palavra-chave como conteúdo)."""
    texto = arq.read_bytes().decode()
    return {"duracao_s": next(d for k, d in DURACOES.items() if k in texto), "energia": 0.5, "loop": False}


class TestTipoDoSom(unittest.TestCase):
    def test_classifica_pelo_nome_e_duracao(self):
        self.assertEqual(acervo.tipo_do_som(["whoosh", "fast"], {"duracao_s": 1.0}), "efeito")
        self.assertEqual(acervo.tipo_do_som(["door", "slam"], {"duracao_s": 1.0}), "sonoplastia")
        self.assertEqual(acervo.tipo_do_som(["impact", "big"], {"duracao_s": 6.0}), "sonoplastia")  # longo p/ corte
        self.assertEqual(acervo.tipo_do_som(["city", "ambience"], {"duracao_s": 60.0}), "ambiente")
        self.assertEqual(acervo.tipo_do_som(["rain"], {"duracao_s": 9.0}), "ambiente")
        self.assertIsNone(acervo.tipo_do_som(["music", "stinger"], {"duracao_s": 40.0}))
        self.assertIsNone(acervo.tipo_do_som(["city", "ambience"], {"duracao_s": 900.0}))
        self.assertIsNone(acervo.tipo_do_som(["x"], {}))
        self.assertEqual(acervo.tipo_do_som(["ambforest", "dawn"], {"duracao_s": 60.0}), "ambiente")  # estilo UCS
        self.assertIsNone(acervo.tipo_do_som(["ambulance", "siren"], {"duracao_s": 60.0}))

    def test_licenca_sonniss(self):
        codigo, regras = conferir_licenca("sonniss")
        self.assertEqual(codigo, "sonniss")
        self.assertTrue(regras["comercial"])
        self.assertFalse(regras["credito"])
        self.assertIn("treinar IA", LICENCAS["sonniss"]["nome"])


class TestPacoteZip(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.d = Path(self._d.name)
        (self.d / "dados").mkdir()
        self.banco = Banco(self.d / "dados" / "b.db").__enter__()
        self.bib = Biblioteca(self.d / "dados" / "biblioteca", self.banco)
        self.pasta = self.d / "sonniss"
        self.pasta.mkdir()
        with zipfile.ZipFile(self.pasta / "Bundle1of5.zip", "w") as z:
            z.writestr("Studio A/Whoosh Fast 01.wav", "whoosh 1")
            z.writestr("Studio A/Ambience City Night.wav", "ambience city")
            z.writestr("Studio B/Door Slam Wood.wav", "door wood")
            z.writestr("Studio B/Music Stinger Long.wav", "stinger")
            z.writestr("../fora.wav", "whoosh fora")
            z.writestr("Studio B/LEIA.txt", "texto")
        with zipfile.ZipFile(self.pasta / "Bundle2of5.zip", "w") as z:
            z.writestr("Studio C/Rain Window Loop.wav", "rain loop")
        (self.pasta / "quebrado.zip").write_bytes(b"nao e zip")

    def tearDown(self):
        self.banco.__exit__(None, None, None)
        self._d.cleanup()

    def _importar(self, origem=None):
        return acervo.importar_pasta(self.bib, origem or self.pasta, "som", "sonniss", "Sonniss GDC 2026",
                                     link="https://sonniss.com/gdc-bundle-license/", medir_arquivo=_medir)

    def test_pasta_com_zips_vira_efeito_sonoplastia_e_ambiente(self):
        importados, problemas = self._importar()
        tipos = {a["titulo"]: next(t for t in a["tags"] if t.startswith("tipo-")) for a in importados}
        self.assertEqual(tipos, {"Whoosh Fast 01": "tipo-efeito", "Ambience City Night": "tipo-ambiente",
                                 "Door Slam Wood": "tipo-sonoplastia", "Rain Window Loop": "tipo-ambiente"})
        self.assertTrue(any("Music Stinger Long" in p and "fica de fora" in p for p in problemas))
        self.assertTrue(any("fora.wav" in p and "inseguro" in p for p in problemas))
        self.assertTrue(any("quebrado" in p and "ZIP ilegível" in p for p in problemas))
        self.assertFalse(any("LEIA" in p for p in problemas))
        self.assertTrue(all(a["licenca"] == "sonniss" for a in importados))
        self.assertFalse((self.d / "fora.wav").exists())
        self.assertEqual(len(acervo.buscar(self.bib, tipo="ambiente", palavras=["chuva"])), 1)
        texto = (Path(self.bib.raiz) / "licencas" / "sonniss-gdc-2026.txt").read_text("utf-8")
        self.assertIn("sonniss.com/gdc-bundle-license", texto)
        de_novo, _ = self._importar()
        self.assertTrue(all(a.get("duplicado") for a in de_novo))

    def test_um_zip_so_e_efeito_nos_cortes(self):
        from torralles_studio.efeitos import escolher_efeitos

        importados, _ = self._importar(self.pasta / "Bundle1of5.zip")
        self.assertEqual(len(importados), 3)
        e = escolher_efeitos(self.bib, ["calmo", "calmo"])
        self.assertEqual(e[1]["ativo"]["titulo"], "Whoosh Fast 01")

    def test_membro_corrompido_nao_derruba_o_resto(self):
        caminho = self.d / "ruim.zip"
        with zipfile.ZipFile(caminho, "w", compression=zipfile.ZIP_STORED) as z:
            z.writestr("P/Whoosh Bad.wav", "whoosh RUIM")
            z.writestr("P/Door Knock.wav", "door knock")
        dados = caminho.read_bytes().replace(b"whoosh RUIM", b"whoosh XXXX", 1)  # CRC errado
        caminho.write_bytes(dados)
        importados, problemas = self._importar(caminho)
        self.assertEqual([a["titulo"] for a in importados], ["Door Knock"])
        self.assertTrue(any("Whoosh Bad" in p and "membro ilegível" in p for p in problemas))
        self.assertTrue((Path(self.bib.raiz) / "licencas" / "sonniss-gdc-2026.txt").is_file())

    def test_reimportar_nao_mede_de_novo(self):
        self._importar()
        medidos = []

        def contar(arq, tipo):
            medidos.append(arq)
            return _medir(arq, tipo)
        acervo.importar_pasta(self.bib, self.pasta, "som", "sonniss", "Sonniss GDC 2026", medir_arquivo=contar)
        self.assertEqual(len(medidos), 1)  # só a música que ficou de fora (não está no acervo)

    def test_origem_que_nao_existe(self):
        with self.assertRaises(FileNotFoundError):
            self._importar(self.d / "nao-existe")


if __name__ == "__main__":
    unittest.main()
