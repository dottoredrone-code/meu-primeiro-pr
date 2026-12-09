from tests import PROTEGIDO, RedeBloqueada, liberar_rede_na_classe  # noqa: F401 — sem rede nem chaves (K63)

import asyncio
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from torralles_studio import config, ff, percepcao, rede
from torralles_studio.provedores.voz import EdgeVoz

RAIZ = Path(__file__).resolve().parent.parent
FORA = "203.0.113.1"  # faixa reservada a documentação: não é de ninguém, mesmo que a trava falhe
SONDA = '''from tests import PROTEGIDO
import os, socket, unittest
class T(unittest.TestCase):
    def test_trava(self):
        self.assertEqual(os.environ.get("TORRALLES_SEM_REDE"), "1")
        self.assertNotIn("FALSA_API_KEY", os.environ)
        with socket.socket() as s, self.assertRaisesRegex(OSError, "K63"):
            s.connect(("203.0.113.1", 9))
'''


class TestTravaNoSocket(unittest.TestCase):
    def test_conexao_externa_e_bloqueada(self):
        for acao in (lambda s: s.connect((FORA, 9)), lambda s: s.connect_ex((FORA, 9))):
            with socket.socket() as s, self.assertRaises(RedeBloqueada):
                acao(s)
        with socket.socket(type=socket.SOCK_DGRAM) as s:
            with self.assertRaises(RedeBloqueada):
                s.sendto(b"x", (FORA, 9))
            with self.assertRaises(RedeBloqueada):
                s.sendto(b"x", 0, (FORA, 9))

    def test_consulta_de_nome_externo_e_bloqueada(self):
        for nome in ("exemplo.invalid", b"exemplo.invalid"):
            with self.assertRaises(RedeBloqueada):
                socket.getaddrinfo(nome, 443)
        for consulta in (socket.gethostbyname, socket.gethostbyname_ex):
            with self.assertRaises(RedeBloqueada):
                consulta("exemplo.invalid")

    def test_asyncio_nao_consulta_nome_externo(self):
        async def abrir():
            await asyncio.open_connection("exemplo.invalid", 443)

        with self.assertRaises(RedeBloqueada):
            asyncio.run(abrir())

    def test_local_continua_funcionando(self):
        with socket.create_server(("127.0.0.1", 0)) as servidor:
            for host in ("127.0.0.1", "localhost"):
                socket.create_connection((host, servidor.getsockname()[1]), timeout=10).close()
        self.assertTrue(socket.getaddrinfo(None, 0))


