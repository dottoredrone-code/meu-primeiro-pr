from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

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
        self.assertIsNone(acervo.tipo_do_som(["city", "ambience"], {"duracao_s": 901.0}))
        self.assertIsNone(acervo.tipo_do_som(["x"], {}))
        self.assertEqual(acervo.tipo_do_som(["ambforest", "dawn"], {"duracao_s": 60.0}), "ambiente")  # estilo UCS
        self.assertIsNone(acervo.tipo_do_som(["ambulance", "siren"], {"duracao_s": 60.0}))

    def test_pasta_nao_faz_efeito_e_musica_fica_de_fora(self):
        t = acervo.tipo_do_som
        self.assertEqual(t(["door", "close"], {"duracao_s": 2.0}, ["boom", "library"]), "sonoplastia")
        self.assertEqual(t(["fridge", "hum"], {"duracao_s": 30.0}, ["kitchen", "ambiences"]), "ambiente")
        self.assertEqual(t(["horn"], {"duracao_s": 9.0}, ["ambiences"]), "sonoplastia")
        self.assertIsNone(t(["theme"], {"duracao_s": 20.0}, ["dark", "ambient", "music"]))
        self.assertIsNone(t(["music", "stinger"], {"duracao_s": 5.0}))
        self.assertIsNone(t(["night", "drive", "music"], {"duracao_s": 120.0}))
        for nome in (["amber", "glass"], ["ambush", "hit"], ["car", "interior", "door"], ["wind", "chime"]):
            self.assertEqual(t(nome, {"duracao_s": 9.0}), "sonoplastia", nome)
        self.assertEqual(t(["car", "interior"], {"duracao_s": 60.0}), "ambiente")

    def test_assunto_na_pasta_plural_e_editora_de_musica(self):
        t = acervo.tipo_do_som
        self.assertEqual(t(["heavy"], {"duracao_s": 30.0}, ["rain"]), "ambiente")
        self.assertEqual(t(["whooshes", "fast"], {"duracao_s": 1.0}), "efeito")
        self.assertEqual(t(["room", "tone", "office"], {"duracao_s": 30.0}), "ambiente")
        self.assertEqual(t(["rainstorm"], {"duracao_s": 30.0}), "ambiente")
        self.assertEqual(t(["bird", "songs", "forest"], {"duracao_s": 20.0}), "ambiente")
        self.assertEqual(t(["door", "open"], {"duracao_s": 2.0}, ["acme", "music"]), "sonoplastia")

    def test_palavras_coladas_editora_e_musica(self):
        def tipo(nome, dur, pasta=()):
            return acervo.tipo_do_som(acervo._palavras_do_som(nome), {"duracao_s": dur}, pasta)
        for nome in ("Whoosh01", "Swoosh2", "WhooshFast01", "WHSH_Fast Pass"):
            self.assertEqual(tipo(nome, 1.0), "efeito", nome)
        for nome in ("Rain02", "RainHeavy_Loop", "CityTrafficHeavy", "AMBForst_Dawn"):
            self.assertEqual(tipo(nome, 60.0), "ambiente", nome)
        self.assertEqual(tipo("DOORWood_Door Close_BOOM_LIB", 1.0), "sonoplastia")
        self.assertEqual(tipo("Music Box Crank", 4.0), "sonoplastia")
        self.assertEqual(tipo("Heart Beat", 4.0), "sonoplastia")
        for nome in ("Night City Lofi Beat", "Urban Beat 90 BPM", "Ambivalent Tone"):
            self.assertIsNone(tipo(nome, 60.0), nome)

    def test_fundos_do_pacote_real_e_fora_dos_cortes(self):
        def tipo(nome, dur, pasta=""):
            return acervo.tipo_do_som(acervo._palavras_do_som(nome), {"duracao_s": dur}, acervo._palavras_do_som(pasta))
        for nome, dur, pasta in (("NIG015", 79, "Nigerian Walla"), ("Bar E 001", 623, "Bars & Restaurants Ambience"),
                                 ("Church Bells, Near Distance", 70, ""), ("CLOCKTick_Crooked Antique Clock", 60, ""),
                                 ("24 Campfire, Dropping Branches", 120, ""), ("Deep Fridge Hum, Buzz", 266, ""),
                                 ("TRNElec_Electric Train Passby", 45, "")):
            self.assertEqual(tipo(nome, dur, pasta), "ambiente", nome)
        for nome in ("CLOCKTick_Old Clock", "Church Bell Hit One", "MUSCInst_KeyPress64", "Gore Heavy Impact",
                     "Hit Blood Spill Splat"):
            self.assertNotEqual(tipo(nome, 2.0), "ambiente", nome)
        for nome in ("MUSCInst_KeyPress64", "Gore Heavy Impact", "Hit Blood Spill Splat", "Designed Orc Hit",
                     "FIREWhsh_Whoosh Fire Deep Growl Monster", "Zombies Impact"):
            self.assertEqual(tipo(nome, 2.0), "sonoplastia", nome)
        for nome in ("EffectiveTrailer_Booms_Vol2_011", "VEHMoto_Engine Start Leave", "MUSCInst_Sax Solo"):
            self.assertIsNone(tipo(nome, 17.0), nome)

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

    def _zip(self, nome, membros, **kw):
        caminho = self.d / nome
        with zipfile.ZipFile(caminho, "w", **kw) as z:
            for n, c in membros.items():
                z.writestr(n, c)
        return caminho

    def test_etiquetas_da_pasta_nao_mudam_cortes_nem_clima(self):
        longo = "Swoosh " + " ".join(f"w{c}" for c in "abcdefghijklmnop")
        z = self._zip("p.zip", {"BOOM Library - Epic Doors/Door Close.wav": "door a",
                                "BOOM Library - Epic Doors/Whoosh Soft.wav": "whoosh b",
                                f"Pub/{longo}.wav": "whoosh c"})
        tags = {a["titulo"]: set(a["tags"]) for a in self._importar(z)[0]}
        self.assertIn("tipo-sonoplastia", tags["Door Close"])
        self.assertIn("doors", tags["Door Close"])  # a pasta ainda serve para a busca
        for t in tags.values():
            self.assertFalse(t & {"boom", "clima-epico"})
        self.assertLessEqual({"tipo-efeito", "swoosh"}, tags[longo])

    def test_assunto_da_pasta_fica_na_busca_e_plural_toca_nos_cortes(self):
        from torralles_studio.efeitos import escolher_efeitos

        z = self._zip("b.zip", {"Bell/Small.wav": "door sino", "Pub/Whooshes Fast.wav": "whoosh p"})
        tags = {a["titulo"]: set(a["tags"]) for a in self._importar(z)[0]}
        self.assertLessEqual({"tipo-sonoplastia", "bell"}, tags["Small"])
        self.assertEqual(escolher_efeitos(self.bib, ["calmo", "calmo"])[1]["ativo"]["titulo"], "Whooshes Fast")

    def test_lista_de_avisos_com_biblioteca_nova(self):
        import contextlib
        import io

        from torralles_studio.__main__ import main

        z = self._zip("ruim.zip", {f"{i}.aif": "x" for i in range(7)})
        nova = Biblioteca(self.d / "dados" / "nova", self.banco)
        erro = io.StringIO()
        with mock.patch("torralles_studio.config.carregar_biblioteca", return_value=nova), \
                contextlib.redirect_stderr(erro):
            rc = main(["importar-acervo", str(z), "--tipo", "som", "--licenca", "sonniss", "--fonte", "S"])
        self.assertEqual(rc, 1)
        self.assertIn("nada entrou", erro.getvalue())
        self.assertEqual(len((nova.raiz / "importacao-avisos.txt").read_text("utf-8").splitlines()), 8)

    def test_zip_estranho_nao_derruba_os_outros(self):
        pasta = self.d / "varios"
        pasta.mkdir()
        a = self._zip("varios/A.zip", {"Whoosh A.wav": "whoosh a"})
        b = bytearray(a.read_bytes())
        b[b.index(b"PK\x01\x02") + 6] = 99  # "versão necessária" 9.9: ZipFile() lança NotImplementedError
        a.write_bytes(b)
        lz = self._zip("varios/B.zip", {"Whoosh B.wav": "whoosh " * 300, "Door B.wav": "door b"},
                       compression=zipfile.ZIP_LZMA)
        b = bytearray(lz.read_bytes())
        ini = 30 + len("Whoosh B.wav") + 9
        b[ini:ini + 12] = b"\xff" * 12
        lz.write_bytes(b)
        importados, problemas = self._importar(pasta)
        self.assertEqual([x["titulo"] for x in importados], ["Door B"])
        self.assertTrue(any("A.zip" in p and "ZIP ilegível" in p for p in problemas))
        self.assertTrue(any("Whoosh B" in p and "membro ilegível" in p for p in problemas))

    def test_lixo_do_mac_e_formatos_nao_lidos(self):
        z = self._zip("m.zip", {"__MACOSX/._Door.wav": "x", "Door.wav": "door", "Hit.aif": "x", "outro.zip": "x"})
        importados, problemas = self._importar(z)
        self.assertEqual(len(importados), 1)
        self.assertEqual(len(problemas), 2)
        self.assertTrue(all("não é lido" in p for p in problemas))

    def test_temporario_preso_nao_derruba(self):
        z = self._zip("u.zip", {"Door.wav": "door 1", "Door 2.wav": "door 2"})
        original = Path.unlink

        def preso(caminho, *a, **k):
            if caminho.name.startswith("som"):
                raise PermissionError("em uso")
            return original(caminho, *a, **k)
        with mock.patch.object(Path, "unlink", preso):
            self.assertEqual(len(self._importar(z)[0]), 2)

    def test_item_que_ja_estava_com_outra_licenca_e_tipo(self):
        arq = self.d / "velho.wav"
        arq.write_bytes(b"door igual")
        self.bib.adicionar(arq, "pixabay", "Pixabay", tags=["tipo-trilha"])
        importados, problemas = self._importar(self._zip("j.zip", {"Door.wav": "door igual"}))
        self.assertEqual([t for t in importados[0]["tags"] if t.startswith("tipo-")], ["tipo-trilha"])
        self.assertTrue(any("licença pixabay" in p for p in problemas))

    def test_efeito_que_ja_estava_nao_muda_pela_pasta_nem_ganha_outro_clima(self):
        arq = self.d / "ar.wav"
        arq.write_bytes(b"door ar")
        self.bib.adicionar(arq, "pixabay", "Pixabay", tags=["tipo-efeito", "efeito", "clima-calmo", "energia-baixa"])
        z = self._zip("g.zip", {"Glitch Impact/Dark Air.wav": "door ar"})
        tags = set(self._importar(z)[0][0]["tags"])
        self.assertFalse(tags & {"glitch", "impact", "tipo-sonoplastia"})
        self.assertEqual({t for t in tags if t.startswith(("clima-", "energia-"))}, {"clima-calmo", "energia-baixa"})

    def test_nome_do_zip_nao_vira_etiqueta_e_clima_le_palavra_colada(self):
        velho = self.d / "velho.wav"
        velho.write_bytes(b"door velho")
        self.bib.adicionar(velho, "pixabay", "Pixabay", tags=["efeito", "whoosh"])  # de antes do acervo: sem tipo
        z = self._zip("Sonniss.com-GDC2026-GameAudioBundle1of5.zip",
                      {"Pub/DarkRainLoop.wav": "rain", "Pub/HeartBeat Ambience.wav": "ambience",
                       "Pub/Door Close.wav": "door velho"})
        tags = {a["titulo"]: set(a["tags"]) for a in self._importar(z)[0]}
        self.assertIn("clima-tenso", tags["DarkRainLoop"])
        self.assertIn("tipo-ambiente", tags["HeartBeat Ambience"])
        self.assertNotIn("tipo-sonoplastia", tags["velho"])
        for t in tags.values():
            self.assertFalse(t & {"game", "audio", "bundle", "gdc", "sonniss"})
            self.assertIn("pub", t)

    def test_zstd_corrompido_nao_derruba(self):
        if not hasattr(zipfile, "ZIP_ZSTANDARD"):
            self.skipTest("ZIP com zstd só no Python 3.14+")
        z = self._zip("z.zip", {"Whoosh Z.wav": "whoosh " * 300, "Door Z.wav": "door z"},
                      compression=zipfile.ZIP_ZSTANDARD)
        b = bytearray(z.read_bytes())
        ini = 30 + len("Whoosh Z.wav")
        b[ini:ini + 12] = b"\xff" * 12
        z.write_bytes(b)
        importados, problemas = self._importar(z)
        self.assertEqual([x["titulo"] for x in importados], ["Door Z"])
        self.assertTrue(any("membro ilegível" in p for p in problemas))

    def test_aif_solto_avisa_e_zip_do_mac_e_ignorado(self):
        pasta = self.d / "soltos"
        (pasta / "__MACOSX").mkdir(parents=True)
        for nome in ("Hit.aif", "._B.zip", "__MACOSX/a.zip"):
            (pasta / nome).write_bytes(b"x")
        importados, problemas = self._importar(pasta)
        self.assertEqual((importados, len(problemas)), ([], 1))
        self.assertIn("Hit.aif", problemas[0])

    def test_clima_nao_vale_com_som(self):
        with self.assertRaises(acervo.ErroAcervo):
            acervo.importar_pasta(self.bib, self.pasta, "som", "sonniss", "S", clima="tenso", medir_arquivo=_medir)

    def test_origem_que_nao_existe(self):
        with self.assertRaises(FileNotFoundError):
            self._importar(self.d / "nao-existe")


if __name__ == "__main__":
    unittest.main()
