from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from torralles_studio import __main__ as cli
from torralles_studio import acervo
from torralles_studio.banco import Banco
from torralles_studio.biblioteca import Biblioteca, _etiqueta
from torralles_studio.rede import ErroProvedor
from torralles_studio.sonoplastia import carregar_termos, escolher_sons

# (título real do acervo, tipo, duração, pasta de onde veio)
REAIS = [
    ("FIREWhsh_Whoosh Fire Deep Growl Monster Saturated Crisp 03_ESM_EMWI", "sonoplastia", 2.48, "Elemental Mutation"),
    ("24 Campfire, Dropping Fresh Pine Branches in Fire, Crackling, Sizzling Strong, Close 02", "ambiente", 120.58,
     "Campfire Bonfire FX"),
    ("FIRECrkl_Fire Crackling, Popping, Witch's Cauldron_344 Audio_Haunting Ambiences Vol 5", "ambiente", 180.0,
     "Haunting Ambiences"),
    ("VEHFrght_Freight Truck Pass By 22_SNDBTS_PB-TTC2", "sonoplastia", 5.21, "Pass-By Trains, Trucks & Cars 2"),
    ("TRNElec_Electric Train Passby 02 Long Subway Slow_ESM_CPS", "ambiente", 45.48, "Basic Transportation Sounds"),
    ("AMBPubl_Metro Station Entrance Hall Dings Walla Footsteps 01 Women Shopping_ESM_CPS", "ambiente", 83.65,
     "Crowds Walla"),
    ("HAIL_Hail on Door Window, UVPC_JF_INT Storm", "ambiente", 65.98, "Interior Wind Rain and Storms"),
    ("RAINInt_Heavy Rain on Window, Constant _JF_INT Storm", "ambiente", 30.72, "Interior Wind Rain and Storms"),
    ("WINDTonl_Wind Strong Gusts Hurricane Vents Rattle 06_The Noisery_City Rain", "ambiente", 162.29, "City Rain"),
    ("SBspa_Water Polo Feminine League Match Presentation 001", "ambiente", 247.75, "Swimming Pool Ambience"),
    ("WATRLap_Summer Tennessee Lake Dock Water Ripples Wake Wave Gentle 05 Distant_ESM_CPS", "ambiente", 102.98,
     "Storms Lakes Parks"),
    ("VEHInt_CUP HOLDER, RELEASE 1_344 Audio_Car Foley Vol 1", "sonoplastia", 1.08, "Car Foley Vol. 1"),
    ("VEHInt_CLIMATE CONTROL SYSTEM, FAN SPEED DIAL, FAST_344 Audio_Car Foley Vol 1", "sonoplastia", 1.71,
     "Car Foley Vol. 1"),
    ("AMBTraf_Traffic Multiple Cars Passing By 25_SNDBTS_PB-TTC2", "ambiente", 18.28, "Pass-By Trains, Trucks & Cars 2"),
    ("VEHHorn_Honda CB500F Horn Long 02_SNDBTS_MCH", "sonoplastia", 1.29, "Motorcycles Honda"),
    ("02 Fireworks_ explosions_dense_whistles", "ambiente", 97.49, "Fireworks FX"),
    ("25 Church Bells, Far Distance, Rural Soundscape Distant, Hills Ridge, Spring 02", "ambiente", 90.58, "Church Bells"),
    ("SBmb_Music Box C Wind Up 006", "sonoplastia", 1.59, "Music Box"),
    ("VEHDoor_Car Foley Car Door Open and Close Exterior 04 Perspective A_SNDBTS_CRS-MMM", "sonoplastia", 2.95,
     "Cars Mad Mustang"),
    ("METLImpt_Metal Bangs, Metal Hits, Banging On Doors_344 Audio_Haunting Ambiences Vol 3", "ambiente", 180.18,
     "Haunting Ambiences"),
]


def _ativo(titulo, tipo, dur, pasta="", **extra):
    tags = [f"tipo-{tipo}", *[p for p in f"{_etiqueta(titulo)}-{_etiqueta(pasta)}".split("-") if p]]
    return {"hash": f"h-{_etiqueta(titulo)}", "titulo": titulo, "tags": tags, "licenca": "sonniss", "provedor": "acervo",
            "medidas": {"duracao_s": dur}, **extra}


