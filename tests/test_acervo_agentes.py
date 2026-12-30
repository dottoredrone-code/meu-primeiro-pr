from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import contextlib
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from torralles_studio import acervo
from torralles_studio.banco import Banco
from torralles_studio.biblioteca import Biblioteca


def _medir(arq, tipo):
    return {"duracao_s": 30.0 if "longa" in arq.name else 4.0, "energia": 0.2 if "calm" in arq.name else 0.8}


class _Base(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.d = Path(self._d.name)
        (self.d / "dados").mkdir()
        self.banco = Banco(self.d / "dados" / "b.db").__enter__()
        self.bib = Biblioteca(self.d / "dados" / "biblioteca", self.banco)
        entrada = self.d / "entrada"
        (entrada / "trilhas").mkdir(parents=True)
        (entrada / "fundo").mkdir()
        (entrada / "trilhas" / "calm-piano-longa.mp3").write_bytes(b"trilha calma")
        (entrada / "trilhas" / "epic-drums.mp3").write_bytes(b"trilha epica")
        (entrada / "fundo" / "Chuva na janela.mp3").write_bytes(b"chuva")
        self.trilhas, _ = acervo.importar_pasta(self.bib, entrada / "trilhas", "trilha", "pixabay", "Pixabay",
                                                medir_arquivo=_medir)
        self.fundo, _ = acervo.importar_pasta(self.bib, entrada / "fundo", "ambiente", "cc-by", "Freesound",
                                              autor="Fulana", link="https://freesound.org/s/1/",
                                              medir_arquivo=_medir)
        self.calma = next(a for a in self.trilhas if "calm" in a["titulo"])
        self.chuva = self.fundo[0]

    def tearDown(self):
        self.banco.__exit__(None, None, None)
        self._d.cleanup()


class TestUsar(_Base):
    def test_copia_com_nome_legivel_e_credito(self):
        destino = self.d / "motion" / "public" / "sons"
        r = acervo.usar(self.bib, self.chuva["hash"][:12], destino)
        self.assertTrue(r["copiado"])
        self.assertEqual(Path(r["arquivo"]).name, "chuva-na-janela.mp3")
        self.assertEqual(Path(r["arquivo"]).read_bytes(), b"chuva")
        creditos = (destino / "creditos.txt").read_text("utf-8")
        self.assertIn("chuva-na-janela.mp3: Chuva na janela — por Fulana — CC BY — Freesound — "
                      "https://freesound.org/s/1/ — crédito obrigatório", creditos)
        de_novo = acervo.usar(self.bib, self.chuva["hash"], destino)  # mesmo arquivo: não copia nem repete
        self.assertFalse(de_novo["copiado"])
        self.assertEqual((destino / "creditos.txt").read_text("utf-8").count("Chuva na janela"), 1)
        r2 = acervo.usar(self.bib, self.calma["hash"], destino)
        self.assertIn("crédito opcional", r2["credito"])

    def test_creditos_em_outra_codificacao_nao_impede_o_credito(self):
        destino = self.d / "proj"
        destino.mkdir()
        (destino / "creditos.txt").write_bytes("Música antiga — cp1252\n".encode("cp1252"))
        acervo.usar(self.bib, self.chuva["hash"], destino)
        self.assertIn(b"Chuva na janela", (destino / "creditos.txt").read_bytes())

    def test_nunca_sobrescreve_outro_arquivo(self):
        destino = self.d / "proj"
        destino.mkdir()
        (destino / "chuva-na-janela.mp3").write_bytes(b"meu arquivo")
        r = acervo.usar(self.bib, self.chuva["hash"], destino)
        self.assertEqual(Path(r["arquivo"]).name, "chuva-na-janela_2.mp3")
        self.assertEqual((destino / "chuva-na-janela.mp3").read_bytes(), b"meu arquivo")

    def test_recusas(self):
        for ruim in ("", "abc", "z" * 12, "0" * 12):
            with self.assertRaises(acervo.ErroAcervo, msg=ruim):
                acervo.usar(self.bib, ruim, self.d / "proj")
        for dentro in (self.d / "dados" / "biblioteca" / "x", self.d / "dados" / "outra"):
            with self.assertRaises(acervo.ErroAcervo):
                acervo.usar(self.bib, self.chuva["hash"], dentro)
        arquivo = self.d / "um_arquivo"
        arquivo.write_text("x", encoding="utf-8")
        with self.assertRaises(acervo.ErroAcervo):
            acervo.usar(self.bib, self.chuva["hash"], arquivo)

    def test_hash_curto_ambiguo(self):
        orig = self.bib.con

        class Con:  # dois itens que começam com os mesmos 12 caracteres
            def execute(self, sql, params):
                return [{"hash": "a" * 64}, {"hash": "a" * 63 + "b"}]
        self.bib.con = Con()
        try:
            with mock.patch.object(self.bib, "obter", side_effect=lambda h, p=None: {"hash": h, "titulo": "x"}):
                with self.assertRaisesRegex(acervo.ErroAcervo, "mais de um"):
                    acervo.achar_por_hash(self.bib, "a" * 12)
        finally:
            self.bib.con = orig

    def test_comando_usar_e_json(self):
        from torralles_studio import __main__ as cli

        destino = self.d / "proj"
        with mock.patch("torralles_studio.config.carregar_biblioteca", return_value=self.bib):
            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                self.assertEqual(cli.main(["acervo", "usar", self.chuva["hash"][:12], "--para", str(destino),
                                           "--json"]), 0)
            self.assertEqual(Path(json.loads(saida.getvalue())["arquivo"]).name, "chuva-na-janela.mp3")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["acervo", "usar", self.chuva["hash"][:12]]), 1)  # sem --para
                self.assertEqual(cli.main(["acervo", "buscar", "--para", str(destino)]), 1)


