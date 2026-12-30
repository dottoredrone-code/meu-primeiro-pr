from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import base64
import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
import tomllib
import unittest
import wave
from pathlib import Path
from unittest import mock

from torralles_studio.pronuncia import conferir_voz, limpar_transcricao, taxa_erro
from torralles_studio.provedores import voz as voz_mod
from torralles_studio.rede import ErroProvedor


class TestTaxaDeErro(unittest.TestCase):
    def test_wer(self):
        self.assertEqual(taxa_erro("Olha que vermelho!", "olha que vermelho"), 0.0)
        self.assertEqual(taxa_erro("olha que vermelho bonito", "ola que vermelo bonito"), 0.5)  # lh virou l
        self.assertEqual(taxa_erro("um dois", "um dois três"), 0.5)
        self.assertEqual(taxa_erro("", ""), 0.0)

    def test_numeros_valem_por_extenso(self):  # verificador K18: "30" falado como "trinta" não é erro
        for escrito, falado in [("Em 30 dias", "em trinta dias"), ("70% das pessoas", "setenta por cento das pessoas"),
                                ("R$ 1.500 em 2026", "mil e quinhentos reais em dois mil e vinte e seis"),
                                ("Custa R$ 49,90", "custa quarenta e nove reais e noventa centavos")]:
            self.assertEqual(taxa_erro(escrito, falado), 0.0, escrito)

    def test_dolares_horas_e_transcricao_vazia(self):
        self.assertEqual(taxa_erro("Custa US$ 1,50", "custa um dólares e cinquenta centavos"), 0.0)
        self.assertEqual(taxa_erro("Abre às 10h", "abre às dez horas"), 0.0)
        self.assertIsNone(conferir_voz("x", "Olha", transcrever=lambda a, p: {"texto": "**SONS:** música"}))
        c = conferir_voz("x", "Ouça a floresta. Sons: pássaros cantando.",
                         transcrever=lambda a, p: {"texto": "Ouça a floresta. Sons: pássaros cantando.",
                                                   "motor": "gemini:fala:m"})
        self.assertEqual(c["erros"], 0)  # na transcrição própria, "Sons:" é parte da fala

    def test_uma_palavra_trocada_em_cena_curta_nao_refaz(self):
        c = conferir_voz("x.mp3", "Olha só isso.", transcrever=lambda a, p: {"texto": "Ola só isso."})
        self.assertEqual((c["erros"], c["ok"]), (1, True))
        c = conferir_voz("x.mp3", "Olha o vermelho bonito.", transcrever=lambda a, p: {"texto": "Ola o vermelo bonito."})
        self.assertFalse(c["ok"])

    def test_formatos_comuns_de_transcricao(self):
        for t in ["Transcrição: Olha o filho", "Narrador: Olha o filho", "[00:00:01] Olha o filho",
                  "[00:00 - 00:03] Olha o filho", "(00:01) Olha o filho", "Olha o filho. SONS: música",
                  "Olha o filho\nSons percebidos: música ao fundo"]:
            self.assertEqual(taxa_erro("Olha o filho", limpar_transcricao(t)), 0.0, t)
        self.assertEqual(taxa_erro("Ouça os sons: pássaros", limpar_transcricao("Ouça os sons: pássaros")), 0.0)

    def test_limpa_marcas_da_transcricao(self):
        texto = "[00:01] Olha que vermelho.\n[00:03.5] O filho chegou.\nSONS: música suave aos 00:02"
        self.assertEqual(" ".join(limpar_transcricao(texto).split()), "Olha que vermelho. O filho chegou.")

    def test_conferir_voz(self):
        ok = conferir_voz("x.mp3", "olha o filho", transcrever=lambda a, p: {"texto": "[00:00] Olha o filho", "motor": "t"})
        self.assertEqual((ok["wer"], ok["ok"]), (0.0, True))
        ruim = conferir_voz("x.mp3", "olha o filho", transcrever=lambda a, p: {"texto": "ola o filo", "motor": "t"})  # 2 erros
        self.assertFalse(ruim["ok"])
        self.assertIsNone(conferir_voz("x.mp3", "olha", transcrever=lambda a, p: {"texto": None, "motivo": "sem chave"}))


