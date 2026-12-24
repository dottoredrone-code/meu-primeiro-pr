from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_producao import Imagem, Texto, Voz, _ff, CRITERIOS, ROTEIRO
from torralles_studio import gasto, producao
from torralles_studio.config import CONFIG_PADRAO, carregar_config
from torralles_studio.gasto import ErroGasto, OrcamentoDoVideo, menor_teto, pasta_travada, travar
from torralles_studio.loop import LoopCorrecao
from torralles_studio.producao import ErroProducao, animadores, produzir_video
from torralles_studio.provedores.base import Provedor
from torralles_studio.provedores.video import KenBurnsVideo
from torralles_studio.qualidade import Avaliador
from torralles_studio.rede import ErroProvedor
from torralles_studio.roteador import Roteador
from torralles_studio.seguranca import Orcamento

RAIZ = Path(__file__).resolve().parent.parent
RAPIDO = {"preset": "ultrafast"}
ROTEIRO3 = {**ROTEIRO, "cenas": [*ROTEIRO["cenas"], {**ROTEIRO["cenas"][0], "narracao": "Experimente hoje mesmo."}]}


def hash_de(arquivo):
    return hashlib.sha256(Path(arquivo).read_bytes()).hexdigest()


def registro(pasta):
    return json.loads((Path(pasta) / "gasto.json").read_text(encoding="utf-8"))


class Clipe(Provedor):
    """Vídeo por IA falso: `acao` troca o comportamento normal."""

    tipo = "video"

    def __init__(self, nome="pago", acao=None, **cfg):
        super().__init__(nome, {"custo_usd": 0.5, **cfg})
        self.chamadas, self.acao, self.pronto = 0, acao, None
        self.cor = {"pago": "red", "segundo": "green"}.get(nome, "blue")  # cada um sai com bytes diferentes

    def configurado(self):
        return self.pronto

    def executar(self, imagem, prompt, saida, duracao=5, proporcao=None, clima=None):
        self.chamadas += 1
        if self.acao:
            return self.acao(Path(saida))
        _ff("-f", "lavfi", "-i", f"color=c={self.cor}:size=270x480:rate=25:d=4", str(saida))
        return Path(saida)


