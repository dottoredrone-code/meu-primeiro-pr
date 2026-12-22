from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import re
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from torralles_studio.config import CONFIG_PADRAO, montar_provedores

# Modelos (ou famílias) já desligados/aposentados pelos fornecedores (ver docs/sdd/00-descoberta.md).
APOSENTADOS = [
    r"^deepseek-chat$", r"^deepseek-reasoner$", r"^gemini-2\.5-", r"^gpt-image-1$",
    r"kling-video/v[12](\.\d)?/", r"^fal-ai/wan-i2v$",
]


class TestContratos(unittest.TestCase):
    def setUp(self):
        self.dados = tomllib.loads(Path(CONFIG_PADRAO).read_text(encoding="utf-8"))

    def test_config_sem_modelos_aposentados(self):
        from torralles_studio import percepcao

        usados = {cfg.get("modelo") for cfg in self.dados["provedores"].values() if cfg.get("modelo")}
        padrao_percepcao = re.search(r'GEMINI_MODELO_PERCEPCAO", "([^"]+)"', Path(percepcao.__file__).read_text(encoding="utf-8"))
        usados.add(padrao_percepcao.group(1))
        ruins = {m for m in usados for padrao in APOSENTADOS if re.search(padrao, m)}
        self.assertFalse(ruins, f"modelos aposentados: {ruins}")

    def test_familia_do_juiz_bate_com_o_modelo(self):
        # Juiz nunca é da família de quem gerou (D15): a família precisa ser a do MODELO, não a do serviço.
        prefixos = {"deepseek": "deepseek", "gemini": "google", "gpt": "openai", "claude": "anthropic"}
        for nome, cfg in self.dados["provedores"].items():
            if "familia" not in cfg or not cfg.get("modelo"):
                continue
            modelo = cfg["modelo"].split("/")[-1].lower()
            for prefixo, familia in prefixos.items():
                if modelo.startswith(prefixo):
                    self.assertEqual(cfg["familia"], familia, f"{nome} roda {cfg['modelo']}")

    def test_kling_v3_recebe_start_image_url(self):
        provedores = montar_provedores(self.dados)
        kling = provedores["fal_kling"]
        enviado = {}

        def falso_post(url, corpo, cab, timeout):
            enviado.update(url=url, corpo=corpo)
            return {"video": {"url": "https://v3.fal.media/x.mp4"}}

        with tempfile.TemporaryDirectory() as pasta:  # nada criado dentro do repositório
            img = Path(pasta) / "img.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
            with mock.patch("torralles_studio.provedores.video.post_json", falso_post), \
                 mock.patch("torralles_studio.provedores.video.baixar", return_value=b"mp4"), \
                 mock.patch("torralles_studio.provedores.video.salvar", side_effect=lambda s, d: s):
                kling.executar(img, "câmera avança", Path(pasta) / "x.mp4", duracao=5)
                for pedida, cobrada in ((4.3, "5"), (6, "10"), (12, "10")):  # K61: envia a duração que é estimada
                    kling.executar(img, "p", Path(pasta) / "x.mp4", duracao=pedida)
                    self.assertEqual(enviado["corpo"]["duration"], cobrada)
                for valor, enviado_audio in ((True, True), ("false", False)):
                    with mock.patch.dict(kling.cfg, {"gerar_audio": valor}):
                        kling.executar(img, "p", Path(pasta) / "x.mp4", duracao=5)
                        self.assertIs(enviado["corpo"]["generate_audio"], enviado_audio)
                kling.executar(img, "p", Path(pasta) / "x.mp4", duracao=5)
        self.assertIn("/v3/", enviado["url"])
        self.assertIn("start_image_url", enviado["corpo"])
        self.assertNotIn("image_url", enviado["corpo"])
        self.assertIs(enviado["corpo"]["generate_audio"], False)  # K61: áudio ligado custa 50% a mais

    def test_wan_continua_com_image_url(self):
        wan = montar_provedores(self.dados)["fal_wan"]
        corpo = {}
        with mock.patch("torralles_studio.provedores.video.post_json",
                        lambda u, c, h, t: corpo.update(c) or {"video": {"url": "u"}}), \
             mock.patch("torralles_studio.provedores.video.baixar", return_value=b""), \
             mock.patch("torralles_studio.provedores.video.salvar", side_effect=lambda s, d: s), \
             mock.patch("torralles_studio.provedores.video.data_uri", return_value="data:"):
            wan.executar("img.png", "p", Path("/tmp/y.mp4"))
        self.assertIn("image_url", corpo)
        self.assertNotIn("duration", corpo)
        self.assertNotIn("generate_audio", corpo)



class TestClaudeAtual(unittest.TestCase):
    """KR1 24/10/2026: modelos atuais pensam antes de responder; cortar ou recusar vira falha (vai para o próximo)."""

    def chamar(self, resposta, cfg=None):
        from unittest import mock

        from torralles_studio.provedores import texto

        enviados = []

        def falso(url, corpo, cab, timeout):
            enviados.append(corpo)
            return resposta

        prov = texto.AnthropicTexto("claude", {"modelo": "claude-sonnet-5-5", **(cfg or {})})
        with mock.patch.object(texto, "post_json", falso):
            return prov.executar("oi"), enviados

    def test_texto_ignora_bloco_de_raciocinio_e_nao_manda_temperature(self):
        r, enviados = self.chamar({"stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": ""},
                                                                           {"type": "text", "text": "olá"}]})
        self.assertEqual(r, "olá")
        self.assertNotIn("temperature", enviados[0])
        self.assertGreaterEqual(enviados[0]["max_tokens"], 16000)

    def test_temperatura_do_config_nao_vai_para_o_claude(self):  # KR1 22/12: a API recusa (400)
        r, enviados = self.chamar({"stop_reason": "end_turn", "content": [{"type": "text", "text": "ok"}]},
                                  {"temperatura": 0.2, "esforco": "low"})
        self.assertEqual(r, "ok")
        self.assertNotIn("temperature", enviados[0])
        self.assertEqual(enviados[0]["output_config"], {"effort": "low"})

    def test_cortada_ou_recusada_e_erro(self):
        from torralles_studio.rede import ErroProvedor

        for motivo in ("max_tokens", "refusal"):
            with self.assertRaises(ErroProvedor):
                self.chamar({"stop_reason": motivo, "content": [{"type": "text", "text": "{\"a\": "}]})


if __name__ == "__main__":
    unittest.main()
