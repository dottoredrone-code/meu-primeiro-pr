from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from torralles_studio.sonoplastia import (
    carregar_termos, chaves, escolher_sons, gatilhos, palavras_do_som,
)


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


class TestTermos(unittest.TestCase):
    def setUp(self):
        self.termos = carregar_termos()

    def test_config_real_carrega(self):
        self.assertIn("footsteps", self.termos["termos"]["passos"])
        self.assertIn("na", self.termos["vazias"])

    def test_palavras_sem_acento_e_sem_vazias(self):
        self.assertEqual(palavras_do_som("Passos na madeira", self.termos), ["passos", "madeira"])
        self.assertEqual(palavras_do_som("Xícara na mesa", self.termos), ["xicara", "mesa"])
        self.assertEqual(palavras_do_som("som de chuva ao fundo", self.termos), ["chuva"])
        self.assertEqual(palavras_do_som("na de", self.termos), [])

    def test_chaves_traduzem_e_aceitam_plural(self):
        c = chaves("passos", self.termos)
        self.assertTrue({"passos", "passo", "footsteps", "footstep", "step"} <= c)
        self.assertIn("rain", chaves("chuva", self.termos))
        self.assertIn("mesa", chaves("mesa", self.termos))  # sem tradução: vale a própria palavra
        self.assertEqual(gatilhos(["passos"]), ["passo", "passos"])

    def test_arquivo_ausente_ou_estragado(self):
        with tempfile.TemporaryDirectory() as d:
            ruim = Path(d) / "sons.toml"
            ruim.write_text("[termos\nx=", encoding="utf-8")
            for caminho in (ruim, Path(d) / "nao_existe.toml"):
                t = carregar_termos(caminho)
                self.assertEqual(t["termos"], {})
                self.assertIn("de", t["vazias"])


class _Bib:
    """Biblioteca falsa: o caminho de cada ativo é um arquivo que existe (ou não, se 'sumiu')."""

    def __init__(self, pasta):
        self.pasta = Path(pasta)

    def caminho(self, ativo):
        arq = self.pasta / ativo["titulo"]
        if not ativo.get("sumiu"):
            arq.write_bytes(b"x")
        return arq


def _item(nome, tipo, **extra):
    tags = [f"tipo-{tipo}", *nome.split("-")]
    return {"hash": f"h-{nome}-{tipo}", "titulo": f"{nome}.mp3", "tags": tags, "licenca": "pixabay",
            "fonte": "Pixabay", "caminho": f"{nome}.mp3", **extra}


