from tests import PROTEGIDO  # noqa: F401 — sem rede nem chaves (K63)

import contextlib
import io
import re
import unittest
from pathlib import Path

import torralles_studio
from torralles_studio.__main__ import main

RAIZ = Path(__file__).resolve().parent.parent


class TesteVersao(unittest.TestCase):
    """K64: a versão é uma só e aparece em --versao, no status e nas notas."""

    def test_formato(self):
        self.assertRegex(torralles_studio.__version__, r"^\d+\.\d+\.\d+$")

    def test_comando_versao(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), self.assertRaises(SystemExit) as fim:
            main(["--versao"])
        self.assertEqual(fim.exception.code, 0)
        self.assertEqual(saida.getvalue().strip(), f"Torralles Studio {torralles_studio.__version__}")

    def test_status_mostra_versao(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.assertEqual(main(["status"]), 0)
        self.assertTrue(saida.getvalue().startswith(f"Torralles Studio {torralles_studio.__version__}"))

    def test_notas_da_versao(self):
        maior_menor = ".".join(torralles_studio.__version__.split(".")[:2])
        notas = RAIZ / "docs" / f"versao-{maior_menor}.md"
        self.assertTrue(notas.exists(), notas)
        self.assertIn(torralles_studio.__version__, notas.read_text(encoding="utf-8"))

    def test_readme_fala_do_studio(self):
        texto = (RAIZ / "README.md").read_text(encoding="utf-8")
        self.assertIn("Torralles Studio", texto)
        self.assertTrue(re.search(r"python -m torralles_studio produzir", texto))


if __name__ == "__main__":
    unittest.main()
