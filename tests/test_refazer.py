"""K44 (spec 21): refazer pelo painel só o item com alteração pedida, sem pagar de novo o resto."""

from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_painel import BaseePainel, _pedir
from tests.test_producao import ROTEIRO, Imagem, Texto, Voz, _ff
from torralles_studio.banco import Banco
from torralles_studio.painel import ErroPainel
from torralles_studio.refazer import ErroRefazer, atender, estimativa, pendentes, preparar, texto_entre_aspas

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _pasta(raiz):
    pasta = Path(raiz) / "cha"
    pasta.mkdir()
    (pasta / "roteiro.json").write_text(json.dumps({"tema": "chá verde", "duracao": 8, "proporcao": "9:16",
                                                    "roteiro": json.loads(json.dumps(ROTEIRO))}, ensure_ascii=False),
                                        encoding="utf-8")
    for nome in ("cena_01.png", "cena_02.png"):
        (pasta / nome).write_bytes(PNG)
    for nome in ("cena_01.mp4", "cena_02.mp4", "voz_01.mp3", "voz_02.mp3", "video_final.mp4", "capa.jpg",
                 "post.txt", "post.json"):
        (pasta / nome).write_bytes(b"x")
    (pasta / "fotos.json").write_text(json.dumps({"2": {"fonte": "Pexels", "video_banco": True}}), encoding="utf-8")
    (pasta / "trilha.json").write_text(json.dumps({"tema": "chá verde", "arquivo": "m.mp3",
                                                   "ativo": {"hash": "a" * 64}}), encoding="utf-8")
    (pasta / "vozes.json").write_text(json.dumps({"1": "edge", "2": "kokoro"}), encoding="utf-8")
    antigo = 1_700_000_000
    os.utime(pasta / "roteiro.json", (antigo, antigo))
    return pasta


def _roteiro(pasta):
    return json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))["roteiro"]


