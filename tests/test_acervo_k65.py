from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import argparse
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from torralles_studio import acervo, trilha
from torralles_studio.banco import Banco
from torralles_studio.biblioteca import Biblioteca
from torralles_studio.efeitos import escolher_efeitos, importar_pasta as importar_sons


def _medir(dur=0.5, energia=0.5, loop=False):
    return lambda arq, tipo: {"duracao_s": dur, "energia": energia, "loop": loop}


class _Base(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.d = Path(self._d.name)
        (self.d / "dados").mkdir()
        self.banco = Banco(self.d / "dados" / "b.db").__enter__()
        self.bib = Biblioteca(self.d / "dados" / "biblioteca", self.banco)

    def tearDown(self):
        self.banco.__exit__(None, None, None)
        self._d.cleanup()

    def _arquivos(self, pasta, nomes):
        pasta = self.d / pasta
        pasta.mkdir(parents=True, exist_ok=True)
        for n in nomes:
            (pasta / n).write_bytes(n.encode())
        return pasta


class TestEfeitosPorFamilia(_Base):
    def test_nome_da_pixabay_toca_nos_cortes_e_gira(self):
        pasta = self._arquivos("efeitos", ["whoosh-6316.mp3", "swoosh-transition-88.mp3", "pop-up-12.mp3"])
        acervo.importar_pasta(self.bib, pasta, "efeito", "pixabay", "Pixabay", medir_arquivo=_medir())
        e = escolher_efeitos(self.bib, ["calmo", "calmo", "calmo", "alegre"])
        self.assertIsNone(e[0])
        nomes = [x["nome"] for x in e[1:]]
        self.assertEqual(set(nomes[:2]), {"whoosh-6316", "swoosh-transition-88"})  # gira entre os whoosh
        self.assertEqual(nomes[2], "pop-up-12")  # alegre prefere pop

    def test_efeito_longo_pela_medida_nao_entra(self):
        pasta = self._arquivos("efeitos", ["whoosh-cinematic-99.mp3"])
        acervo.importar_pasta(self.bib, pasta, "efeito", "pixabay", "Pixabay", medir_arquivo=_medir(dur=4.0))
        self.assertEqual(escolher_efeitos(self.bib, ["calmo", "calmo"]), [None, None])

    def test_nomes_conhecidos_continuam_primeiro(self):
        pasta = self._arquivos("efeitos", ["whoosh.mp3", "whoosh-777.mp3"])
        acervo.importar_pasta(self.bib, pasta, "efeito", "pixabay", "Pixabay", medir_arquivo=_medir())
        e = escolher_efeitos(self.bib, [None, None, None])
        self.assertEqual([x["nome"] for x in e[1:]], ["whoosh", "whoosh-777"])


class TestImportar(_Base):
    def test_tipo_auto_pela_subpasta(self):
        self._arquivos("entrada/trilhas/calmo", ["the-mountain-calm-1.mp3"])
        self._arquivos("entrada/efeitos", ["whoosh-1.mp3"])
        self._arquivos("entrada/sonoplastia", ["footsteps-wood.mp3"])
        self._arquivos("entrada/ambiente", ["rain-window.mp3"])
        self._arquivos("entrada/outros", ["x.mp3"])
        (self.d / "entrada" / "solto.mp3").write_bytes(b"solto")
        (self.d / "entrada" / "LISTA.html").write_text("<p>lista</p>")
        importados, problemas = acervo.importar_pasta(self.bib, self.d / "entrada", "auto", "pixabay", "Pixabay",
                                                      medir_arquivo=_medir(dur=20.0))
        tipos = {a["titulo"]: next(t for t in a["tags"] if t.startswith("tipo-")) for a in importados}
        self.assertEqual(tipos, {"the-mountain-calm-1": "tipo-trilha", "whoosh-1": "tipo-efeito",
                                 "footsteps-wood": "tipo-sonoplastia", "rain-window": "tipo-ambiente"})
        trilha_ = next(a for a in importados if a["titulo"] == "the-mountain-calm-1")
        self.assertIn("clima-calmo", trilha_["tags"])
        self.assertNotIn("trilhas", trilha_["tags"])
        self.assertEqual(len(problemas), 2)
        self.assertTrue(any("solto.mp3" in p for p in problemas))
        self.assertTrue(any("outros/" in p for p in problemas))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
    def test_importar_sons_virou_atalho_do_acervo(self):
        from torralles_studio.__main__ import comando_importar_sons

        pasta = self.d / "sons"
        pasta.mkdir()
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=900:d=0.4", "-ar", "44100",
                        str(pasta / "pop-55.mp3")], check=True)
        args = argparse.Namespace(pasta=str(pasta), licenca="pixabay", fonte="Pixabay", link=None, autor=None,
                                  config=None)
        with mock.patch("torralles_studio.config.carregar_biblioteca", return_value=self.bib), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(comando_importar_sons(args), 0)
        achados = acervo.buscar(self.bib, tipo="efeito")
        self.assertEqual(len(achados), 1)
        self.assertIn("som-pop-55", achados[0]["tags"])
        self.assertTrue((Path(self.bib.raiz) / "licencas" / "pixabay.txt").is_file())