class TestEscolhaK69(unittest.TestCase):
    def setUp(self):
        self.itens = [_ativo(*x) for x in REAIS]

    def escolher(self, pedido, itens=None, **kw):
        itens = self.itens if itens is None else itens
        bib = mock.Mock(caminho=lambda a: Path(__file__))
        buscar = lambda b, *, tipo, perfil, limite: [a for a in itens if f"tipo-{tipo}" in a["tags"]]
        escolhas, faltando = escolher_sons(bib, [[pedido]], buscar=buscar, **kw)
        self.assertEqual(bool(escolhas[0]), not faltando)
        return escolhas[0][0]["ativo"]["titulo"] if escolhas[0] else None

    def test_acha_o_som_certo(self):
        for pedido, trecho in (("fogueira", "24 Campfire"), ("trem passando", "Electric Train"),
                               ("chuva na janela", "Heavy Rain on Window"), ("carro passando", "Cars Passing By"),
                               ("sinos de igreja", "Church Bells"), ("porta abrindo", "Car Door Open")):
            self.assertIn(trecho, self.escolher(pedido) or "", pedido)

    def test_melhor_sem_som_do_que_com_o_errado(self):
        for pedido in ("passos na madeira", "água servindo", "xícara na mesa", "moto", "explosão", "batendo na porta",
                       "batida na porta", "batidas na porta", "passo pesado"):
            self.assertIsNone(self.escolher(pedido), pedido)
        impacto = [_ativo("Impact Hit Rapid Chord Reverb", "sonoplastia", 3.2)]
        for pedido in ("batendo na porta", "batida na porta", "batidas na mesa"):
            self.assertIsNone(self.escolher(pedido, impacto), pedido)
        self.assertIsNotNone(self.escolher("batendo", impacto))
        robo = [_ativo("ROBTMvmt_Tower Deploy Hitech Robot Motor Dark Thump Servo Whine 04_ESM_TDG", "sonoplastia", 1.0)]
        self.assertIsNone(self.escolher("motor", robo))
        self.assertIsNotNone(self.escolher("robô motor", robo))

    def test_colecao_no_fim_do_nome_nao_e_o_som(self):  # "…_The Noisery_City Rain" é um som de vento
        so_vento = [a for a in self.itens if a["titulo"].startswith("WINDTonl")]
        self.assertIsNone(self.escolher("chuva", so_vento))
        self.assertIn("Wind Strong", self.escolher("vento", so_vento))

    def test_primeira_traducao_antes_da_generica(self):
        itens = [_ativo("Fire Burning", "sonoplastia", 1.5), _ativo("Campfire Night", "ambiente", 60.0)]
        self.assertEqual(self.escolher("fogueira", itens), "Campfire Night")
        self.assertEqual(self.escolher("fogo", itens), "Fire Burning")

    def test_mais_traducoes_no_titulo_antes_da_duracao(self):
        itens = [_ativo("Dog Shuffle, Grunt", "sonoplastia", 1.5), _ativo("Dog Barks, Multiple", "sonoplastia", 5.9)]
        self.assertEqual(self.escolher("cachorro", itens), "Dog Barks, Multiple")
        itens = [_ativo("City Plane Far", "ambiente", 170.0), _ativo("Airplane Plane Interior", "ambiente", 75.0)]
        self.assertEqual(self.escolher("avião", itens), "Airplane Plane Interior")

    def test_estranho_so_quando_pedido(self):
        monstro = self.itens[:1]
        self.assertIsNone(self.escolher("fogo", monstro))
        self.assertIn("Growl Monster", self.escolher("monstro", [_ativo("Growl Monster Long", "sonoplastia", 2.0)]))
        dois = [self.itens[0], _ativo("Creature Growl Menacing", "sonoplastia", 6.0)]
        self.assertEqual(self.escolher("rugido de monstro", dois), "Creature Growl Menacing")  # sem o whoosh
        pasta = [_ativo("Fire Burst", "sonoplastia", 1.5, "Monster Pack")]  # a palavra estranha na pasta também conta
        self.assertIsNone(self.escolher("fogo", pasta))

    def test_acao_longa_perde_para_a_curta(self):
        itens = [_ativo("Paper Rustle Paper", "sonoplastia", 40.0), _ativo("Paper Fold", "sonoplastia", 9.0)]
        self.assertEqual(self.escolher("papel", itens), "Paper Fold")
        self.assertEqual(self.escolher("papel", itens[:1]), "Paper Rustle Paper")  # sem outra, a longa serve

    def test_confusao_de_duas_palavras(self):
        self.assertIsNone(self.escolher("vento", [_ativo("SBmb_Music Box C Wind Up 006", "sonoplastia", 1.59)]))
        self.assertIsNotNone(self.escolher("vento", [_ativo("Wind In The Box", "ambiente", 30.0)]))

    def test_verbo_nao_atrapalha_som_de_fundo(self):
        itens = [_ativo("Soft Waves Cliffs", "ambiente", 90.0)]
        self.assertIsNotNone(self.escolher("ondas quebrando", itens))
        self.assertIsNone(self.escolher("trem passando", [_ativo("Train Station Hall", "ambiente", 90.0)]))
        self.assertIsNotNone(self.escolher("trem", [_ativo("Train Station Hall", "ambiente", 90.0)]))

    def test_som_do_abastecer_vale_pela_etiqueta(self):  # título estranho do Freesound, etiquetas do pedido
        som = _ativo("sfx 0042 take B", "sonoplastia", 2.0, "passos footsteps")
        self.assertIsNone(self.escolher("passos", [som]))
        self.assertIsNotNone(self.escolher("passos", [{**som, "provedor": "openverse"}]))

    def test_plural_acha_a_traducao_em_qualquer_execucao(self):
        """A ordem de um conjunto muda com PYTHONHASHSEED: "sinos" às vezes perdia a tradução de "sino"."""
        codigo = ("from torralles_studio.sonoplastia import carregar_termos as c, chaves; "
                  "print('bell' in chaves('sinos', c()))")
        procs = [subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True,
                                  cwd=Path(__file__).parent.parent, env={**os.environ, "PYTHONHASHSEED": str(n)})
                 for n in range(4)]
        self.assertEqual([p.communicate(timeout=60)[0].strip() for p in procs], ["True"] * 4)

    def test_sem_as_listas_novas_no_config(self):
        termos = {"vazias": {"na"}, "termos": {"fogueira": ["campfire"]}}
        self.assertIn("Campfire", self.escolher("fogueira", termos=termos))

    def test_config_real_tem_as_listas(self):
        t = carregar_termos()
        self.assertTrue(t["estranhos"] and t["so_acao"] and t["verbos"])
        self.assertIn(frozenset({"music", "box"}), t["confusoes"]["vento"])
        self.assertFalse(t["so_acao"] & t["ambientes"])