class TestBuscaParaAgentes(_Base):
    def test_filtros_e_resumo(self):
        itens = acervo.buscar_para_agentes(self.bib, {"tipo": "trilha", "duracao": 20})
        self.assertEqual(itens[0]["titulo"], "calm-piano-longa")  # cobre os 20 s
        self.assertTrue(Path(itens[0]["arquivo"]).is_file())
        self.assertEqual(itens[0]["licenca"], "pixabay")
        self.assertEqual([i["titulo"] for i in acervo.buscar_para_agentes(self.bib, {"energia": "alta",
                                                                                     "tipo": "trilha"})],
                         ["epic-drums"])
        self.assertEqual(len(acervo.buscar_para_agentes(self.bib, {"palavras": "chuva"})), 1)

    def test_filtros_invalidos(self):
        for filtros in ({"tipo": "musica"}, {"duracao": "muito"}, {"duracao": -1}, {"duracao": True},
                        {"limite": "10"}, {"loop": "sim"}, {"palavras": [1]}, {"cor": "azul"}, {"clima": 3}):
            with self.assertRaises(acervo.ErroAcervo, msg=filtros):
                acervo.buscar_para_agentes(self.bib, filtros)
        self.assertLessEqual(len(acervo.buscar_para_agentes(self.bib, {"limite": 999})), acervo.LIMITE_AGENTES)