class TestAtualizar(_Base):
    def test_itens_antigos_entram_no_acervo_e_jamendo_fica_fora(self):
        pasta = self._arquivos("sons", ["whoosh-short.mp3", "pop.mp3"])
        importar_sons(self.bib, pasta, "pixabay", "Pixabay", link="https://pixabay.com/service/license-summary/")
        musica = self._arquivos("musica", ["m.mp3", "j.mp3"])
        self.bib.adicionar(musica / "m.mp3", "cc0", "Openverse (wikimedia)", titulo="Calm ambient",
                           tags=["trilha", "calmo"])
        self.bib.adicionar(musica / "j.mp3", "cc-by", "Openverse (jamendo)", autor="Bia", titulo="Playfulness",
                           link="https://www.jamendo.com/track/1", tags=["trilha", "curioso"])
        self.assertEqual(acervo.buscar(self.bib), [])
        r = acervo.atualizar(self.bib, medir_arquivo=_medir(dur=1.0, energia=0.3))
        self.assertEqual(len(r["atualizados"]), 3)
        self.assertEqual([t for t, _ in r["pulados"]], ["Playfulness"])
        self.assertEqual(len(acervo.buscar(self.bib, tipo="efeito")), 2)
        calma = acervo.buscar(self.bib, tipo="trilha", clima="calmo")
        self.assertEqual(len(calma), 1)
        self.assertEqual(calma[0]["medidas"]["duracao_s"], 1.0)
        self.assertEqual(acervo.buscar(self.bib, tipo="trilha", clima="curioso"), [])
        self.assertIn("som-whoosh-short", acervo.buscar(self.bib, tipo="efeito", palavras=["short"])[0]["tags"])
        self.assertEqual(acervo.atualizar(self.bib, medir_arquivo=_medir())["atualizados"], [])  # já estão


class TestBuscaEmPortugues(_Base):
    def test_chuva_acha_rain_e_loop_false_tira_loops(self):
        pasta = self._arquivos("amb", ["rain-on-window.mp3"])
        acervo.importar_pasta(self.bib, pasta, "ambiente", "cc0", "X", medir_arquivo=_medir(dur=30, loop=True))
        pasta = self._arquivos("amb2", ["rain-heavy.mp3"])
        acervo.importar_pasta(self.bib, pasta, "ambiente", "cc0", "X", medir_arquivo=_medir(dur=30))
        self.assertEqual(len(acervo.buscar(self.bib, palavras=["chuva"])), 2)
        self.assertEqual(len(acervo.buscar(self.bib, palavras=["chuva", "janela"])), 1)
        self.assertEqual(acervo.buscar(self.bib, palavras=["vento"]), [])
        sem_loop = acervo.buscar_para_agentes(self.bib, {"palavras": ["chuva"], "loop": False})
        self.assertEqual([x["titulo"] for x in sem_loop], ["rain-heavy"])
        so_loop = acervo.buscar_para_agentes(self.bib, {"palavras": ["chuva"], "loop": True})
        self.assertEqual([x["titulo"] for x in so_loop], ["rain-on-window"])


class TestFaltando(_Base):
    def test_lista_de_compras(self):
        for nome, sons in (("v1", ["Chuva forte", "passos"]), ("v2", ["chuva forte"])):
            (self.d / "saidas" / nome).mkdir(parents=True)
            (self.d / "saidas" / nome / "relatorio.json").write_text(json.dumps(
                {"sons_faltando": [{"cena": 1, "som": s} for s in sons]}), "utf-8")
        (self.d / "saidas" / "v3").mkdir()
        (self.d / "saidas" / "v3" / "relatorio.json").write_text("{quebrado", "utf-8")
        pasta = self._arquivos("t", ["calm.mp3"])
        acervo.importar_pasta(self.bib, pasta, "trilha", "cc0", "X", clima="calmo", medir_arquivo=_medir(dur=60))
        r = acervo.faltando(self.bib, self.d / "saidas")
        self.assertEqual(r["sons"][0], {"som": "chuva forte", "videos": ["v1", "v2"]})
        self.assertEqual(r["sons"][1]["som"], "passos")
        self.assertNotIn("calmo", r["climas_sem_trilha"])
        self.assertIn("tenso", r["climas_sem_trilha"])
        self.assertEqual(r["quantos"]["trilha"], 1)