@unittest.skipUnless(shutil.which("ffmpeg"), "sem FFmpeg")
class TestVolumeAgudo(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.d = Path(self._d.name)
        self.banco = Banco(self.d / "t.db").__enter__()
        self.bib = Biblioteca(self.d / "bib", self.banco)

    def tearDown(self):
        self.banco.__exit__(None, None, None)
        self._d.cleanup()

    def tom(self, nome, hz, volume=0.5):
        arq = self.d / nome
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration=3",
                        "-af", f"volume={volume}", "-ar", "44100", str(arq)], check=True)
        return arq

    def test_agudo_tem_a_mesma_energia_do_grave(self):
        grave = acervo.medir(self.tom("grave.wav", 500), "sonoplastia")["energia"]
        agudo = acervo.medir(self.tom("agudo.wav", 6000), "sonoplastia")["energia"]
        self.assertAlmostEqual(grave, agudo, delta=0.03)
        with self.assertRaises(ErroProvedor):
            acervo.medir(self.tom("mudo.wav", 6000, 0.0005), "sonoplastia")

    def guardar(self, arq, energia, etiqueta, tipo="sonoplastia", **medidas):
        a = self.bib.adicionar(arq, "pixabay", "Teste", titulo=arq.stem, provedor="acervo",
                               tags=[f"tipo-{tipo}", f"energia-{etiqueta}"])
        self.bib.gravar_medidas(a["hash"], {"duracao_s": 3.0, "energia": energia, "loop": False, **medidas})
        return a["hash"]

    def test_medir_de_novo(self):
        velho = self.guardar(self.tom("insetos.wav", 6000), 0.0, "baixa", bpm=90)
        manual = self.guardar(self.tom("sino.wav", 5000), 0.0, "media")  # corrigida no painel
        sumido = self.guardar(self.tom("sumido.wav", 700), 0.1, "baixa")
        Path(self.bib.caminho(self.bib.obter(sumido))).unlink()
        real = acervo.medir(self.d / "insetos.wav", "sonoplastia")
        r = acervo.medir_de_novo(self.bib)
        self.assertEqual((r["medidos"], len(r["mudaram"]), len(r["pulados"])), (2, 1, 1))
        a = self.bib.obter(velho)
        self.assertEqual(a["medidas"]["energia"], real["energia"])
        self.assertEqual(a["medidas"]["bpm"], 90)  # o que não foi medido de novo fica
        self.assertIn(f"energia-{acervo.nivel_energia(real['energia'])}", a["tags"])
        self.assertNotIn("energia-baixa", a["tags"])
        self.assertIn("loop", a["tags"])
        self.assertIn("energia-media", self.bib.obter(manual)["tags"])
        self.assertEqual(self.bib.obter(sumido)["medidas"]["energia"], 0.1)
        self.assertEqual(acervo.medir_de_novo(self.bib)["mudaram"], [])  # rodar de novo não muda nada

    def test_sobra_de_reimportacao_e_loop_da_pasta(self):
        dupla = self.guardar(self.tom("dupla.wav", 6000), 0.0, "baixa")
        self.bib.adicionar_tags(dupla, ["energia-media"])
        curto = self.tom("curto.wav", 700)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(curto), "-t", "1", str(self.d / "um.wav")], check=True)
        pasta = self.guardar(self.d / "um.wav", 0.5, "media")
        self.bib.adicionar_tags(pasta, ["loop"])  # veio do nome da pasta ("Loop Pack")
        acervo.medir_de_novo(self.bib)
        self.assertEqual(sum(t.startswith("energia-") for t in self.bib.obter(dupla)["tags"]), 1)
        self.assertIn("loop", self.bib.obter(pasta)["tags"])

    def test_dois_perfis_medem_uma_vez(self):
        arq = self.tom("dois.wav", 6000)
        h = self.guardar(arq, 0.0, "baixa")
        self.bib.adicionar(arq, "pixabay", "Teste", titulo="dois", tags=["tipo-sonoplastia", "energia-baixa"],
                           perfil="canal", provedor="acervo")
        r = acervo.medir_de_novo(self.bib)
        self.assertEqual(r["medidos"], 1)
        for perfil in (None, "canal"):
            self.assertNotIn("energia-baixa", self.bib.obter(h, perfil)["tags"])


