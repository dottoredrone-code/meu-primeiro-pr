from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import contextlib
import io
import json
import unittest
import zipfile
from unittest import mock

from tests.test_acervo_k65 import _Base, _medir, _Roteador
from torralles_studio import acervo, trilha
from torralles_studio.exportar import avisos_de_licenca

TEXTO = "não redistribuir o som solto nem usar para treinar IA"


class TestLicencaComRestricao(_Base):
    def setUp(self):
        super().setUp()
        self.para = self.d / "projeto" / "public"
        for licenca, nome in (("sonniss", "Porta Velha.wav"), ("pixabay", "Sino.wav")):
            pasta = self._arquivos(licenca, [nome])
            acervo.importar_pasta(self.bib, pasta, "sonoplastia", licenca, licenca, medir_arquivo=_medir())
        self.som = {a["licenca"]: a for a in acervo.buscar(self.bib)}

    def test_busca_mostra_a_restricao(self):
        r = {i["licenca"]: i["restricao"] for i in acervo.buscar_para_agentes(self.bib)}
        self.assertEqual(r, {"sonniss": TEXTO, "pixabay": None})

    def test_usar_avisa_anota_e_tira_do_git(self):
        self.para.mkdir(parents=True)
        (self.para / ".gitignore").write_bytes(b"*.tmp")  # sem quebra de linha no fim
        for _ in range(2):  # a segunda vez não repete linhas
            r = acervo.usar(self.bib, self.som["sonniss"]["hash"], self.para)
        self.assertEqual(r["restricao"], TEXTO)
        self.assertIn(TEXTO, (self.para / "creditos.txt").read_text("utf-8"))
        self.assertEqual((self.para / ".gitignore").read_text("utf-8").splitlines(), ["*.tmp", "/porta-velha.wav"])

    def test_gitignore_com_excecao_depois_e_copia_que_falha(self):
        self.para.mkdir(parents=True)
        (self.para / ".gitignore").write_text("/porta-velha.wav\n!*.wav\n", encoding="utf-8")
        with mock.patch.object(acervo.shutil, "copyfile", side_effect=lambda o, d: self._falha(d)):
            with self.assertRaises(OSError):
                acervo.usar(self.bib, self.som["sonniss"]["hash"], self.para)
        self.assertEqual([p.name for p in self.para.iterdir()], [".gitignore"])  # sem .parcial
        self.assertEqual((self.para / ".gitignore").read_text("utf-8").splitlines()[-1], "/porta-velha.wav")

    @staticmethod
    def _falha(destino):
        destino.write_bytes(b"metade")
        raise OSError("disco cheio")

    def test_trilha_manual_do_acervo_tem_aviso(self):
        from torralles_studio.producao import _licenca_da_trilha

        copia = acervo.usar(self.bib, self.som["sonniss"]["hash"], self.para)["arquivo"]
        manual = _licenca_da_trilha(self.bib, copia)
        self.assertEqual(len(avisos_de_licenca({"trilha": None, "trilha_manual": manual})), 1)
        (self.d / "outra.wav").write_bytes(b"de fora")
        self.assertIsNone(_licenca_da_trilha(self.bib, self.d / "outra.wav"))

    def test_usar_sem_restricao_nao_mexe_no_gitignore(self):
        r = acervo.usar(self.bib, self.som["pixabay"]["hash"], self.para)
        self.assertIsNone(r["restricao"])
        self.assertFalse((self.para / ".gitignore").exists())

    def test_gitignore_estranho_nao_copia_nada(self):
        (self.para / ".gitignore").mkdir(parents=True)
        with self.assertRaises(acervo.ErroAcervo):
            acervo.usar(self.bib, self.som["sonniss"]["hash"], self.para)
        self.assertEqual([p.name for p in self.para.iterdir()], [".gitignore"])

    def test_cli_mostra_o_aviso(self):
        from torralles_studio.__main__ import main

        for args in (["acervo", "buscar"], ["acervo", "usar", self.som["sonniss"]["hash"], "--para", str(self.para)]):
            saida = io.StringIO()
            with mock.patch("torralles_studio.config.carregar_biblioteca", return_value=self.bib), \
                    contextlib.redirect_stdout(saida):
                self.assertEqual(main(args), 0)
            self.assertEqual(saida.getvalue().count(TEXTO), 1, args)

    def test_avisos_do_capcut(self):
        rel = {"trilha": {"ativo": {"licenca": "pixabay"}}, "efeitos": [{"licenca": "sonniss"}],
               "sonoplastia": [{"licenca": "sonniss"}]}
        avisos = avisos_de_licenca(rel)
        self.assertEqual(len(avisos), 1)
        self.assertIn(TEXTO, avisos[0])
        self.assertEqual(avisos_de_licenca({"trilha": {"ativo": {"licenca": "pixabay"}}}), [])
        for estranho in (None, [], {"trilha": "x", "efeitos": [None, {"licenca": 3}], "sonoplastia": "y"}):
            self.assertEqual(avisos_de_licenca(estranho), [])