class _Roteador:
    def __init__(self, candidatos):
        self.candidatos, self.chamadas = candidatos, []

    def executar(self, tarefa, **kw):
        self.chamadas.append((tarefa, kw))
        return SimpleNamespace(valor=self.candidatos, provedor="openverse_midia")


class TestAbastecer(_Base):
    def test_so_cc0_ou_cc_by_com_autor_sem_jamendo(self):
        base = {"tipo": "audio", "titulo": "Rain on roof", "link": "https://freesound.org/s/1/", "duracao": 20}
        candidatos = [
            {**base, "url": "https://cdn.freesound.org/a.mp3", "licenca": "cc0", "fonte": "Openverse (freesound)"},
            {**base, "url": "https://cdn.freesound.org/b.mp3", "licenca": "cc-by", "autor": None,
             "fonte": "Openverse (freesound)"},
            {**base, "url": "https://cdn.freesound.org/c.mp3", "licenca": "cc-by-sa", "autor": "Ana",
             "fonte": "Openverse (freesound)"},
            {**base, "url": "https://storage.jamendo.com/d.mp3", "licenca": "cc-by", "autor": "Ana",
             "fonte": "Openverse (jamendo)"},
            {**base, "url": "https://cdn.freesound.org/e.mp3", "licenca": "cc-by", "autor": "Ana",
             "fonte": "Openverse (freesound)", "duracao": 2},  # curto demais para ambiente
            {**base, "url": "https://upload.wikimedia.org/f.ogg", "licenca": "cc-by", "autor": "Bia",
             "fonte": "Openverse (wikimedia)"},
        ]
        rot = _Roteador(candidatos)
        baixados = []

        def baixar(url):
            baixados.append(url)
            return url.encode() * 50

        importados, problemas = acervo.abastecer(rot, self.bib, "ambiente", ["chuva"], quantos=5,
                                                 baixar_arquivo=baixar, medir_arquivo=_medir(dur=20, loop=True))
        self.assertEqual(rot.chamadas[0][0], "acervo_abastecer")
        self.assertEqual(rot.chamadas[0][1]["consulta"], "rain")  # traduzido pelo config/sons.toml
        self.assertEqual(sorted(baixados), ["https://cdn.freesound.org/a.mp3", "https://upload.wikimedia.org/f.ogg"])
        self.assertEqual(sorted(a["licenca"] for a in importados), ["cc-by", "cc0"])
        bia = next(a for a in importados if a["licenca"] == "cc-by")
        self.assertEqual(bia["autor"], "Bia")
        self.assertIn("chuva", bia["tags"])
        self.assertIn("tipo-ambiente", bia["tags"])
        self.assertEqual(len(acervo.buscar(self.bib, tipo="ambiente", palavras=["chuva"])), 2)

    def test_duracao_medida_fora_da_faixa_nao_entra_e_tipo_trilha_recusado(self):
        rot = _Roteador([{"url": "https://cdn.freesound.org/a.mp3", "licenca": "cc0", "titulo": "Door",
                          "fonte": "Openverse (freesound)"}])
        importados, problemas = acervo.abastecer(rot, self.bib, "sonoplastia", ["porta"],
                                                 baixar_arquivo=lambda u: b"x" * 500,
                                                 medir_arquivo=_medir(dur=40))
        self.assertEqual(importados, [])
        self.assertTrue(any("fora de" in p for p in problemas))
        with self.assertRaises(acervo.ErroAcervo):
            acervo.abastecer(rot, self.bib, "trilha", ["calma"])
        with self.assertRaises(acervo.ErroAcervo):
            acervo.abastecer(rot, self.bib, "efeito", ["pop"], quantos=9)