def _pcm(segundos=0.5, taxa=24000):
    return b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / taxa)))
                    for i in range(int(segundos * taxa)))


def _wav(segundos=0.5, taxa=24000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(_pcm(segundos, taxa))
    return buffer.getvalue()


def _resposta_gemini(dados, **extra):
    """Resposta do endereço interactions (spec 27)."""
    audio = {"type": "audio", "data": base64.b64encode(dados).decode(), **extra}
    return {"steps": [{"type": "user_input", "content": [{"type": "text", "text": "x"}]},
                      {"type": "model_output", "content": [audio]}]}


class TestGeminiVoz(unittest.TestCase):
    def gerar(self, resposta, texto="Olha que vermelho", nome="voz.wav", **cfg):
        """Devolve (pedido, bytes do arquivo gravado)."""
        pedidos = []

        def falso(url, corpo, cab, timeout):
            pedidos.append((url, corpo))
            return resposta

        prov = voz_mod.GeminiVoz("gemini_voz", {"modelo": "m-tts", "voz": "Kore", **cfg})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(voz_mod, "post_json", falso):
            dados = Path(prov.executar(texto, Path(d) / nome)).read_bytes()
        self.assertEqual(len(pedidos), 1)
        return pedidos[0], dados

    def test_o_texto_enviado_e_so_a_narracao(self):  # K70: a instrução de tom era lida em voz alta
        (url, corpo), _ = self.gerar(_resposta_gemini(_wav()), tom="calmo e claro")
        self.assertTrue(url.endswith("/v1beta/interactions"), url)
        self.assertEqual(corpo["model"], "m-tts")
        conteudo = corpo["input"][0]["content"]
        self.assertEqual(len(conteudo), 1)
        self.assertEqual(conteudo[0]["text"], "Olha que vermelho")
        self.assertEqual(conteudo[0]["annotations"], [{"type": "speech_metadata", "style": "calmo e claro"}])
        self.assertEqual(json.dumps(corpo, ensure_ascii=False).count("calmo e claro"), 1)
        self.assertEqual(corpo["generation_config"], {"speech_config": [{"voice": "Kore"}]})
        self.assertEqual(corpo["response_format"], {"type": "audio", "mime_type": "audio/wav"})
        self.assertIs(corpo["store"], False)

    def test_sem_tom_nao_manda_o_campo(self):
        for cfg in ({}, {"tom": ""}, {"tom": "  "}):
            (_, corpo), _ = self.gerar(_resposta_gemini(_wav()), **cfg)
            self.assertNotIn("annotations", corpo["input"][0]["content"][0], cfg)

    def test_o_config_do_studio_tem_o_tom(self):
        cfg = tomllib.loads((voz_mod.RAIZ / "config" / "fallbacks.toml").read_text(encoding="utf-8"))
        self.assertTrue(cfg["provedores"]["gemini_voz"]["tom"].strip())

    def test_wav_com_ou_sem_mime_e_pcm_cru(self):
        wav = _wav()
        for extra in ({}, {"mime_type": "audio/wav"}):
            self.assertEqual(self.gerar(_resposta_gemini(wav, **extra))[1], wav)
        self.assertEqual(self.gerar(_resposta_gemini(_pcm(), mime_type="audio/l16", sample_rate=24000))[1], wav)

    def test_pcm_cru_respeita_a_taxa(self):
        _, dados = self.gerar(_resposta_gemini(_pcm(0.5, 16000), mime_type="audio/l16", sample_rate=16000))
        with wave.open(io.BytesIO(dados)) as w:
            self.assertEqual(w.getframerate(), 16000)

    def test_taxa_absurda_e_erro_do_provedor(self):  # verificador K70: escapava do testar-voz
        for extra in ({"mime_type": "audio/l16", "sample_rate": 10**12}, {"mime_type": "audio/l16;rate=0"},
                      {"mime_type": "audio/l16;rate=" + "9" * 5000}):
            with self.subTest(extra=str(extra)[:60]), self.assertRaises(ErroProvedor):
                self.gerar(_resposta_gemini(_pcm(), **extra))

    def test_fala_incompleta_e_recusada(self):
        completa = {**_resposta_gemini(_wav()), "status": "completed"}
        self.assertEqual(self.gerar(completa)[1], _wav())
        for status in ("incomplete", "failed", None):
            with self.subTest(status=status), self.assertRaises(ErroProvedor):
                self.gerar({**completa, "status": status})

    def test_vale_o_ultimo_audio(self):
        resposta = _resposta_gemini(_wav(0.1))
        resposta["steps"] += _resposta_gemini(_wav(0.5))["steps"]
        self.assertEqual(self.gerar(resposta)[1], _wav(0.5))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg não instalado")
    def test_wav_vira_mp3_com_a_duracao_certa(self):
        prov = voz_mod.GeminiVoz("gemini_voz", {"modelo": "m"})
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(voz_mod, "post_json", lambda *a: _resposta_gemini(_wav(0.5))):
            saida = prov.executar("oi", Path(d) / "voz.mp3")
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(saida)], capture_output=True, text=True)
        self.assertAlmostEqual(float(r.stdout), 0.5, delta=0.1)

    def test_resposta_sem_audio_e_erro(self):
        ruins = [None, [], {}, {"steps": None}, {"steps": [None, {"type": "model_output"}]},
                 {"steps": [{"type": "model_output", "content": [{"type": "text", "text": "x"}]}]},
                 {"steps": [{"type": "model_output", "content": [{"type": "audio"}]}]},
                 {"steps": [{"type": "model_output", "content": [{"type": "audio", "data": "a"}]}]},
                 _resposta_gemini(b"")]
        for resposta in ruins:
            with self.subTest(resposta=resposta), self.assertRaises(ErroProvedor):
                self.gerar(resposta)