class TestServidor(_Base):
    def servico(self):
        d = self.d

        class Servico:
            config = None

            @staticmethod
            @contextlib.contextmanager
            def abrir_acervo():  # um banco por pedido: o servidor HTTP atende em outra thread
                with Banco(d / "dados" / "b.db") as banco:
                    yield Biblioteca(d / "dados" / "biblioteca", banco)
        return Servico()

    def test_mcp_buscar_midia(self):
        from torralles_studio.servidor import responder_mcp

        s = self.servico()
        lista = responder_mcp(s, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertIn("buscar_midia", {t["name"] for t in lista["result"]["tools"]})
        r = responder_mcp(s, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                              "params": {"name": "buscar_midia", "arguments": {"tipo": "ambiente"}}})
        self.assertFalse(r["result"]["isError"])
        itens = json.loads(r["result"]["content"][0]["text"])["itens"]
        self.assertEqual([i["titulo"] for i in itens], ["Chuva na janela"])
        r = responder_mcp(s, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                              "params": {"name": "buscar_midia", "arguments": {"clima": "triste"}}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("clima", json.loads(r["result"]["content"][0]["text"])["erro"])

    def test_http_v1_midia_com_protecao(self):
        from tests.test_painel import _pedir
        from torralles_studio.servidor import criar_servidor_http

        http = criar_servidor_http(self.servico(), porta=0, token="segredo-de-teste")
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        base = f"http://127.0.0.1:{http.server_address[1]}"
        self.assertEqual(_pedir(base + "/v1/midia?tipo=trilha")[0], 401)
        auth = {"Authorization": "Bearer segredo-de-teste"}
        codigo, _, corpo = _pedir(base + "/v1/midia?tipo=trilha&duracao=20&limite=1", cabecalhos=auth)
        self.assertEqual((codigo, [i["titulo"] for i in json.loads(corpo)["itens"]]), (200, ["calm-piano-longa"]))
        codigo, _, corpo = _pedir(base + "/v1/midia?palavra=chuva&palavra=janela", cabecalhos=auth)
        self.assertEqual(len(json.loads(corpo)["itens"]), 1)
        self.assertEqual(_pedir(base + "/v1/midia?energia=enorme", cabecalhos=auth)[0], 400)
        self.assertEqual(_pedir(base + "/v1/midia?limite=x", cabecalhos=auth)[0], 400)
        self.assertEqual(_pedir(base + "/v1/midia?" + "&".join(f"palavra=p{i}" for i in range(40)),
                                cabecalhos=auth)[0], 400)
        self.assertEqual(_pedir(base + "/v1/midia?" + "&".join(f"palavra=p{i}" for i in range(11)),
                                cabecalhos=auth)[0], 400)
        self.assertEqual(_pedir(base + "/v1/midia", cabecalhos={**auth, "Origin": "https://site.com"})[0], 403)


class TestPainel(_Base):
    def painel(self):
        from torralles_studio.painel import Painel

        (self.d / "saidas").mkdir(exist_ok=True)
        return Painel(self.d / "saidas", self.d / "dados" / "b.db", pasta_biblioteca=self.d / "dados" / "biblioteca")

    def test_filtros_do_acervo_e_medidas(self):
        p = self.painel()
        itens = p.biblioteca(acervo="trilha", energia="baixa")
        self.assertEqual([i["titulo"] for i in itens], ["calm-piano-longa"])
        self.assertEqual((itens[0]["acervo"], itens[0]["energia"], itens[0]["duracao_s"]), ("trilha", "baixa", 30.0))
        self.assertEqual([i["titulo"] for i in p.biblioteca(busca="drums", acervo="trilha")], ["epic-drums"])
        self.assertEqual(len(p.biblioteca(acervo="nada", clima="x", duracao="abc")), 3)  # inválidos são ignorados

    def test_corrigir_clima_e_energia(self):
        from torralles_studio.painel import ErroPainel

        p = self.painel()
        h = self.calma["hash"]
        tags = p.corrigir_midia(h, {"clima": "reflexivo"})["tags"]
        self.assertIn("clima-reflexivo", tags)
        self.assertIn("reflexivo", tags)  # trilha: o clima solto acompanha (busca do produzir)
        self.assertNotIn("clima-calmo", tags)
        self.assertNotIn("calmo", tags)
        tags = p.corrigir_midia(h, {"energia": "alta"})["tags"]
        self.assertEqual([t for t in tags if t.startswith("energia-")], ["energia-alta"])
        self.assertEqual([i["titulo"] for i in p.biblioteca(acervo="trilha", clima="reflexivo")], ["calm-piano-longa"])
        tags = p.corrigir_midia(self.chuva["hash"], {"clima": ""})["tags"]
        self.assertFalse([t for t in tags if t.startswith("clima-")])
        for dados in ({"clima": "triste"}, {"energia": "x"}, {}, {"tags": ["a"]}, "clima"):
            with self.assertRaises(ErroPainel, msg=dados):
                p.corrigir_midia(h, dados)
        with self.assertRaises(ErroPainel):
            p.corrigir_midia("0" * 64, {"energia": "alta"})

    def test_rota_de_correcao_com_protecao_de_origem(self):
        from tests.test_painel import _pedir
        from torralles_studio.servidor import criar_servidor_http
        from torralles_studio.servico import ServicoPecas

        servico = ServicoPecas(self.d / "dados" / "b.db", pasta_base=self.d / "saidas" / "pedidos")
        http = criar_servidor_http(servico, porta=0, painel=self.painel())
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        base = f"http://127.0.0.1:{http.server_address[1]}"
        url = f"{base}/painel/api/biblioteca/{self.calma['hash']}/etiquetas"
        codigo, _, corpo = _pedir(url, "POST", {"energia": "media"})
        self.assertEqual((codigo, "energia-media" in json.loads(corpo)["tags"]), (200, True))
        self.assertEqual(_pedir(url, "POST", {"energia": "enorme"})[0], 400)
        self.assertEqual(_pedir(url, "POST", {"energia": "alta"}, {"Origin": "https://site.com"})[0], 403)
        codigo, _, corpo = _pedir(base + "/painel/api/biblioteca?acervo=trilha&energia=media")
        self.assertEqual([i["titulo"] for i in json.loads(corpo)["ativos"]], ["calm-piano-longa"])