class ComPasta(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.addCleanup(self._d.cleanup)
        self.d = Path(self._d.name)
        self.pasta = self.d / "v"
        sem_whisper = mock.patch("torralles_studio.percepcao.whisper_disponivel", return_value=False)
        sem_whisper.start()
        self.addCleanup(sem_whisper.stop)


class TestRegistro(ComPasta):
    def abrir(self, trava, teto=1.5):
        return OrcamentoDoVideo(teto, self.pasta, trava)

    def test_pasta_nova_cria_o_registro_e_soma_execucoes(self):
        for n in range(3):
            with pasta_travada(self.pasta) as t:
                o = self.abrir(t)
                self.assertEqual(registro(self.pasta)["pedidos_ia"], {})
                self.assertAlmostEqual(o.teto_usd, 1.5 - 0.4 * n)
                o.registrar("x", 0.4)
                self.assertAlmostEqual(o.gasto_usd, 0.4)
        self.assertAlmostEqual(registro(self.pasta)["gasto_usd"], 1.2)
        with pasta_travada(self.pasta) as t:
            o = self.abrir(t)
            self.assertFalse(o.cabe(0.4))
            self.assertTrue(o.cabe(0.3))
        with pasta_travada(self.pasta) as t:
            self.assertEqual(self.abrir(t, teto=0.5).teto_usd, 0)

    def test_grava_antes_e_junto_com_o_pedido(self):
        with pasta_travada(self.pasta) as t:
            o = self.abrir(t)
            trocas = []
            with mock.patch("torralles_studio.gasto.os.replace",
                            side_effect=lambda a, b: (trocas.append(1), shutil.move(a, b))):
                with o.pedido_de_ia("1"):
                    o.registrar("pago", 0.42)
            self.assertEqual(len(trocas), 1)
            self.assertEqual(registro(self.pasta), {"gasto_usd": 0.42, "pedidos_ia": {"1": {"provedor": "pago",
                                                                                          "valor": 0.42}}})
            with self.assertRaisesRegex(ErroGasto, "já foi pedido"), o.pedido_de_ia("1"):
                o.registrar("pago", 0.42)
            o.registrar("imagem", 0.01)  # fora do bloco, o resto segue normal
            self.assertAlmostEqual(registro(self.pasta)["gasto_usd"], 0.43)

    def test_registro_invalido_para_sem_mexer_no_arquivo(self):
        self.pasta.mkdir()
        for ruim in ("", "{", "[]", "{}", '{"gasto_usd": -1, "pedidos_ia": {}}', '{"gasto_usd": NaN, "pedidos_ia": {}}',
                     '{"gasto_usd": Infinity}', '{"gasto_usd": "1"}', '{"gasto_usd": true}', '{"gasto_usd": null}',
                     '{"gasto_usd": 1' + "0" * 400 + '}', '{"gasto_usd": 0, "pedidos_ia": []}', '{"gasto_usd": 0, "pedidos_ia": {}, "so_gratis": "x"}'):
            with self.subTest(ruim=ruim), pasta_travada(self.pasta) as t:
                (self.pasta / "gasto.json").write_text(ruim, encoding="utf-8")
                with self.assertRaises(ErroGasto):
                    self.abrir(t)
                self.assertEqual((self.pasta / "gasto.json").read_text(encoding="utf-8"), ruim)

    def test_sem_conseguir_gravar_nada_e_lancado(self):
        with pasta_travada(self.pasta) as t:
            o = self.abrir(t)
            for alvo in ("os.replace", "os.fsync"):
                with mock.patch(f"torralles_studio.gasto.{alvo}", side_effect=OSError("disco")):
                    with self.assertRaises(ErroGasto), o.pedido_de_ia("1"):
                        o.registrar("x", 0.4)
            self.assertEqual((o.gasto_usd, o.pedidos_ia), (0, {}))
            self.assertEqual(registro(self.pasta)["gasto_usd"], 0)
            self.assertFalse(list(self.pasta.glob("*.tmp")))
        with pasta_travada(self.d / "outra") as t, mock.patch("torralles_studio.gasto.os.replace", side_effect=OSError):
            with self.assertRaises(ErroGasto):
                OrcamentoDoVideo(1.5, self.d / "outra", t)

    def test_custo_invalido_nunca_e_lancado(self):
        with pasta_travada(self.pasta) as t:
            o = self.abrir(t)
            for valor in (-0.1, float("nan"), float("inf"), None, "1", True):
                with self.subTest(valor=valor), self.assertRaises(ErroGasto):
                    o.registrar("x", valor)
            self.assertEqual(o.gasto_usd, 0)

    def test_pasta_antiga_sem_registro_so_usa_o_gratis_para_sempre(self):
        for sinal in ("roteiro.json", "cena_01.mp4", "cena_02.png", "voz_01.mp3", "base.png", "pesquisa.json"):
            with self.subTest(sinal=sinal):
                pasta = self.d / sinal.replace(".", "_")
                pasta.mkdir()
                (pasta / sinal).write_bytes(b"x")
                for _ in range(2):  # a segunda execução não recupera o teto
                    with pasta_travada(pasta) as t:
                        o = OrcamentoDoVideo(1.5, pasta, t)
                        self.assertEqual((o.teto_usd, o.so_gratis, o.pedidos_ia), (0, True, {"1": "anterior"}))
                        self.assertFalse(o.cabe(0.001))
                        self.assertTrue(o.cabe(0))

    def test_registro_antigo_do_servidor_mantem_o_saldo_e_nao_paga_clipe(self):
        self.pasta.mkdir()
        (self.pasta / "gasto.json").write_text('{"gasto_usd": 0.6}', encoding="utf-8")
        for _ in range(2):
            with pasta_travada(self.pasta) as t:
                o = self.abrir(t)
                self.assertAlmostEqual(o.teto_usd, 0.9)
                self.assertEqual((o.pedidos_ia, o.so_gratis), ({"1": "anterior"}, False))

    def test_pasta_nova_interrompida_antes_de_gastar_nao_vira_antiga(self):
        with pasta_travada(self.pasta) as t:
            self.abrir(t)
        (self.pasta / "roteiro.json").write_text("{}", encoding="utf-8")  # roteiro de IA grátis e queda
        with pasta_travada(self.pasta) as t:
            o = self.abrir(t)
            self.assertEqual((o.so_gratis, o.pedidos_ia, o.teto_usd), (False, {}, 1.5))

    def test_menor_teto(self):
        self.assertEqual(menor_teto(0.5, 1.5), 0.5)
        self.assertEqual(menor_teto(None, 1.5), 1.5)
        self.assertIsNone(menor_teto(None, None))

    def test_erro_de_gasto_nao_e_engolido(self):
        self.assertFalse(issubclass(ErroGasto, Exception))


class TestTrava(ComPasta):
    def test_segunda_producao_e_recusada_sem_gastar(self):
        with pasta_travada(self.pasta):
            self.assertIsNone(travar(self.pasta))
            with self.assertRaisesRegex(ErroGasto, "outra produção"), pasta_travada(self.pasta):
                self.fail("não deveria entrar")
        with pasta_travada(self.pasta):  # solta no fim
            pass

    def test_trava_tomada_barra_o_proximo_gasto(self):
        with pasta_travada(self.pasta) as t:
            o = OrcamentoDoVideo(1.5, self.pasta, t)
            o.registrar("x", 0.1)
            t.caminho.write_text(f"{os.getpid()}\noutro-token\n", encoding="utf-8")
            with self.assertRaisesRegex(ErroGasto, "outra produção"):
                o.registrar("x", 0.1)
            self.assertAlmostEqual(registro(self.pasta)["gasto_usd"], 0.1)
            os.utime(t.caminho, (1, 1))
            t.tocar()  # o batimento não renova a trava alheia
            self.assertEqual(t.caminho.stat().st_mtime, 1)
        self.assertTrue(t.caminho.exists())  # nem solta a do outro

    def test_batimento_mantem_a_trava_em_etapa_longa(self):
        with pasta_travada(self.pasta, intervalo=0.05) as t:
            os.utime(t.caminho, (1, 1))  # trava "velha": só o batimento pode renová-la (sem depender do relógio)
            limite = time.monotonic() + 60
            while t.caminho.stat().st_mtime == 1 and time.monotonic() < limite:
                time.sleep(0.05)
            self.assertIsNone(travar(self.pasta))
            self.assertTrue(t.minha())

    def test_trava_de_processo_morto_e_recuperada(self):
        from torralles_studio.servico import TRAVA

        self.pasta.mkdir()
        (self.pasta / TRAVA).write_text("999999999\nmorto\n", encoding="utf-8")
        with pasta_travada(self.pasta) as t:
            self.assertTrue(t.minha())


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestProduzir(ComPasta):
    def setUp(self):
        super().setUp()
        self.montagens = []

        def montar(cenas, final, **kw):  # montagem de mentira: o que importa aqui é quem é chamado e o gasto
            self.assertTrue(all(producao._pronto(c["video"]) for c in cenas))
            self.montagens.append(cenas)
            Path(final).write_bytes(b"video")
            return {"duracao_s": 8, "arquivo": str(final), "tempos": []}

        for alvo, novo in (("montar", montar), ("verificar_montagem", lambda *a, **kw: {
                "aprovado": True, "problemas": [], "medidas": {}})):
            falso = mock.patch.object(producao, alvo, novo)
            falso.start()
            self.addCleanup(falso.stop)

    def montar(self, roteiro=None, pago=None, segundo=None, **extra):
        juiz = json.dumps({"criterios": {c: {"evidencia": "ok", "nota": 85} for c in CRITERIOS}, "problemas": []})
        self.redator = Texto("redator", [json.dumps(roteiro or ROTEIRO)] * 2, "deepseek")
        self.juiz = Texto("juiz", [juiz] * 4, "anthropic")
        self.img, self.voz = Imagem(), Voz()
        self.pago, self.segundo = pago or Clipe(), segundo or Clipe("segundo")
        self.zoom = Clipe("ken_burns", custo_usd=0)
        if getattr(self, "real", False):
            self.zoom = KenBurnsVideo("ken_burns", {"fps": 25, "custo_usd": 0})
        provs = {p.nome: p for p in (self.redator, self.juiz, self.img, self.voz, self.pago, self.segundo, self.zoom)}
        cadeias = {"roteiro": ["redator"], "juiz": ["juiz"], "imagem": ["img"], "voz": ["voz"],
                   "animar": ["pago", "segundo", "ken_burns"]}
        rt = Roteador(provs, cadeias, dormir=lambda s: None, repeticoes=1, **extra)
        return rt, LoopCorrecao(rt, Avaliador(rt, carregar_config()["avaliacao"]))

    def produzir(self, rt, loop, teto=1.5, tema="chá verde", pasta=None, **kw):
        pasta = pasta or self.pasta
        with pasta_travada(pasta) as t:
            rt.orcamento = OrcamentoDoVideo(teto, pasta, t)
            return produzir_video(rt, loop, tema, pasta, duracao=8, cfg_montagem=RAPIDO, publicacao=False, **kw)

    def animador(self, rel, cena):
        return next(e["provedor"] for e in rel["etapas"] if e["etapa"] == f"cena {cena}: vídeo")

    def test_so_a_cena_1_usa_o_pago_uma_vez(self):
        rt, loop = self.montar(roteiro=ROTEIRO3)
        rel = self.produzir(rt, loop)
        self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (1, 0))
        self.assertEqual([self.animador(rel, n) for n in (1, 2, 3)], ["pago", "ken_burns", "ken_burns"])
        self.assertEqual(registro(self.pasta)["pedidos_ia"], {"1": {"provedor": "pago", "valor": 0.5}})
        self.assertAlmostEqual(registro(self.pasta)["gasto_usd"], rel["custo_usd"], places=4)

    def test_falha_faz_um_pedido_so_e_sai_com_zoom(self):
        def temporario(saida):
            raise ErroProvedor("HTTP 503", status=503, temporario=True)

        def sem_disco(saida):
            raise OSError("disco")

        def vazio(saida):
            saida.write_bytes(b"")
            return saida

        for nome, acao in (("temporário", temporario), ("disco", sem_disco), ("vazio", vazio),
                           ("nenhum arquivo", lambda saida: saida)):
            with self.subTest(nome=nome):
                pasta = self.d / nome
                rt, loop = self.montar(pago=Clipe(acao=acao))
                rel = self.produzir(rt, loop, pasta=pasta)
                self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (1, 0))
                self.assertEqual(self.animador(rel, 1), "ken_burns")
                self.assertTrue(Path(rel["video"]).is_file())
                rt, loop = self.montar()
                (pasta / "cena_01.mp4").unlink()
                self.produzir(rt, loop, pasta=pasta)  # nem depois: o pedido já foi feito
                self.assertEqual(self.pago.chamadas, 0)

    def test_teto_curto_ou_sem_chave_vira_zoom_sem_pedido(self):
        rt, loop = self.montar()
        rel = self.produzir(rt, loop, teto=0.4)
        self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (0, 0))
        self.assertEqual(self.animador(rel, 1), "ken_burns")
        self.assertEqual(registro(self.pasta)["pedidos_ia"], {})
        rt, loop = self.montar()
        self.pago.pronto = "falta a chave"
        self.produzir(rt, loop, pasta=self.d / "b")
        self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (0, 0))

    def test_interrompido_logo_apos_o_lancamento_paga_uma_vez_so(self):
        def cair(saida):
            raise KeyboardInterrupt

        rt, loop = self.montar(pago=Clipe(acao=cair))
        with self.assertRaises(KeyboardInterrupt):
            self.produzir(rt, loop)
        self.assertEqual(self.pago.chamadas, 1)
        rt, loop = self.montar()
        rel = self.produzir(rt, loop)
        self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (0, 0))
        self.assertEqual(self.animador(rel, 1), "ken_burns")

    def test_processo_morto_de_verdade_apos_o_lancamento(self):
        codigo = ("import os, sys\nfrom tests import PROTEGIDO\nfrom torralles_studio.gasto import *\n"
                  "with pasta_travada(sys.argv[1]) as t:\n    o = OrcamentoDoVideo(1.5, sys.argv[1], t)\n"
                  "    with o.pedido_de_ia('1'):\n        o.registrar('pago', 0.5)\n    os._exit(9)\n")
        r = subprocess.run([sys.executable, "-c", codigo, str(self.pasta)], cwd=RAIZ, capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(r.returncode, 9, r.stderr)
        rt, loop = self.montar()
        self.produzir(rt, loop)
        self.assertEqual(self.pago.chamadas, 0)
        self.assertGreater(registro(self.pasta)["gasto_usd"], 0.5)

    def test_voz_e_imagem_novas_nao_refazem_o_clipe(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        antes = hash_de(self.pasta / "cena_01.mp4")
        for nome in ("voz_01.mp3", "cena_01.png"):
            (self.pasta / nome).unlink()
        rt, loop = self.montar()
        rel = self.produzir(rt, loop)
        self.assertEqual((self.pago.chamadas, self.voz.chamadas, self.zoom.chamadas), (0, 1, 0))
        self.assertEqual(hash_de(self.pasta / "cena_01.mp4"), antes)
        self.assertTrue(Path(rel["video"]).is_file())

    def test_refazer_cena_1_ou_voz_1_nunca_pede_o_clipe_pago(self):  # K44 (verificador): custo fora da estimativa
        from torralles_studio.refazer import preparar

        rt, loop = self.montar()
        self.produzir(rt, loop, teto=0.4)  # sem dinheiro para o clipe: nenhum pedido registrado
        for pedido in ([("cena_01", "mais luz")], [("voz_01", '"Chá verde tem catequinas."')]):
            with self.subTest(pedido=pedido[0][0]):
                ajustes, _ = preparar(self.pasta, pedido)
                rt, loop = self.montar()
                rel = self.produzir(rt, loop, ajustes=ajustes)  # agora há dinheiro, mas refazer não pede clipe
                self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (0, 0))
                self.assertEqual(self.animador(rel, 1), "ken_burns")

    def test_zoom_sem_pedido_continua_sendo_refeito(self):
        rt, loop = self.montar()
        self.produzir(rt, loop, teto=0.4)
        (self.pasta / "voz_02.mp3").unlink()
        rt, loop = self.montar()
        rel = self.produzir(rt, loop)  # agora há dinheiro, mas só a cena 1 pode pedir clipe pago
        self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (0, 0))
        self.assertEqual(self.animador(rel, 2), "ken_burns")
        self.assertFalse(next(e for e in rel["etapas"] if e["etapa"] == "cena 2: vídeo")["reaproveitado"])

    def test_roteiro_novo_guarda_o_clipe_e_nao_paga_outro(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        hashes = [hash_de(self.pasta / "cena_01.mp4")]
        for kw in ({"refazer_roteiro": True}, {"tema": "chá preto"}):
            rt, loop = self.montar()
            rel = self.produzir(rt, loop, **kw)
            self.assertEqual((self.pago.chamadas, self.animador(rel, 1)), (0, "ken_burns"))
            hashes.append(hash_de(self.pasta / "cena_01.mp4"))
        antigos = sorted((self.pasta / "antigos").iterdir())
        self.assertEqual([a.name for a in antigos], ["cena_01_01.mp4", "cena_01_02.mp4"])
        self.assertEqual([hash_de(a) for a in antigos], hashes[:2])
        self.assertNotEqual(hashes[0], hashes[1])  # o primeiro é o pago; o segundo, o zoom

    def test_clipe_ilegivel_por_um_instante_vai_para_antigos(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        pago = hash_de(self.pasta / "cena_01.mp4")
        original, falhas = producao._pronto, []

        def pronto(arquivo):
            if Path(arquivo).name == "cena_01.mp4" and not falhas:
                falhas.append(1)
                return False
            return original(arquivo)

        rt, loop = self.montar()
        with mock.patch.object(producao, "_pronto", pronto):
            self.produzir(rt, loop)
        self.assertEqual(self.pago.chamadas, 0)
        self.assertEqual(hash_de(self.pasta / "antigos" / "cena_01_01.mp4"), pago)

    def test_clipe_do_cache_tambem_e_guardado(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        pago = hash_de(self.pasta / "cena_01.mp4")
        (self.pasta / "gasto.json").write_text('{"gasto_usd": 0, "pedidos_ia": {}}', encoding="utf-8")  # veio do cache
        rt, loop = self.montar()
        self.produzir(rt, loop, tema="chá preto", teto=0.4)
        self.assertEqual(hash_de(self.pasta / "antigos" / "cena_01_01.mp4"), pago)

    def test_clipe_do_cache_e_guardado_com_voz_nova(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        pago = hash_de(self.pasta / "cena_01.mp4")
        (self.pasta / "gasto.json").write_text('{"gasto_usd": 0, "pedidos_ia": {}}', encoding="utf-8")
        (self.pasta / "voz_01.mp3").unlink()
        rt, loop = self.montar()
        self.produzir(rt, loop, teto=0.4)
        self.assertEqual(hash_de(self.pasta / "antigos" / "cena_01_01.mp4"), pago)

    def test_arquivo_preso_por_um_instante_nao_perde_o_clipe(self):
        original, vezes = os.replace, []

        def preso(a, b):
            if Path(b).name == "cena_01.mp4" and len(vezes) < 2:
                vezes.append(1)
                raise PermissionError("em uso")
            return original(a, b)

        rt, loop = self.montar()
        with mock.patch.object(producao.os, "replace", preso), mock.patch.object(producao.time, "sleep"):
            rel = self.produzir(rt, loop)
        self.assertEqual((len(vezes), self.animador(rel, 1)), (2, "pago"))

    def test_erro_ao_limpar_tambem_para(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        roteiro = hash_de(self.pasta / "roteiro.json")
        rt, loop = self.montar()
        with mock.patch.object(Path, "unlink", side_effect=PermissionError), \
                contextlib.suppress(OSError), self.assertRaisesRegex(ErroProducao, "feche o vídeo"):
            self.produzir(rt, loop, tema="chá preto")
        self.assertEqual(hash_de(self.pasta / "roteiro.json"), roteiro)

    def test_sem_conseguir_guardar_o_clipe_para_antes_de_trocar_o_roteiro(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        roteiro, clipe = hash_de(self.pasta / "roteiro.json"), hash_de(self.pasta / "cena_01.mp4")
        rt, loop = self.montar()
        with mock.patch("torralles_studio.producao.os.rename", side_effect=PermissionError), \
                self.assertRaisesRegex(ErroProducao, "feche o vídeo"):
            self.produzir(rt, loop, tema="chá preto")
        self.assertEqual((hash_de(self.pasta / "roteiro.json"), hash_de(self.pasta / "cena_01.mp4")), (roteiro, clipe))

    def test_gasto_total_nunca_passa_do_teto_em_tres_execucoes(self):
        total = 0
        for _ in range(3):
            rt, loop = self.montar()
            with contextlib.suppress(ErroProducao):
                total += self.produzir(rt, loop, teto=0.9, refazer_roteiro=True)["custo_usd"]
            self.assertLessEqual(registro(self.pasta)["gasto_usd"], 0.9 + 1e-9)

    def test_pasta_antiga_mantem_o_clipe_e_nao_gasta(self):
        for com_registro in (False, True):
            with self.subTest(com_registro=com_registro):
                pasta = self.d / f"p{com_registro}"
                rt, loop = self.montar()
                self.produzir(rt, loop, pasta=pasta)
                antes = hash_de(pasta / "cena_01.mp4")
                if com_registro:
                    (pasta / "gasto.json").write_text('{"gasto_usd": 0.6}', encoding="utf-8")
                else:
                    (pasta / "gasto.json").unlink()
                os.utime(pasta / "voz_01.mp3")  # voz "mais nova" que o clipe
                for _ in range(2):
                    rt, loop = self.montar()
                    self.produzir(rt, loop, pasta=pasta)
                    self.assertEqual((self.pago.chamadas, self.img.pedidos, self.redator.pedidos), (0, [], []))
                    self.assertEqual(self.zoom.chamadas, 0)
                    self.assertEqual(hash_de(pasta / "cena_01.mp4"), antes)

    def test_orcamento_comum_so_anima_de_graca(self):
        rt, loop = self.montar()
        rt.orcamento = Orcamento(1.5)
        produzir_video(rt, loop, "chá verde", self.pasta, duracao=8, cfg_montagem=RAPIDO, publicacao=False)
        self.assertEqual((self.pago.chamadas, self.segundo.chamadas), (0, 0))

    def test_orcamento_comum_nao_mexe_no_clipe_ja_pago(self):
        rt, loop = self.montar()
        self.produzir(rt, loop)
        antes = hash_de(self.pasta / "cena_01.mp4")
        os.utime(self.pasta / "voz_01.mp3")
        rt, loop = self.montar()
        rt.orcamento = Orcamento(1.5)
        produzir_video(rt, loop, "chá verde", self.pasta, duracao=8, cfg_montagem=RAPIDO, publicacao=False)
        self.assertEqual(hash_de(self.pasta / "cena_01.mp4"), antes)

    def test_custo_mal_declarado(self):
        rt, _ = self.montar()
        self.zoom.cfg.pop("custo_usd")
        for ruim in (None, -1, "x", float("nan"), 0.1):
            if ruim is not None:
                self.zoom.cfg["custo_usd"] = ruim
            with self.subTest(ruim=ruim), self.assertRaisesRegex(ErroProducao, "custo_usd = 0"):
                animadores(rt)
        self.zoom.cfg["custo_usd"] = 0
        self.pago.cfg = {"custo_usd_por_segundo": -1}  # sem custo válido: nem grátis, nem pago
        self.segundo.cfg = {}
        for misto in ({"custo_usd": 0.5, "custo_usd_por_segundo": -0.1}, {"custo_usd": "x"},
                      {"custo_usd": -1, "custo_usd_por_segundo": 2}):
            self.segundo.cfg = misto
            self.assertIsNone(animadores(rt)[2])
        self.segundo.cfg = {}
        self.assertEqual(animadores(rt), (["pago", "segundo", "ken_burns"], ["ken_burns"], None))

    def test_custo_negativo_em_qualquer_provedor_para_a_producao(self):
        for n, ruim in enumerate(({"custo_usd": -0.5}, {"custo_usd": 0.5, "custo_usd_por_segundo": -0.1},
                                  {"custo_usd": float("nan")}, {"custo_usd": "x"})):
            rt, loop = self.montar()
            self.img.cfg.update(ruim)
            with self.subTest(ruim=ruim), self.assertRaisesRegex(ErroGasto, "custo inválido"):
                self.produzir(rt, loop, pasta=self.d / str(n))
            self.assertEqual(self.img.pedidos, [])

    def test_pedido_de_clipe_com_custo_zero_e_recusado(self):
        with pasta_travada(self.pasta) as t:
            o = OrcamentoDoVideo(1.5, self.pasta, t)
            with self.assertRaisesRegex(ErroGasto, "custo zero"), o.pedido_de_ia("1"):
                o.registrar("pago", 0)

    def test_sem_animacao_gratis_recusa_no_comeco(self):
        rt, loop = self.montar()
        rt.cadeias["animar"] = ["pago", "segundo"]
        with self.assertRaisesRegex(ErroProducao, "custo_usd = 0"):
            self.produzir(rt, loop)
        self.assertEqual((self.redator.pedidos, registro(self.pasta)["gasto_usd"]), ([], 0))

    def test_config_do_produto_tem_animacao_gratis_declarada(self):
        import tomllib

        cfg = tomllib.loads(CONFIG_PADRAO.read_text(encoding="utf-8"))
        self.assertEqual(cfg["provedores"]["ken_burns"]["custo_usd"], 0)
        self.assertIn("ken_burns", cfg["tarefas"]["animar"]["cadeia"])

    def test_trava_perdida_ou_disco_cheio_param_em_qualquer_etapa(self):
        for etapa, provedor in (("juiz", "juiz"), ("imagem", "img"), ("voz", "voz"), ("clipe", "pago")):
            with self.subTest(etapa=etapa):
                rt, loop = self.montar()
                original = OrcamentoDoVideo.registrar

                def registrar(o, nome, valor, alvo=provedor):
                    if nome == alvo:
                        raise ErroGasto("parei antes de gastar")
                    return original(o, nome, valor)

                with mock.patch.object(OrcamentoDoVideo, "registrar", registrar), self.assertRaises(ErroGasto):
                    self.produzir(rt, loop, pasta=self.d / etapa)
                self.assertEqual({"juiz": self.juiz.pedidos, "voz": [None] * self.voz.chamadas, "img": self.img.pedidos,
                                  "pago": [None] * self.pago.chamadas}[provedor], [])

    def test_texto_do_post_nao_engole_o_erro_de_gasto(self):
        from torralles_studio.publicacao import gerar_texto

        rt = mock.Mock(cadeias={"post": []})
        rt.executar.side_effect = ErroGasto("parei")
        with self.assertRaises(ErroGasto):
            gerar_texto(rt, ROTEIRO, "chá verde")

    def test_imagem_volta_se_a_troca_for_interrompida(self):
        self.pasta.mkdir()
        img = self.pasta / "cena_01.png"
        img.write_bytes(b"original")
        nota = SimpleNamespace(sem_juiz=False, nota=20, juizes=["j"], aprovado=False, correcoes=[], problemas=[])
        for erro in (KeyboardInterrupt, ErroGasto, RuntimeError):
            with self.subTest(erro=erro), mock.patch.object(producao, "julgar_imagem", return_value=nota), \
                    mock.patch.object(producao.funcoes, "gerar_imagem", side_effect=erro), self.assertRaises(erro):
                producao._imagem_com_juiz(None, SimpleNamespace(avaliador=1), {"prompt_imagem": "x"}, img, 1,
                                          self.pasta, None, "9:16", "g", lambda t: None)
            self.assertEqual(img.read_bytes(), b"original")

    def test_video_de_banco_nao_toma_a_cena_1(self):
        for pronto, esperado in ((None, [2]), ("falta a chave", [1, 2])):
            with self.subTest(pronto=pronto):
                rt, loop = self.montar()
                self.pago.pronto = pronto
                procuradas = []

                def banco(rt_, bib, cena, *resto):
                    procuradas.append(ROTEIRO["cenas"].index(cena) + 1)
                    raise ErroProvedor("nada")

                with mock.patch.object(producao, "banco_de_video_pronto", return_value=True), \
                        mock.patch.object(producao, "_video_de_banco", banco):
                    self.produzir(rt, loop, pasta=self.d / str(pronto), biblioteca=mock.MagicMock(), trilha_auto=False,
                                  efeitos_auto=False)
                self.assertEqual(procuradas, esperado)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestPontaAPonta(ComPasta):
    """Montagem e zoom de verdade: 3 cenas, queda depois do pedido, retomada e voz nova."""

    real = True
    montar, produzir, animador = TestProduzir.montar, TestProduzir.produzir, TestProduzir.animador

    def test_video_de_verdade_com_um_pedido_so(self):
        rt, loop = self.montar(roteiro=ROTEIRO3)
        rel = self.produzir(rt, loop)
        self.assertEqual([self.animador(rel, n) for n in (1, 2, 3)], ["pago", "ken_burns", "ken_burns"])
        antes = hash_de(self.pasta / "cena_01.mp4")
        (self.pasta / "voz_01.mp3").unlink()
        rt, loop = self.montar(roteiro=ROTEIRO3)
        rel = self.produzir(rt, loop)
        self.assertEqual((self.pago.chamadas, hash_de(self.pasta / "cena_01.mp4")), (0, antes))
        self.assertGreater(Path(rel["video"]).stat().st_size, 10000)
        self.assertEqual(rel["medidas"]["resolucao"], "1080x1920")


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestBordas(ComPasta):
    def test_produzir_explica_e_nao_gasta_com_pasta_em_uso_ou_registro_ruim(self):
        from torralles_studio.__main__ import main

        cfg = self.d / "c.toml"
        texto = Path(CONFIG_PADRAO).read_text(encoding="utf-8")
        cfg.write_text(texto.replace('"dados/torralles.db"', f'"{(self.d / "b.db").as_posix()}"'), encoding="utf-8")
        args = ["--config", str(cfg), "produzir", "chá verde", "-o", str(self.pasta)]
        with mock.patch("torralles_studio.producao.produzir_video") as fazer:
            with pasta_travada(self.pasta):
                erro = io.StringIO()
                with contextlib.redirect_stderr(erro):
                    self.assertEqual(main(args), 1)
                self.assertIn("outra produção", erro.getvalue())
            (self.pasta / "gasto.json").write_text("{", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 1)
            fazer.assert_not_called()

    def test_produzir_usa_o_orcamento_da_pasta(self):
        from torralles_studio.__main__ import main

        cfg = self.d / "c.toml"
        texto = Path(CONFIG_PADRAO).read_text(encoding="utf-8")
        cfg.write_text(texto.replace('"dados/torralles.db"', f'"{(self.d / "b.db").as_posix()}"'), encoding="utf-8")
        visto = {}

        def falso(rt, loop, tema, pasta, **kw):
            visto["o"] = rt.orcamento
            raise ErroProducao("fim do teste")

        with mock.patch("torralles_studio.producao.produzir_video", falso), contextlib.redirect_stderr(io.StringIO()):
            main(["--config", str(cfg), "produzir", "chá verde", "-o", str(self.pasta)])
        self.assertIsInstance(visto["o"], OrcamentoDoVideo)
        self.assertEqual(visto["o"].teto_usd, 1.5)

    def test_benchmark_refazer_nao_apaga_registro_nem_clipe(self):
        from torralles_studio import benchmark as bm
        from torralles_studio.__main__ import comando_benchmark_produzir

        trabalho = self.d / "A" / "_studio"
        trabalho.mkdir(parents=True)
        (trabalho / "gasto.json").write_text('{"gasto_usd": 0.5, "pedidos_ia": {"1": {}}}', encoding="utf-8")
        (trabalho / "cena_01.mp4").write_bytes(b"clipe")
        (self.d / "A" / f"{bm.ESTUDIO}.mp4").write_bytes(b"v")
        visto = {}

        def falso(rt, loop, tema, pasta, **kw):
            visto.update(refazer=kw["refazer_roteiro"], o=rt.orcamento)
            raise ErroGasto("parei")

        args = SimpleNamespace(briefing=["A"], refazer=True, config=None, sem_pesquisa=True)
        with mock.patch("torralles_studio.producao.produzir_video", falso), \
                mock.patch("torralles_studio.config.carregar_biblioteca"), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(comando_benchmark_produzir(args, self.d), 1)
        self.assertTrue(visto["refazer"])
        self.assertEqual((trabalho / "anterior" / f"01-{bm.ESTUDIO}.mp4").read_bytes(), b"v")  # nada é apagado
        self.assertAlmostEqual(visto["o"].teto_usd, 1.0)
        self.assertEqual((trabalho / "cena_01.mp4").read_bytes(), b"clipe")
        self.assertAlmostEqual(registro(trabalho)["gasto_usd"], 0.5)

    def test_benchmark_refazer_continua_de_onde_parou_e_soma_o_custo(self):
        from torralles_studio import benchmark as bm
        from torralles_studio.__main__ import comando_benchmark_produzir

        trabalho = self.d / "A" / "_studio"
        trabalho.mkdir(parents=True)
        (trabalho / "gasto.json").write_text('{"gasto_usd": 0, "pedidos_ia": {}}', encoding="utf-8")
        (trabalho / "roteiro.json").write_text("velho", encoding="utf-8")
        (self.d / "A" / f"{bm.ESTUDIO}.mp4").write_bytes(b"antigo")
        (self.d / "A" / f"{bm.ESTUDIO}.json").write_text('{"custo_usd": 9}', encoding="utf-8")
        pedidos, passo = [], []

        def falso(rt, loop, tema, pasta, **kw):
            pedidos.append(kw["refazer_roteiro"])
            rt.orcamento.registrar("x", 0.1)
            passo.append(1)
            if len(passo) == 1:
                raise ErroProducao("caiu antes do roteiro novo")
            (Path(pasta) / "roteiro.json").write_text("novo", encoding="utf-8")
            if len(passo) == 2:
                raise ErroProducao("caiu depois do roteiro novo")
            video = Path(pasta) / "video_final.mp4"
            video.write_bytes(b"novo")
            return {"custo_usd": 0.1, "tempo_s": 1, "aprovado": True, "video": str(video), "etapas": []}

        def rodar(refazer):
            args = SimpleNamespace(briefing=["A"], refazer=refazer, config=None, sem_pesquisa=True)
            with mock.patch("torralles_studio.producao.produzir_video", falso), \
                    mock.patch("torralles_studio.config.carregar_biblioteca"), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                return comando_benchmark_produzir(args, self.d)

        self.assertEqual([rodar(True), rodar(False), rodar(True)], [1, 1, 0])
        self.assertEqual(pedidos, [True, True, False])  # só refaz o roteiro enquanto ele é o antigo
        dados = json.loads((self.d / "A" / f"{bm.ESTUDIO}.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(dados["custo_usd"], 0.3)  # as execuções que falharam contam
        self.assertEqual((trabalho / "anterior" / f"01-{bm.ESTUDIO}.mp4").read_bytes(), b"antigo")
        self.assertFalse((trabalho / bm.REFAZENDO).exists())
        self.assertEqual((self.d / "A" / f"{bm.ESTUDIO}.mp4").read_bytes(), b"novo")
        self.assertEqual([rodar(False), len(pedidos)], [0, 3])  # pronto: não refaz sem pedir

    def test_video_avulso_continua_com_a_cadeia_inteira(self):
        from torralles_studio.funcoes import gerar_video

        pago = Clipe(acao=lambda s: (_ for _ in ()).throw(ErroProvedor("HTTP 503", status=503, temporario=True)))
        segundo = Clipe("segundo", acao=lambda s: s)
        rt = Roteador({"pago": pago, "segundo": segundo}, {"animar": ["pago", "segundo"]}, dormir=lambda s: None,
                      repeticoes=1, orcamento=Orcamento(5))
        r = gerar_video(rt, "i.png", "p", "s.mp4")
        self.assertEqual((r.provedor, pago.chamadas, segundo.chamadas), ("segundo", 2, 1))

    def test_modulo_nao_tem_mais_o_orcamento_antigo(self):
        from torralles_studio import servico

        self.assertFalse(hasattr(servico, "OrcamentoDoPedido"))
        self.assertIs(servico.OrcamentoDoVideo, gasto.OrcamentoDoVideo)


if __name__ == "__main__":
    unittest.main()