if __name__ == "__main__":
    unittest.main()


class TestAuditoriaPronuncia(unittest.TestCase):
    def test_centavos_zerados_nao_sao_falados(self):  # item 1
        self.assertEqual(taxa_erro("Custa R$ 1.500,00", "custa mil e quinhentos reais"), 0.0)
        self.assertEqual(taxa_erro("Custa US$ 20.00", "custa vinte dólares"), 0.0)
        self.assertEqual(taxa_erro("Custa R$ 49,90", "custa quarenta e nove reais e noventa centavos"), 0.0)

    def test_falha_do_gemini_avisa_e_nao_chama_o_gemini_de_novo(self):  # item 8
        import contextlib
        import io

        from torralles_studio import percepcao, pronuncia

        chamadas = []

        def gemini_quebrado(arquivo):
            raise ErroProvedor("HTTP 503 servidor ocupado")

        def whisper_ou_nada(video, pasta, usar_gemini=True):
            chamadas.append(usar_gemini)
            return {"texto": None, "motivo": "whisper: instale faster-whisper"}

        erro = io.StringIO()
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "chave-falsa"}), \
                mock.patch.object(percepcao, "whisper_disponivel", return_value=False), \
                mock.patch.object(pronuncia, "_transcrever_fala_gemini", gemini_quebrado), \
                mock.patch.object(percepcao, "transcrever", whisper_ou_nada), contextlib.redirect_stderr(erro):
            r = pronuncia.transcrever_fala("x.mp3")
        self.assertEqual(chamadas, [False])  # a percepção não tenta o Gemini outra vez
        self.assertIn("servidor ocupado", erro.getvalue())
        self.assertIn("gemini:", r["motivo"])
        self.assertIn("whisper", r["motivo"])

    def test_sem_chave_a_percepcao_explica(self):
        from torralles_studio import percepcao, pronuncia

        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": ""}), \
                mock.patch.object(percepcao, "whisper_disponivel", return_value=False), \
                mock.patch.object(percepcao, "transcrever",
                                  lambda v, p, usar_gemini=True: {"texto": None, "motivo": f"gemini={usar_gemini}"}):
            self.assertEqual(pronuncia.transcrever_fala("x.mp3")["motivo"], "gemini=True")