class TestBuscaComFrase(_Base):
    def test_frase_acha_o_mesmo_que_a_palavra(self):
        pasta = self._arquivos("a", ["rain-window.wav", "ambiente-sala.wav"])
        acervo.importar_pasta(self.bib, pasta, "ambiente", "cc0", "Teste", medir_arquivo=_medir(dur=20))
        for frase in ("chuva", "som de chuva", "o barulho da chuva na janela", "efeito de chuva"):
            self.assertEqual([a["titulo"] for a in acervo.buscar(self.bib, palavras=[frase])], ["rain-window"], frase)
        self.assertEqual([a["titulo"] for a in acervo.buscar(self.bib, palavras=["ambiente"])], ["ambiente-sala"])
        self.assertEqual([a["titulo"] for a in acervo.buscar(self.bib, palavras=["som ambiente"])], ["ambiente-sala"])
        self.assertEqual(acervo.buscar(self.bib, palavras=["som de trovão"]), [])
        self.assertEqual(acervo.buscar(self.bib, palavras=["sem chuva"]), [])

    def test_palavra_de_intensidade_desempata(self):
        pasta = self._arquivos("v", [f"vento-{c}.wav" for c in "abcdefghijkl"] + ["vento-forte.wav"])
        acervo.importar_pasta(self.bib, pasta, "ambiente", "cc0", "Teste", medir_arquivo=_medir(dur=20))
        for palavras in (["vento forte"], ["vento", "forte"]):
            achados = acervo.buscar(self.bib, palavras=palavras, limite=10)
            self.assertEqual((achados[0]["titulo"], len(achados)), ("vento-forte", 10))

    def test_abastecer_traduz_a_frase(self):
        for frase, esperado in (("som de chuva", "rain"), ("chuva na janela", "rain window"), ("piano", "piano"), ("efeitos de portas", "door")):
            rot = _Roteador([])
            acervo.abastecer(rot, self.bib, "ambiente", [frase], baixar_arquivo=lambda u: b"")
            self.assertEqual(rot.chamadas[0][1]["consulta"], esperado)
        rot = _Roteador([])
        acervo.abastecer(rot, self.bib, "ambiente", ["chuva", "som de chuva"], baixar_arquivo=lambda u: b"")
        self.assertEqual(len(rot.chamadas), 1)


class TestLimitesDoZip(_Base):
    def _importar(self, membros, **kw):
        z = self.d / "p.zip"
        with zipfile.ZipFile(z, "w", **kw) as f:
            for nome, dados in membros.items():
                f.writestr(nome, dados)
        return acervo.importar_pasta(self.bib, z, "som", "sonniss", "S", medir_arquivo=_medir())

    def test_limite_de_sons_e_de_tamanho_para_com_aviso(self):
        membros = {f"Door {n}.wav": f"som {n}".encode() for n in "abcd"}
        for limite in ({"MAX_SONS_ZIP": 2}, {"MAX_TOTAL_ZIP": 10}):
            with mock.patch.multiple(acervo, **limite):
                importados, problemas = self._importar(membros)
            self.assertEqual((len(importados), len(problemas)), (2, 1))
            self.assertIn("limite da importação", problemas[0])

    def test_aviso_de_limite_vem_primeiro(self):
        membros = {**{f"x{n}.aif": b"x" for n in range(7)}, "Door a.wav": b"a", "Door b.wav": b"b"}
        with mock.patch.object(acervo, "MAX_SONS_ZIP", 1):
            _, problemas = self._importar(membros)
        self.assertEqual(len(problemas), 8)
        self.assertIn("limite da importação", problemas[0])

    def test_compressao_suspeita(self):
        importados, problemas = self._importar({"Door.wav": b"\0" * (11 * 1024 * 1024), "Bell.wav": b"\0" * 5000},
                                               compression=zipfile.ZIP_DEFLATED)
        self.assertEqual([a["titulo"] for a in importados], ["Bell"])  # pequeno pode encolher muito
        self.assertIn("compressão suspeita", problemas[0])


class TestTrilhaPelaNarracao(_Base):
    def test_sem_titulo_a_narracao_decide(self):
        pasta = self._arquivos("t/calmo", ["calm-a.mp3", "calm-b.mp3"])
        acervo.importar_pasta(self.bib, pasta, "trilha", "pixabay", "Pixabay", medir_arquivo=_medir(dur=60, energia=0.2))
        primeiras = {trilha.trilhas_do_acervo(self.bib, "calmo", 30, roteiro={"cenas": [{"narracao": f"fala {n}"}]})[0]
                     ["titulo"] for n in range(12)}
        self.assertEqual(primeiras, {"calm-a", "calm-b"})


if __name__ == "__main__":
    unittest.main()