class TestTrilhaDoAcervo(_Base):
    def _trilhas(self):
        pasta = self._arquivos("t/calmo", ["calm-a.mp3", "calm-b.mp3", "calm-song-vocals.mp3"])
        acervo.importar_pasta(self.bib, pasta, "trilha", "pixabay", "Pixabay", medir_arquivo=_medir(dur=60, energia=0.2))
        pasta = self._arquivos("t2/calmo", ["calm-alta.mp3"])
        acervo.importar_pasta(self.bib, pasta, "trilha", "pixabay", "Pixabay", medir_arquivo=_medir(dur=60, energia=0.9))
        return {a["titulo"]: a for a in acervo.buscar(self.bib, tipo="trilha")}

    def test_temas_diferentes_trilhas_diferentes_e_sem_voz(self):
        t = self._trilhas()
        primeiras = {}
        for n in range(12):
            roteiro = {"titulo": f"tema {n}", "cenas": [{"clima": "calmo"}]}
            lista = trilha.trilhas_do_acervo(self.bib, "calmo", 30, roteiro=roteiro)
            self.assertEqual(lista, trilha.trilhas_do_acervo(self.bib, "calmo", 30, roteiro=roteiro))  # retomada
            self.assertNotIn(t["calm-song-vocals"]["hash"], [a["hash"] for a in lista])
            self.assertEqual(lista[-1]["hash"], t["calm-alta"]["hash"])  # energia longe do calmo: por último
            primeiras[lista[0]["titulo"]] = True
        self.assertEqual(set(primeiras), {"calm-a", "calm-b"})
        sem_a = trilha.trilhas_do_acervo(self.bib, "calmo", 30, evitar=[t["calm-a"]["hash"]])
        self.assertNotIn(t["calm-a"]["hash"], [a["hash"] for a in sem_a])

    def test_trilha_baixada_entra_no_acervo(self):
        musica = self._arquivos("m", ["x.mp3"])
        ativo = self.bib.adicionar(musica / "x.mp3", "cc0", "Openverse (wikimedia)", titulo="Calm ambient",
                                   tags=["trilha", "calmo"])
        trilha._entrar_no_acervo(self.bib, ativo, "calmo", {"duracao_s": 45.0, "energia": 0.2, "bpm": 80.0}, None)
        achada = acervo.buscar(self.bib, tipo="trilha", clima="calmo", energia="baixa")
        self.assertEqual(len(achada), 1)
        self.assertEqual(achada[0]["medidas"]["bpm"], 80.0)


class TestRefazerTrilha(unittest.TestCase):
    def test_todas_as_trilhas_recusadas(self):
        from torralles_studio.refazer import _trilhas_recusadas

        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            (pasta / "trilha.json").write_text(json.dumps({"ativo": {"hash": "b" * 64}}), "utf-8")
            for i, h in enumerate(("a" * 64, "b" * 64)):
                (pasta / "antigos" / f"0{i}").mkdir(parents=True)
                (pasta / "antigos" / f"0{i}" / "trilha.json").write_text(json.dumps({"ativo": {"hash": h}}), "utf-8")
            self.assertEqual(_trilhas_recusadas(pasta), ["b" * 64, "a" * 64])


class TestOpenverseSemJamendo(unittest.TestCase):
    def test_musica_e_efeito_sem_jamendo(self):
        from torralles_studio.provedores import midia

        urls = []

        def falso(url, cab, timeout):
            urls.append(url)
            return {"results": []}

        prov = midia.OpenverseMidia("openverse_midia", {})
        with mock.patch.object(midia, "get_json", falso):
            for categoria in ("music", "sound_effect"):
                with contextlib.suppress(Exception):
                    prov.executar("calm", tipo="audio", categoria=categoria)
        self.assertEqual(len(urls), 2)
        self.assertTrue(all("jamendo" not in u for u in urls))

    def test_dominio_do_jamendo_fora_da_lista(self):
        from torralles_studio.config import carregar_config

        self.assertNotIn("storage.jamendo.com", carregar_config()["seguranca"]["dominios_download"])


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestSonsGerados(_Base):
    def test_gera_e_importa_com_licenca_propria(self):
        from torralles_studio import sons_gerados

        importados, problemas = sons_gerados.gerar_e_importar(self.bib, self.d / "gerado")
        self.assertEqual(problemas, [])
        self.assertEqual(len(importados), len(sons_gerados.SONS))
        self.assertTrue(all(a["licenca"] == "proprio" for a in importados))
        self.assertTrue(acervo.buscar(self.bib, tipo="ambiente", palavras=["chuva"], loop=True))
        e = escolher_efeitos(self.bib, ["tenso", "tenso", "alegre"])
        self.assertTrue(all(x for x in e[1:]))
        de_novo, _ = sons_gerados.gerar_e_importar(self.bib, self.d / "gerado")
        self.assertTrue(all(a.get("duplicado") for a in de_novo))  # as fórmulas são fixas: mesmo arquivo


if __name__ == "__main__":
    unittest.main()