class TestPreparar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = _pasta(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def antigos(self):
        return sorted(p.name for p in (self.pasta / "antigos").rglob("*") if p.is_file())

    def test_cena_guarda_antigos_e_grava_correcao(self):
        ajustes, g = preparar(self.pasta, [("cena_02", "sem pessoas, só a xícara")])
        self.assertEqual(ajustes["cenas"], [2])
        self.assertEqual(_roteiro(self.pasta)["cenas"][1]["correcao"], "sem pessoas, só a xícara")
        self.assertEqual(self.antigos(), ["cena_02.mp4", "cena_02.png", "video_final.mp4"])
        for nome in ("cena_01.png", "cena_01.mp4", "voz_02.mp3", "capa.jpg"):  # o resto fica
            self.assertTrue((self.pasta / nome).is_file(), nome)
        self.assertNotIn("2", json.loads((self.pasta / "fotos.json").read_text(encoding="utf-8")))
        # a data do roteiro não muda: o post não é escrito de novo sem ninguém pedir
        self.assertEqual(int((self.pasta / "roteiro.json").stat().st_mtime), 1_700_000_000)

    def test_cena_1_guarda_o_clipe_pela_regra_do_k19a(self):
        preparar(self.pasta, [("cena_01", "mais luz")])
        self.assertTrue((self.pasta / "antigos" / "cena_01_01.mp4").is_file())
        self.assertFalse((self.pasta / "cena_01.mp4").exists())

    def test_voz_com_aspas_troca_a_fala(self):
        ajustes, _ = preparar(self.pasta, [("voz_01", '"Chá verde tem catequinas." mais devagar')])
        self.assertEqual(_roteiro(self.pasta)["cenas"][0]["narracao"], "Chá verde tem catequinas.")
        self.assertEqual(ajustes["vozes"], {1: []})
        self.assertIn("voz_01.mp3", self.antigos())
        # a fala mudou: o roteiro ganha data nova (o post acompanha a narração)
        self.assertGreater((self.pasta / "roteiro.json").stat().st_mtime, 1_700_000_000 + 10)

    def test_voz_sem_aspas_evita_a_voz_anterior(self):
        ajustes, _ = preparar(self.pasta, [("voz_02", 'a palavra "chá" saiu robótica')])
        self.assertEqual(ajustes["vozes"], {2: ["kokoro"]})
        self.assertEqual(_roteiro(self.pasta)["cenas"][1]["narracao"], ROTEIRO["cenas"][1]["narracao"])

    def test_voz_desconhecida_sem_fala_nova_e_recusada(self):  # vídeo de antes do K44: sairia a mesma voz
        (self.pasta / "vozes.json").unlink()
        with self.assertRaisesRegex(ErroRefazer, "não sei qual voz"):
            preparar(self.pasta, [("voz_01", "outra voz")])
        self.assertTrue((self.pasta / "voz_01.mp3").is_file())

    def test_trilha_depois_de_tentativa_que_parou(self):  # o hash a evitar vem de antigos/
        preparar(self.pasta, [("trilha", "animada demais")])
        self.assertFalse((self.pasta / "trilha.json").exists())
        ajustes, _ = preparar(self.pasta, [("trilha", "animada demais")])
        self.assertEqual(ajustes["trilha_evitar"], ["a" * 64])

    def test_correcao_longa_e_cortada(self):
        preparar(self.pasta, [("cena_02", "x" * 1500)])
        self.assertEqual(len(_roteiro(self.pasta)["cenas"][1]["correcao"]), 300)

    def test_opcoes_de_pasta_antiga_nao_ligam_o_que_estava_desligado(self):
        from torralles_studio.refazer import opcoes_da_producao

        (self.pasta / "relatorio.json").write_text(json.dumps({"etapas": [{"etapa": "cena 1: voz"}], "trilha": None,
                                                               "efeitos": []}), encoding="utf-8")
        o = opcoes_da_producao(self.pasta)
        self.assertEqual({k: o[k] for k in ("trilha", "trilha_auto", "efeitos_auto", "publicacao", "juiz_imagem",
                                            "conferir_voz")},
                         {"trilha": None, "trilha_auto": False, "efeitos_auto": False, "publicacao": False,
                          "juiz_imagem": False, "conferir_voz": False})
        musica = self.pasta / "minha.mp3"
        musica.write_bytes(b"x")
        (self.pasta / "montagem.json").write_text(json.dumps({"trilha": {"arquivo": str(musica), "bpm": 90}}),
                                                 encoding="utf-8")
        self.assertEqual((opcoes_da_producao(self.pasta)["trilha"], opcoes_da_producao(self.pasta)["bpm"]),
                         (str(musica), 90))  # veio de --trilha: continua a mesma música
        self.assertFalse(opcoes_da_producao(self.pasta)["sonoplastia_auto"])  # K49: pasta antiga não liga os sons
        (self.pasta / "relatorio.json").write_text(json.dumps({"etapas": [], "sonoplastia": [{"cena": 1}]}),
                                                   encoding="utf-8")
        self.assertTrue(opcoes_da_producao(self.pasta)["sonoplastia_auto"])
        (self.pasta / "opcoes.json").write_text(json.dumps({"publicacao": True}), encoding="utf-8")
        self.assertEqual(opcoes_da_producao(self.pasta), {"publicacao": True})

    def test_trilha_capa_e_post(self):
        ajustes, _ = preparar(self.pasta, [("trilha", "animada demais"), ("capa", '"Chá sem mitos" com a cena 2'),
                                           ("post", "mais curto")])
        self.assertEqual(ajustes["trilha_evitar"], ["a" * 64])
        self.assertEqual(json.loads((self.pasta / "capa.json").read_text(encoding="utf-8")),
                         {"titulo": "Chá sem mitos", "cena": 2})
        self.assertEqual(ajustes["post_pedido"], "mais curto")
        self.assertEqual(self.antigos(), ["capa.jpg", "post.json", "post.txt", "trilha.json", "video_final.mp4"])

    def test_pedido_invalido_nao_mexe_em_nada(self):
        for pedidos, trecho in (([("video", "tudo")], "não sei refazer"), ([("cena_09", "x")], "2 cenas"),
                                ([("cena_01", "  ")], "comentário"), ([("capa", "mais bonita")], "entre aspas"),
                                ([("cena_01", "ok"), ("../x", "y")], "não sei refazer")):
            with self.subTest(pedidos=pedidos), self.assertRaisesRegex(ErroRefazer, trecho):
                preparar(self.pasta, pedidos)
        self.assertFalse((self.pasta / "antigos").exists())
        self.assertNotIn("correcao", _roteiro(self.pasta)["cenas"][0])

    def test_nunca_sobrescreve_em_antigos(self):
        _, g = preparar(self.pasta, [("post", "curto")])
        (self.pasta / "post.txt").write_bytes(b"y")
        g.guardar("post.txt")
        self.assertEqual(sorted(p.name for p in g.destino.iterdir() if p.name.startswith("post")),
                         ["post.json", "post.txt", "post_2.txt"])

    def test_ajudantes(self):
        self.assertEqual(texto_entre_aspas("“Olá, mundo”, por favor"), "Olá, mundo")
        self.assertIsNone(texto_entre_aspas("sem aspas"))
        self.assertIsNone(texto_entre_aspas('tire "mitos" do título'))  # observação, não texto novo
        from torralles_studio.refazer import _cena_citada
        self.assertIsNone(_cena_citada('"A cena 2 do chá"'))  # "cena 2" dentro do título não conta
        self.assertEqual(_cena_citada('"Chá" com a cena 2'), 2)
        self.assertEqual(estimativa(["cena_01", "voz_02", "trilha", "capa", "post"]), 0.05)
        revs = [{"item": "cena_01", "decisao": "alterar", "comentario": "b", "atendida": 0},
                {"item": "cena_01", "decisao": "alterar", "comentario": "a", "atendida": 0},
                {"item": "cena_02", "decisao": "aprovado", "comentario": None, "atendida": 0},
                {"item": "cena_02", "decisao": "alterar", "comentario": "c", "atendida": 0},
                {"item": "video", "decisao": "alterar", "comentario": "d", "atendida": 0},
                {"item": "post", "decisao": "refeito", "comentario": None, "atendida": 0},
                {"item": "post", "decisao": "alterar", "comentario": "e", "atendida": 1}]
        self.assertEqual(pendentes(revs), [("cena_01", "b")])  # a mais nova vale; aprovado e atendida saem


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestAtender(unittest.TestCase):
    """atender(): pendências do banco → preparar → produção (falsa) → atendida + 'refeito' no histórico."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = _pasta(self.tmp.name)
        self.db = Path(self.tmp.name) / "t.db"
        self.chamadas = []
        cfg = {"montagem": {"preset": "ultrafast"}}
        for alvo, valor in (("carregar_roteador", lambda *_a, **_k: SimpleNamespace(
                                orcamento=SimpleNamespace(teto_usd=1.5), aviso=None)),
                            ("carregar_loop", lambda *_a, **_k: None),
                            ("carregar_biblioteca", lambda *_a, **_k: None),
                            ("carregar_config", lambda *_a, **_k: cfg)):
            p = mock.patch(f"torralles_studio.config.{alvo}", valor)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def produzir(self, roteador, loop, tema, pasta, **kw):
        self.chamadas.append({"tema": tema, "orcamento": roteador.orcamento, **kw})
        return {"video": str(Path(pasta) / "video_final.mp4"), "aprovado": True, "problemas": [], "custo_usd": 0.004}

    def test_atende_pendentes_e_marca(self):
        with Banco(self.db) as b:
            b.registrar_revisao("cha", "cena_02", "alterar", "sem pessoas")
            b.registrar_revisao("cha", "video", "alterar", "geral")  # não é refeito aqui
        (self.pasta / "opcoes.json").write_text(json.dumps({"sonoplastia_auto": True}), encoding="utf-8")
        rel, itens = atender(self.pasta, "cha", self.db, produzir=self.produzir)
        self.assertEqual(itens, ["cena_02"])
        c = self.chamadas[0]
        self.assertTrue(c["sonoplastia_auto"])  # K49: refazer usa as mesmas opções
        self.assertEqual((c["tema"], c["duracao"], c["proporcao"], c["ajustes"]["cenas"]), ("chá verde", 8, "9:16", [2]))
        self.assertIsNotNone(rel["antigos"])
        with Banco(self.db) as b:
            revs = b.revisoes("cha")
        self.assertEqual(revs[0]["decisao"], "refeito")
        self.assertTrue(next(r for r in revs if r["item"] == "cena_02" and r["decisao"] == "alterar")["atendida"])
        self.assertFalse(next(r for r in revs if r["item"] == "video")["atendida"])
        self.assertEqual(pendentes(revs), [])
        with self.assertRaisesRegex(ErroRefazer, "nenhum pedido"):
            atender(self.pasta, "cha", self.db, produzir=self.produzir)

    def test_linha_de_comando_registra_com_comentario(self):
        rel, itens = atender(self.pasta, "cha", self.db, item="post", comentario="mais curto", produzir=self.produzir)
        self.assertEqual((itens, self.chamadas[0]["ajustes"]["post_pedido"]), (["post"], "mais curto"))
        # a pasta não tinha publicação no relatório: pedir o post liga a publicação só nesta rodada
        self.assertTrue(self.chamadas[0]["publicacao"])
        self.assertFalse(self.chamadas[0]["trilha_auto"])
        self.assertIsNone(self.chamadas[0]["conferir_voz"])
        with self.assertRaisesRegex(ErroRefazer, "--item"):
            atender(self.pasta, "cha", self.db, comentario="x", produzir=self.produzir)

    def test_pedido_feito_durante_o_refazer_continua_pendente(self):
        def produzir(*a, **kw):
            with Banco(self.db) as b:  # o Diego comenta de novo enquanto roda
                b.registrar_revisao("cha", "cena_02", "alterar", "e mais luz")
            return self.produzir(*a, **kw)

        with Banco(self.db) as b:
            b.registrar_revisao("cha", "cena_02", "alterar", "sem pessoas")
        atender(self.pasta, "cha", self.db, produzir=produzir)
        with Banco(self.db) as b:
            self.assertEqual(pendentes(b.revisoes("cha")), [("cena_02", "e mais luz")])

    def test_pedido_da_fila_e_recusado(self):
        pasta = Path(self.tmp.name) / "pedidos" / "stu_abcd1234"
        pasta.parent.mkdir()
        shutil.copytree(self.pasta, pasta)
        with self.assertRaisesRegex(ErroRefazer, "pedido da fila"):
            atender(pasta, "stu_abcd1234", self.db, item="post", comentario="curto", produzir=self.produzir)
        self.assertTrue((pasta / "post.txt").is_file())

    def test_pasta_em_uso_recusa_sem_mexer(self):
        from torralles_studio.gasto import ErroGasto, travar

        with Banco(self.db) as b:
            b.registrar_revisao("cha", "cena_01", "alterar", "mais luz")
        trava = travar(self.pasta)
        try:
            with self.assertRaisesRegex(ErroGasto, "outra produção"):
                atender(self.pasta, "cha", self.db, produzir=self.produzir)
        finally:
            trava.soltar()
        self.assertTrue((self.pasta / "cena_01.png").is_file())  # nada foi mexido
        with Banco(self.db) as b:
            self.assertEqual(pendentes(b.revisoes("cha")), [("cena_01", "mais luz")])


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestPainelRefazer(BaseePainel):
    def setUp(self):
        super().setUp()
        self.rodados = []
        self.painel.rodar = lambda alvo: (self.rodados.append(alvo), alvo())
        self.chamadas = []

        def produzir(roteador, loop, tema, pasta, **kw):
            self.chamadas.append(kw["ajustes"])
            return {"video": "v.mp4", "aprovado": True, "problemas": [], "custo_usd": 0.0}

        self.painel.produzir = produzir
        for alvo, valor in (("carregar_roteador", lambda *_a, **_k: SimpleNamespace(
                                orcamento=SimpleNamespace(teto_usd=1.5), aviso=None)),
                            ("carregar_loop", lambda *_a, **_k: None),
                            ("carregar_biblioteca", lambda *_a, **_k: None),
                            ("carregar_config", lambda *_a, **_k: {})):
            p = mock.patch(f"torralles_studio.config.{alvo}", valor)
            p.start()
            self.addCleanup(p.stop)

    def test_refazer_pelo_painel(self):
        d = self.painel.projeto("cha-verde")
        self.assertEqual(d["refazer"]["pendentes"], [])
        with self.assertRaisesRegex(ErroPainel, "nada para refazer"):
            self.painel.refazer("cha-verde", {})
        self.painel.revisar("cha-verde", {"item": "voz_01", "decisao": "alterar", "comentario": "outra voz"})
        self.painel.revisar("cha-verde", {"item": "cena_02", "decisao": "alterar", "comentario": "mais luz"})
        d = self.painel.projeto("cha-verde")
        self.assertEqual((d["refazer"]["pendentes"], d["refazer"]["estimativa_usd"]), (["cena_02", "voz_01"], 0.04))
        r = self.painel.refazer("cha-verde", {"item": "cena_02"})
        self.assertEqual((r["estado"], r["itens"]), ("refazendo", ["cena_02"]))
        self.assertEqual(self.chamadas[0]["cenas"], [2])
        d = self.painel.projeto("cha-verde")
        self.assertEqual(d["refazer"]["trabalho"]["estado"], "pronto")
        self.assertEqual(d["refazer"]["pendentes"], ["voz_01"])
        self.assertEqual(d["decisoes"]["cena_02"]["decisao"], "refeito")
        self.assertEqual(d["alteracoes_pendentes"], 1)

    def test_recusas(self):
        with self.assertRaisesRegex(ErroPainel, "item inválido"):
            self.painel.refazer("cha-verde", {"item": "../video"})
        with self.assertRaisesRegex(ErroPainel, "projeto inválido"):
            self.painel.refazer("..", {})
        self.painel.revisar("cha-verde", {"item": "cena_01", "decisao": "alterar", "comentario": "x"})
        self.painel.trabalhos["cha-verde"] = {"estado": "refazendo", "itens": ["cena_01"]}
        with self.assertRaisesRegex(ErroPainel, "já estou refazendo"):
            self.painel.refazer("cha-verde", {})

    def test_erro_fica_na_tela_e_o_pedido_continua_pendente(self):
        def quebra(*_a, **_k):
            raise RuntimeError("falhou com chave sk-abcdefghijklmnopqrstuvwxyz123456")

        self.painel.produzir = quebra
        self.painel.revisar("cha-verde", {"item": "post", "decisao": "alterar", "comentario": "curto"})
        self.painel.refazer("cha-verde", {})
        t = self.painel.projeto("cha-verde")["refazer"]
        self.assertEqual(t["trabalho"]["estado"], "erro")
        self.assertNotIn("abcdefghijklmnop", t["trabalho"]["mensagem"])
        self.assertEqual(t["pendentes"], ["post"])

    def test_pedido_da_fila_e_recusado_no_painel(self):
        pasta = self.saidas / "pedidos" / "stu_abcd1234"
        pasta.parent.mkdir(exist_ok=True)
        shutil.copytree(self.saidas / "cha-verde", pasta)
        with self.assertRaisesRegex(ErroPainel, "pedido da fila"):
            self.painel.refazer("stu_abcd1234", {})
        with Banco(self.banco) as b:
            b.registrar_revisao("stu_abcd1234", "post", "alterar", "curto")
            revs = b.revisoes("stu_abcd1234")
        self.assertEqual(self.painel._estado_refazer("stu_abcd1234", pasta, revs)["pendentes"], [])  # sem botão

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
    def test_rota_http_com_protecoes(self):
        import threading

        from torralles_studio.servidor import criar_servidor_http

        http = criar_servidor_http(self.servico, porta=0, token="segredo-de-teste", painel=self.painel)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        url = f"http://127.0.0.1:{http.server_address[1]}/painel/api/projetos/cha-verde/refazer"
        self.painel.revisar("cha-verde", {"item": "post", "decisao": "alterar", "comentario": "curto"})
        self.assertEqual(_pedir(url, "POST", {})[0], 401)  # sem token
        cab = {"Content-Type": "application/json", "Authorization": "Bearer segredo-de-teste"}
        self.assertEqual(_pedir(url, "POST", {"item": "../x"}, cab)[0], 400)
        codigo, _, corpo = _pedir(url, "POST", {}, cab)
        self.assertEqual((codigo, json.loads(corpo)["itens"]), (202, ["post"]))
        self.assertEqual(_pedir(url, "POST", {}, cab)[0], 409)  # nada mais pendente
        self.assertEqual(self.chamadas[0]["post_pedido"], "curto")

    def test_item_novo_de_revisao(self):
        for item in ("voz_01", "trilha"):
            self.assertTrue(self.painel.revisar("cha-verde", {"item": item, "decisao": "aprovado"})["ok"])


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
class TestProducaoComAjustes(unittest.TestCase):
    """De ponta a ponta com provedores falsos: só o item pedido é refeito, o resto sai reaproveitado e de graça."""

    def setUp(self):
        sem_whisper = mock.patch("torralles_studio.percepcao.whisper_disponivel", return_value=False)
        sem_whisper.start()
        self.addCleanup(sem_whisper.stop)

    def montar(self, roteiros=None, post=None):
        from torralles_studio.config import carregar_config
        from torralles_studio.loop import LoopCorrecao
        from torralles_studio.provedores.video import KenBurnsVideo
        from torralles_studio.qualidade import Avaliador
        from torralles_studio.roteador import Roteador
        from torralles_studio.seguranca import Orcamento

        crit = ["gancho", "precisao", "aderencia", "clareza", "ritmo", "cta"]
        juiz = json.dumps({"criterios": {c: {"evidencia": "ok", "nota": 85} for c in crit}, "problemas": []})
        self.redator = Texto("redator", roteiros if roteiros is not None else [json.dumps(ROTEIRO)], "deepseek")
        self.post = Texto("post", post or [], "deepseek")
        self.img, self.voz, self.voz2 = Imagem(), Voz(), Voz()
        self.voz2.nome = "voz2"
        provs = {"redator": self.redator, "juiz": Texto("juiz", [juiz] * 3, "anthropic"), "img": self.img,
                 "voz": self.voz, "voz2": self.voz2, "post": self.post,
                 "ken_burns": KenBurnsVideo("ken_burns", {"fps": 25, "custo_usd": 0})}
        cadeias = {"roteiro": ["redator"], "juiz": ["juiz"], "imagem": ["img"], "voz": ["voz", "voz2"],
                   "video": ["ken_burns"], "post": ["post"]}
        rt = Roteador(provs, cadeias, dormir=lambda s: None, orcamento=Orcamento(1.5))
        return rt, LoopCorrecao(rt, Avaliador(rt, carregar_config()["avaliacao"]))

    def test_so_a_cena_e_a_voz_pedidas_sao_refeitas(self):
        from torralles_studio.producao import produzir_video

        post = json.dumps({"titulo": "Chá verde", "descricao": "Antioxidantes. Siga para mais.", "hashtags": ["#cha"]})
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d) / "v"
            produzir_video(*self.montar(post=[post]), "chá verde", pasta, duracao=8,
                           cfg_montagem={"preset": "ultrafast"})
            self.assertEqual(json.loads((pasta / "vozes.json").read_text(encoding="utf-8")), {"1": "voz", "2": "voz"})
            antes = {n: (pasta / n).read_bytes() for n in ("cena_01.png", "cena_01.mp4", "voz_02.mp3")}

            ajustes, g = preparar(pasta, [("cena_02", "sem pessoas"), ("voz_01", "voz robótica"),
                                          ("capa", '"Chá sem mitos"'), ("post", "mais curto")])
            rt, loop = self.montar(roteiros=[], post=[post])
            rel = produzir_video(rt, loop, "chá verde", pasta, duracao=8, cfg_montagem={"preset": "ultrafast"},
                                 ajustes=ajustes)
            self.assertTrue(Path(rel["video"]).is_file())
            self.assertEqual(len(self.img.pedidos), 1)  # só a cena 2, com a correção
            self.assertIn("sem pessoas", self.img.pedidos[0]["prompt"])
            self.assertEqual((self.voz.chamadas, self.voz2.chamadas), (0, 1))  # outra voz na cena 1
            self.assertEqual(json.loads((pasta / "vozes.json").read_text(encoding="utf-8"))["1"], "voz2")
            refeitas = {e["etapa"] for e in rel["etapas"] if not e["reaproveitado"]}
            self.assertEqual(refeitas, {"cena 1: voz", "cena 1: vídeo", "cena 2: imagem", "cena 2: vídeo"})
            for nome, dados in antes.items():
                if nome != "cena_01.mp4":  # a voz nova da cena 1 pede o movimento de novo (outra duração)
                    self.assertEqual((pasta / nome).read_bytes(), dados, nome)
            self.assertIn("mais curto", self.post.pedidos[-1]["prompt"])
            self.assertEqual(json.loads((pasta / "capa.json").read_text(encoding="utf-8"))["titulo"], "Chá sem mitos")
            self.assertTrue((pasta / "capa.jpg").is_file())
            self.assertTrue((g.destino / "video_final.mp4").is_file())

    def test_trilha_evita_a_recusada(self):
        from torralles_studio.biblioteca import Biblioteca
        from torralles_studio.trilha import escolher_trilha

        with tempfile.TemporaryDirectory() as d, Banco(Path(d) / "b.db") as banco:
            bib = Biblioteca(Path(d) / "bib", banco)
            ativos = []
            for i, f in enumerate((220, 330)):
                m = Path(d) / f"m{i}.mp3"
                _ff("-f", "lavfi", "-i", f"sine=f={f}:d=6", str(m))
                ativos.append(bib.adicionar(m, "cc-by", "Openverse", autor="A", link="https://exemplo.org/m",
                                            tags=["trilha", "curioso"], titulo=f"m{i}"))
            roteiro = {"cenas": [{"clima": "curioso"}, {"clima": "curioso"}]}
            primeira = escolher_trilha(None, bib, roteiro, 8)["ativo"]["hash"]
            outra = escolher_trilha(None, bib, roteiro, 8, evitar=[primeira])["ativo"]["hash"]
            self.assertNotEqual(primeira, outra)
            self.assertIn(outra, {a["hash"] for a in ativos})


if __name__ == "__main__":
    unittest.main()