class TestComando(unittest.TestCase):
    def rodar(self, *args):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = cli.main(["acervo", *args])
        return codigo, saida.getvalue(), erro.getvalue()

    def test_testar_sons_e_opcoes(self):
        campfire = _ativo(*REAIS[1])
        som = {"tipo": "ambiente", "ativo": campfire, "arquivo": "x.wav"}
        falso = lambda bib, sons: ([[som] if sons[0][0] == "fogueira" else []], [])
        with mock.patch("torralles_studio.config.carregar_biblioteca"), \
                mock.patch("torralles_studio.sonoplastia.escolher_sons", side_effect=falso):
            codigo, texto, _ = self.rodar("testar-sons", "fogueira", "passos na madeira")
            self.assertEqual(codigo, 0)
            self.assertIn("fogueira: 24 Campfire", texto)
            self.assertIn("passos na madeira: faltando", texto)
            codigo, texto, _ = self.rodar("testar-sons", "fogueira", "gato", "--json")
            self.assertEqual([x["titulo"] is None for x in json.loads(texto)], [False, True])
            self.assertEqual(self.rodar("testar-sons")[0], 1)
            self.assertEqual(self.rodar("faltando", "a", "b")[0], 1)
            self.assertEqual(self.rodar("faltando", "--medir-de-novo")[0], 1)


if __name__ == "__main__":
    unittest.main()