class TestTravaNoProduto(unittest.TestCase):
    def test_requisitar_e_baixar_recusam_sem_abrir_conexao(self):
        with mock.patch("urllib.request.urlopen") as abrir, mock.patch("urllib.request.build_opener") as abridor:
            for url in ("https://fal.run/x", "https://127.0.0.1.exemplo.invalid/x",
                        "https://127.0.0.1@exemplo.invalid/", "ftp://exemplo.invalid/x", "file:///c:/x"):
                for acao in (lambda: rede.post_json(url, {}), lambda: rede.get_json(url)):
                    with self.subTest(url=url), self.assertRaisesRegex(rede.ErroSemRede, "K63") as erro:
                        acao()
                    self.assertFalse(erro.exception.temporario)
            with self.assertRaises(rede.ErroSemRede):
                rede.baixar("https://v3.fal.media/a.mp4")
            abrir.assert_not_called()
            abridor.assert_not_called()

    def test_local_passa_e_sem_a_variavel_nada_muda(self):
        resposta = mock.MagicMock()
        resposta.__enter__.return_value.read.return_value = b"{}"
        for url in ("http://127.0.0.1:1/x", "http://localhost:1/x", "http://[::1]:1/x"):
            self.assertIsNone(rede.recusar_se_sem_rede(url))
        with mock.patch("urllib.request.urlopen", return_value=resposta) as abrir:
            with mock.patch.dict(os.environ, {"TORRALLES_SEM_REDE": ""}):
                self.assertEqual(rede.get_json("https://exemplo.invalid/x"), {})
        self.assertEqual(abrir.call_count, 1)

    def test_servidor_local_responde_sem_proxy_e_nao_redireciona_para_fora(self):
        import http.server
        import threading

        class Servidor(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fora = self.path == "/fora"
                self.send_response(302 if fora else 200)
                if fora:
                    self.send_header("Location", "https://exemplo.invalid/x")
                self.send_header("Content-Length", "0" if fora else "2")
                self.end_headers()
                self.wfile.write(b"" if fora else b"{}")

            def log_message(self, *args):
                pass

        with http.server.HTTPServer(("127.0.0.1", 0), Servidor) as servidor:
            threading.Thread(target=servidor.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{servidor.server_port}"
            with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "http_proxy": "http://127.0.0.1:1",
                                              "NO_PROXY": ""}):
                self.assertEqual(rede.get_json(base + "/ok"), {})
                with self.assertRaises(rede.ErroSemRede):
                    rede.get_json(base + "/fora")
            servidor.shutdown()

    def test_env_da_raiz_nao_e_lido(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "RAIZ", Path(d)), \
                mock.patch.dict(os.environ, {}):
            real, outro = Path(d) / ".env", Path(d) / "outro.env"
            real.write_text("FALSA_API_KEY=x\n", encoding="utf-8")
            outro.write_text("TESTE_K63=sim\n", encoding="utf-8")
            config.carregar_env()
            config.carregar_env(real)
            config.carregar_env(Path(d) / "x" / ".." / ".env")
            self.assertNotIn("FALSA_API_KEY", os.environ)
            config.carregar_env(outro)
            self.assertEqual(os.environ["TESTE_K63"], "sim")
            with mock.patch.dict(os.environ, {"TORRALLES_SEM_REDE": ""}):
                config.carregar_env()
                self.assertEqual(os.environ["FALSA_API_KEY"], "x")

    def test_voz_do_edge_recusa(self):
        falso = mock.MagicMock()
        with mock.patch.dict("sys.modules", {"edge_tts": falso}):
            with self.assertRaises(rede.ErroSemRede):
                EdgeVoz("edge_tts", {}).executar("oi", "x.mp3")
        falso.Communicate.assert_not_called()

    def test_whisper_so_usa_modelo_que_ja_esta_no_pc(self):
        for trava, esperado in (("1", True), ("", None)):
            falso = mock.MagicMock()
            with mock.patch.dict("sys.modules", {"faster_whisper": falso}), \
                    mock.patch.dict(percepcao._MODELOS_WHISPER, clear=True), \
                    mock.patch.dict(os.environ, {"TORRALLES_SEM_REDE": trava, "WHISPER_MODELO": "teste-k63"}):
                percepcao.modelo_whisper()
            self.assertIs(falso.WhisperModel.call_args.kwargs.get("local_files_only"), esperado)

    def test_ffmpeg_recusa_endereco_de_rede(self):
        with mock.patch("subprocess.run") as rodar:
            for arg in ("https://exemplo.invalid/a.mp4", "HTTP://x/a", "rtmp://x/a", "tcp://x:1", "udp://x:1",
                        "movie=https\\://x/a", "cache:http://x/a", "tls://x:1", "httpproxy://x", "hls+https://x/a"):
                with self.subTest(arg=arg), self.assertRaises(rede.ErroSemRede):
                    ff.rodar(["ffmpeg", "-i", arg])
            rodar.assert_not_called()
            ff.rodar(["ffmpeg", "-i", "C:/pasta/a.mp4"])
            rodar.assert_called_once()

    def test_erro_do_k61_nao_se_repete(self):
        """Módulo recompilado à parte, sem simulação nenhuma: o pedido pago não sai."""
        def copia(arquivo, pacote):
            modulo = types.ModuleType("copia_k63")
            modulo.__package__ = pacote
            fonte = (RAIZ / "torralles_studio" / arquivo).read_text(encoding="utf-8")
            exec(compile(fonte, arquivo, "exec"), modulo.__dict__)
            return modulo

        outra_rede = copia("rede.py", "torralles_studio")
        video = copia("provedores/video.py", "torralles_studio.provedores")
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"FALSA_API_KEY": "chave-falsa"}), \
                mock.patch("urllib.request.urlopen", side_effect=AssertionError("saiu para a rede")),                 mock.patch("urllib.request.build_opener", side_effect=AssertionError("saiu para a rede")):
            img = Path(d) / "a.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
            kling = video.FalVideo("k", {"modelo": "x", "chave_env": "FALSA_API_KEY"})
            for post in (video.post_json, outra_rede.post_json):
                with mock.patch.object(video, "post_json", post),                         self.assertRaisesRegex(Exception, "bloqueada por TORRALLES_SEM_REDE"):
                    kling.executar(img, "p", Path(d) / "x.mp4")