class TestEscolha(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.bib = _Bib(self._d.name)
        self.itens = {
            "sonoplastia": [_item("footsteps-wood", "sonoplastia"), _item("footsteps-gravel", "sonoplastia"),
                            _item("wood-knock", "sonoplastia"), _item("tea-cup", "sonoplastia"),
                            _item("cup-sumiu", "sonoplastia", sumiu=True)],
            "ambiente": [_item("rain-window", "ambiente"), _item("rain-heavy", "ambiente"),
                         _item("city-traffic", "ambiente")],
        }
        self.pedidos_busca = []

    def tearDown(self):
        self._d.cleanup()

    def buscar(self, biblioteca, *, tipo, perfil, limite):
        self.pedidos_busca.append((tipo, perfil))
        return list(self.itens[tipo])

    def escolher(self, sons, **kw):
        return escolher_sons(self.bib, sons, buscar=self.buscar, **kw)

    def test_traduz_e_prefere_mais_palavras_em_comum(self):
        escolhas, faltando = self.escolher([["passos na madeira", "chuva na janela"]], perfil="canal")
        self.assertEqual([(s["arquivo"].endswith("footsteps-wood.mp3"), s["tipo"]) for s in escolhas[0]],
                         [(True, "sonoplastia"), (False, "ambiente")])
        self.assertTrue(escolhas[0][1]["arquivo"].endswith("rain-window.mp3"))
        self.assertEqual(escolhas[0][0]["gatilhos"], ["passo", "passos"])  # só o núcleo dispara no tempo da fala
        self.assertEqual(faltando, [])
        self.assertEqual({p for _, p in self.pedidos_busca}, {"canal"})

    def test_nucleo_precisa_combinar(self):  # "batida na madeira" não vira passos na madeira
        escolhas, faltando = self.escolher([["madeira rangendo", "batida na madeira"]])
        self.assertEqual([Path(s["arquivo"]).name for s in escolhas[0]], ["footsteps-wood.mp3", "wood-knock.mp3"])
        escolhas, faltando = self.escolher([["sirene de ambulância"]])
        self.assertEqual((escolhas, faltando), ([[]], [{"cena": 1, "som": "sirene de ambulância"}]))

    def test_arquivo_sumido_nao_entra(self):
        escolhas, _ = self.escolher([["xícara de chá"]])
        self.assertEqual([Path(s["arquivo"]).name for s in escolhas[0]], ["tea-cup.mp3"])

    def test_um_ambiente_por_cena_e_sem_repetir_na_cena(self):
        escolhas, faltando = self.escolher([["chuva forte", "chuva na janela", "passos", "passos"]])
        tipos = [s["tipo"] for s in escolhas[0]]
        self.assertEqual(tipos.count("ambiente"), 1)
        nomes = [Path(s["arquivo"]).name for s in escolhas[0]]
        self.assertEqual(len(nomes), len(set(nomes)))
        self.assertEqual(faltando, [])  # o 2º ambiente existe: foi descartado pelo limite, não falta no acervo

    def test_evita_repetir_o_da_cena_anterior_quando_ha_outro_igual(self):
        escolhas, _ = self.escolher([["passos"], ["passos"], ["passos na madeira"]])
        nomes = [Path(c[0]["arquivo"]).name for c in escolhas]
        self.assertNotEqual(nomes[0], nomes[1])
        self.assertEqual(nomes[2], "footsteps-wood.mp3")  # mais palavras em comum vence a repetição

    def test_etiquetas_tecnicas_nao_contam(self):  # verificador do K49: "ambiente de escritório" virava chuva
        for item in self.itens["ambiente"] + self.itens["sonoplastia"]:
            item["tags"] += ["clima-tenso", "energia-alta", "orientacao-vertical", "loop"]
        escolhas, faltando = self.escolher([["ambiente de escritório", "clima tenso", "energia alta", "sonoplastia"]])
        self.assertEqual(escolhas, [[]])
        self.assertEqual([f["som"] for f in faltando], ["ambiente de escritório", "clima tenso", "energia alta"])

    def test_empate_pela_duracao(self):
        self.itens["sonoplastia"] = [_item("steps-a", "sonoplastia", medidas={"duracao_s": 9.0}),
                                     _item("steps-b", "sonoplastia", medidas={"duracao_s": 1.4})]
        self.itens["ambiente"] = [_item("rain-a", "ambiente", medidas={"duracao_s": 60.0}),
                                  _item("rain-b", "ambiente", medidas={"duracao_s": 8.0})]
        escolhas, _ = self.escolher([["passos", "chuva"]])
        self.assertEqual([Path(s["arquivo"]).name for s in escolhas[0]], ["steps-b.mp3", "rain-a.mp3"])

    def test_acao_e_fundo_com_as_mesmas_palavras_nao_se_trocam(self):  # verificador do K49 (2ª rodada)
        self.itens["sonoplastia"] = [_item("coffee-pour", "sonoplastia", medidas={"duracao_s": 2.0})]
        self.itens["ambiente"] = [_item("coffee-shop", "ambiente", medidas={"duracao_s": 60.0})]
        for pedidos in (["café sendo servido", "cafeteria movimentada"], ["cafeteria movimentada", "café"]):
            escolhas, _ = self.escolher([pedidos])
            por_pedido = {s["pedido"]: Path(s["arquivo"]).name for s in escolhas[0]}
            self.assertEqual(por_pedido.get("café sendo servido", por_pedido.get("café")), "coffee-pour.mp3")
            self.assertEqual(por_pedido["cafeteria movimentada"], "coffee-shop.mp3")

    def test_ambiente_continua_o_mesmo_entre_cenas(self):
        escolhas, _ = self.escolher([["chuva"], ["chuva"]])
        self.assertEqual(escolhas[0][0]["arquivo"], escolhas[1][0]["arquivo"])

    def test_entradas_estranhas(self):
        escolhas, faltando = self.escolher([None, "chuva", [None, "", 3, "de na"]])
        self.assertEqual((escolhas, faltando), ([[], [], []], []))


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestMontagemComSons(unittest.TestCase):
    RAPIDO = {"preset": "ultrafast"}

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.d = Path(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def voz(self, nome, fala_s, pausa_inicio=0.3):
        arq = self.d / nome
        _ff("-f", "lavfi", "-i", f"sine=f=300:d={fala_s}", "-af",
            f"adelay={int(pausa_inicio * 1000)},apad=pad_dur=0.4,volume=-8dB", "-ar", "48000", str(arq))
        return arq

    def clipe(self, nome, dur):
        arq = self.d / nome
        _ff("-f", "lavfi", "-i", f"testsrc=size=320x240:rate=25:d={dur}", "-pix_fmt", "yuv420p", str(arq))
        return arq

    def som(self, nome, dur, freq=1200, volume=0.5):
        arq = self.d / nome
        _ff("-f", "lavfi", "-i", f"sine=f={freq}:d={dur}", "-af", f"volume={volume}", str(arq))
        return arq

    def test_som_no_tempo_da_palavra_e_ambiente_sob_a_cena(self):
        from torralles_studio.exportar import exportar_capcut
        from torralles_studio.montagem import _nivel_curto, montar, verificar_montagem

        passos, xicara, chuva = self.som("passos.wav", 1.0), self.som("xicara.wav", 0.4, 2000), \
            self.som("chuva.wav", 0.6, 500, 0.8)
        # voz da cena 1: fala de 0,3 s a 2,3 s; "passos" dito em 1,2 s do arquivo de voz
        cenas = [{"video": self.clipe("a.mp4", 3), "voz": self.voz("v1.wav", 2.0), "narracao": "Ouça os passos.",
                  "palavras": [["Ouça", 0.3, 0.7], ["os", 0.7, 0.9], ["passos.", 1.2, 1.8]],
                  "sons": [{"arquivo": str(passos), "tipo": "sonoplastia", "gatilhos": ["passo", "passos"]},
                           {"arquivo": str(chuva), "tipo": "ambiente", "gatilhos": ["chuva"]}]},
                 {"video": self.clipe("b.mp4", 3), "voz": self.voz("v2.wav", 2.0), "narracao": "Agora o chá.",
                  "sons": [{"arquivo": str(xicara), "tipo": "sonoplastia", "gatilhos": ["xicara"]}]}]
        r = montar(cenas, self.d / "f.mp4", tamanho=(180, 320), cfg=self.RAPIDO, pasta_trabalho=self.d / "t")
        s = r["sons"]
        self.assertEqual((s["sonoplastia"], s["ambiente"]), (2, 1))
        tp1, tp2 = r["tempos"]
        esperado = tp1["inicio"] + tp1["fala_em"] + (1.2 - 0.3)  # palavra falada na linha do tempo (fala começa em 0,3)
        self.assertAlmostEqual(s["marcas_s"][0], esperado, delta=0.05)
        self.assertAlmostEqual(s["marcas_s"][1], tp2["inicio"] + 0.3, delta=0.01)  # sem palavra: logo após o corte
        self.assertGreaterEqual(s["voz_menos_sonoplastia_lu"], 10)
        self.assertGreaterEqual(s["voz_menos_ambiente_lu"], 18)
        v = verificar_montagem(r)
        self.assertEqual([p for p in v["problemas"] if "resolução" not in p], [])  # tamanho pequeno: teste rápido
        self.assertIn("voz_menos_ambiente_lu", v["medidas"])
        # ambiente curto (0,6 s) em loop até o fim da cena 1 e nada na cena 2
        trecho = self.d / "trecho.wav"
        _ff("-ss", f"{tp1['duracao'] - 0.8:.2f}", "-t", "0.4", "-i", str(self.d / "t" / "sons_ambiente.wav"), str(trecho))
        self.assertIsNotNone(_nivel_curto(trecho))
        _ff("-ss", f"{tp2['inicio'] + 0.5:.2f}", "-t", "0.8", "-i", str(self.d / "t" / "sons_ambiente.wav"), str(trecho))
        self.assertIsNone(_nivel_curto(trecho))
        # CapCut: faixa própria, já no lugar
        destino = exportar_capcut(r, self.d / "capcut")
        self.assertTrue((destino / "02_audio" / "sons.wav").is_file())
        self.assertIn("02_audio/sons.wav", json.loads((destino / "linha_do_tempo.json").read_text("utf-8"))["audio"])

    def test_som_alto_demais_e_abaixado_e_sem_sons_nada_muda(self):
        from torralles_studio.montagem import montar

        alto = self.som("alto.wav", 2.5, 900, 1.0)
        cenas = [{"video": self.clipe("a.mp4", 3), "voz": self.voz("v1.wav", 2.0, 0.2), "narracao": "Teste.",
                  "sons": [{"arquivo": str(alto), "tipo": "sonoplastia", "gatilhos": []}]}]
        r = montar(cenas, self.d / "f.mp4", tamanho=(180, 320), cfg={**self.RAPIDO, "sonoplastia_lu_abaixo": 12},
                   pasta_trabalho=self.d / "t")
        self.assertGreaterEqual(r["sons"]["voz_menos_sonoplastia_lu"], 11)
        cenas[0].pop("sons")
        r2 = montar(cenas, self.d / "f2.mp4", tamanho=(180, 320), cfg=self.RAPIDO, pasta_trabalho=self.d / "t")
        self.assertIsNone(r2["sons"])
        self.assertFalse((self.d / "t" / "sons.wav").exists())  # sobra da montagem anterior não fica

    def test_arquivo_de_som_que_nao_existe(self):
        from torralles_studio.montagem import ErroMontagem, montar

        cenas = [{"video": self.clipe("a.mp4", 2), "sons": [{"arquivo": str(self.d / "x.wav"), "tipo": "ambiente"}]}]
        with self.assertRaises(ErroMontagem):
            montar(cenas, self.d / "f.mp4", tamanho=(180, 320), cfg=self.RAPIDO)
        cenas[0]["sons"] = [{"arquivo": str(self.clipe("b.mp4", 1)), "tipo": "musica"}]
        with self.assertRaises(ErroMontagem):
            montar(cenas, self.d / "f.mp4", tamanho=(180, 320), cfg=self.RAPIDO)
        cenas[0]["sons"] = [{"arquivo": str(self.clipe("b.mp4", 1)), "tipo": "sonoplastia", "gatilhos": "passos"}]
        with self.assertRaises(ErroMontagem):
            montar(cenas, self.d / "f.mp4", tamanho=(180, 320), cfg=self.RAPIDO)


class TestComando(unittest.TestCase):
    def test_sem_sonoplastia_chega_ao_produzir(self):
        from unittest import mock

        from torralles_studio import __main__ as cli

        with mock.patch.object(cli, "comando_produzir", return_value=0) as cmd:
            cli.main(["produzir", "tema de teste", "--sem-sonoplastia"])
            cli.main(["produzir", "tema de teste"])
        self.assertEqual([c.args[0].sem_sonoplastia for c in cmd.call_args_list], [True, False])
