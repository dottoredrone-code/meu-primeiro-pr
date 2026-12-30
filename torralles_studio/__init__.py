"""Torralles Studio: gera roteiros, imagens, vozes e vídeos com fallback entre modelos."""

__version__ = "1.0.0"  # K64; notas em docs/versao-1.0.md

from .config import carregar_roteador
from .roteador import Resultado, Roteador, TodosFalharam

__all__ = ["__version__", "carregar_roteador", "Resultado", "Roteador", "TodosFalharam"]