class TestTravaEmTodoJeitoDeRodar(unittest.TestCase):
    def test_todo_teste_comeca_com_a_protecao(self):
        for arquivo in sorted((RAIZ / "tests").rglob("test*.py")):
            texto = re.sub(r'\A\s*""".*?"""\s*', "", arquivo.read_text(encoding="utf-8"), flags=re.S)
            primeira = next(linha for linha in texto.splitlines() if linha.strip())
            self.assertRegex(primeira, r"^from tests import PROTEGIDO\b", arquivo.name)

    def rodar(self, pasta, *args):
        env = {**os.environ, "FALSA_API_KEY": "x", "PYTHONPATH": "", "TORRALLES_SEM_REDE": ""}
        return subprocess.run([sys.executable, *args], cwd=pasta, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)

    def test_discover_por_padrao_por_modulo_e_fora_da_raiz(self):
        with tempfile.TemporaryDirectory() as d:
            testes = Path(d) / "tests"
            testes.mkdir()
            shutil.copy(RAIZ / "tests" / "__init__.py", testes)
            (testes / "test_sonda.py").write_text(SONDA, encoding="utf-8")
            for args in (("discover", "-s", "tests"), ("discover", "-s", "tests", "-p", "test_son*.py"),
                         ("tests.test_sonda",), ("discover", "-s", "tests", "-t", ".")):
                with self.subTest(args=args):
                    r = self.rodar(d, "-m", "unittest", *args)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("Ran 1 test", r.stderr)
            for args in (("-m", "unittest", "test_sonda"), ("test_sonda.py",)):
                r = self.rodar(testes, *args)
                self.assertNotEqual(r.returncode, 0)
                self.assertRegex(r.stderr, r"No module named 'tests'|cannot import name 'PROTEGIDO'")

    def test_filho_herda_a_trava_e_nao_recebe_chave(self):
        codigo = ("import os; from torralles_studio import rede\n"
                  "print([k for k in os.environ if k.upper().endswith(('_KEY', '_TOKEN', '_SECRET'))])\n"
                  "try: rede.get_json('https://exemplo.invalid/')\n"
                  "except rede.ErroSemRede: print('recusado')\n")
        r = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["[]", "recusado"], r.stderr)

    def test_filho_nao_le_o_env_da_raiz(self):
        codigo = ("import os, sys; from pathlib import Path; from torralles_studio import config\n"
                  "config.RAIZ = Path(sys.argv[1]); config.carregar_env(); print('FALSA_API_KEY' in os.environ)\n")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".env").write_text("FALSA_API_KEY=x\n", encoding="utf-8")
            for trava, esperado in (("1", "False"), ("", "True")):
                r = subprocess.run([sys.executable, "-c", codigo, d], cwd=RAIZ, capture_output=True, text=True,
                                   timeout=60, env={**os.environ, "TORRALLES_SEM_REDE": trava})
                self.assertEqual(r.stdout.strip(), esperado, r.stderr)

    def test_so_as_classes_reais_liberam_a_rede(self):
        usam = {a.name for a in (RAIZ / "tests").glob("test_*.py")
                if "liberar_rede_na_classe" in a.read_text(encoding="utf-8")}
        self.assertEqual(usam, {"test_juiz_video.py", "test_whisper_local.py", "test_protecao.py"})

    def test_classe_real_religa_a_trava_no_fim(self):
        estado = {}

        class Real(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                liberar_rede_na_classe(cls)
                os.environ["FALSA_API_KEY"] = "x"

            def test_livre(self):
                estado["livre"] = "TORRALLES_SEM_REDE" not in os.environ

        unittest.TestSuite([Real("test_livre")]).run(unittest.TestResult())
        self.assertTrue(estado["livre"])
        self.assertEqual(os.environ["TORRALLES_SEM_REDE"], "1")
        self.assertNotIn("FALSA_API_KEY", os.environ)
        with socket.socket() as s, self.assertRaises(RedeBloqueada):
            s.connect((FORA, 9))


if __name__ == "__main__":
    unittest.main()
