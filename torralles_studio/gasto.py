"""Gasto de cada vídeo (K19a, spec 20): um registro por pasta, somando todas as execuções.

`gasto.json`: {"gasto_usd": total, "pedidos_ia": {"1": {"provedor", "valor"} ou "anterior"}, "so_gratis": true (opcional)}.
Cada chamada paga é lançada ANTES de sair. O pedido de clipe por IA é gravado junto, na mesma troca de arquivo: com ele,
a pasta nunca mais paga outro clipe, mesmo que a produção caia logo depois.
"""

import json
import math
import os
import secrets
import threading
from contextlib import contextmanager
from pathlib import Path

from .seguranca import Orcamento

ARQUIVO = "gasto.json"
ANTERIOR = "anterior"  # pasta de antes do K19a: pode já ter pago o clipe, então não paga outro
BATIMENTO_S = 30
# Sinais de que a pasta já foi usada antes de ter registro
_SINAIS = ("roteiro.json", "relatorio.json", "pesquisa.json", "base.png", "cena_*.png", "cena_*.mp4", "voz_*.mp3")


class ErroGasto(BaseException):
    """Não dá para gastar com segurança: a produção para.

    É BaseException de propósito (como PedidoCancelado): nenhum `except Exception` do caminho (fallback, juiz, voz,
    texto do post) a engole. Só as bordas tratam: servidor, `produzir` e `benchmark`.
    """


def _numero(valor):
    try:
        return (isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)
                and valor >= 0)
    except OverflowError:  # inteiro grande demais para ser dinheiro
        return False


def custo_valido(cfg):
    """Os dois custos do provedor (fixo e por segundo) são números finitos e ≥ 0. Um negativo não esconde o outro."""
    return all(_numero(cfg.get(campo, 0)) for campo in ("custo_usd", "custo_usd_por_segundo"))


# -- trava da pasta ---------------------------------------------------------------------------------------------
class Trava:
    """Trava exclusiva da pasta, com um token só desta execução."""

    def __init__(self, caminho, token):
        self.caminho, self.token = Path(caminho), token

    def minha(self):
        try:
            return self.caminho.read_text(encoding="utf-8").split()[1:2] == [self.token]
        except (OSError, ValueError):
            return False

    def tocar(self):
        """Renova a trava, só se ainda for desta execução."""
        if self.minha():
            try:
                os.utime(self.caminho)
            except OSError:
                pass

    def soltar(self):
        from .servico import soltar_pasta

        soltar_pasta(self.caminho, self.token)


def travar(pasta):
    """Trava da pasta, ou None se outra produção está usando."""
    from .servico import travar_pasta

    token = f"{os.getpid()}-{secrets.token_hex(8)}"
    caminho = travar_pasta(pasta, token)
    return Trava(caminho, token) if caminho is not None else None


@contextmanager
def pasta_travada(pasta, intervalo=BATIMENTO_S):
    """Trava a pasta durante a produção, com batimento numa linha de execução à parte."""
    trava = travar(pasta)
    if trava is None:
        raise ErroGasto(f"outra produção está usando a pasta {pasta}; espere ela terminar (nada foi gasto)")
    fim = threading.Event()

    def bater():
        while not fim.wait(intervalo):
            trava.tocar()

    try:
        threading.Thread(target=bater, daemon=True).start()
        yield trava
    finally:
        fim.set()
        trava.soltar()


# -- registro ---------------------------------------------------------------------------------------------------
def menor_teto(*tetos):
    validos = [t for t in tetos if t is not None]
    return min(validos) if validos else None


class OrcamentoDoVideo(Orcamento):
    """Teto que vale para o vídeo inteiro. `gasto_usd` é só desta execução; `anterior`, o das passadas."""

    def __init__(self, teto, pasta, trava):
        self.pasta, self.trava = Path(pasta), trava
        self.arquivo = self.pasta / ARQUIVO
        self._cena_ia = None
        self._conferir_trava()
        dados, gravar = self._carregar()
        self.anterior = float(dados["gasto_usd"])
        self.pedidos_ia = dict(dados["pedidos_ia"])
        self.so_gratis = bool(dados.get("so_gratis"))
        if self.so_gratis:
            teto = 0.0
        elif teto is not None:
            teto = max(0.0, teto - self.anterior)
        super().__init__(teto)
        if gravar:
            self._gravar(self.anterior, self.pedidos_ia)

    def _carregar(self):
        """(dados, precisa gravar). Pasta nova começa do zero; pasta de antes do K19a nunca paga clipe."""
        if not self.arquivo.exists():
            usada = any(next(self.pasta.glob(sinal), None) is not None for sinal in _SINAIS)
            if not usada:
                return {"gasto_usd": 0, "pedidos_ia": {}}, True
            return {"gasto_usd": 0, "pedidos_ia": {"1": ANTERIOR}, "so_gratis": True}, True
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ErroGasto(f"não deu para ler {self.arquivo} ({type(e).__name__}): confira antes de gastar") from None
        if not isinstance(dados, dict) or not _numero(dados.get("gasto_usd")) \
                or not isinstance(dados.get("pedidos_ia", {}), dict) \
                or dados.get("so_gratis", False) not in (True, False):
            raise ErroGasto(f"{self.arquivo} está com valores inválidos: confira antes de gastar")
        if "pedidos_ia" not in dados:  # registro antigo do servidor: o saldo vale, mas o clipe pode já ter sido pago
            return {**dados, "pedidos_ia": {"1": ANTERIOR}}, True
        return dados, False

    def _conferir_trava(self):
        if not self.trava.minha():
            raise ErroGasto(f"a pasta {self.pasta} passou para outra produção; parei antes de gastar")

    def _gravar(self, total, pedidos):
        dados = {"gasto_usd": round(total, 6), "pedidos_ia": pedidos, **({"so_gratis": True} if self.so_gratis else {})}
        provisorio = self.arquivo.with_name(f"{ARQUIVO}.{self.trava.token}.tmp")
        try:
            with open(provisorio, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(provisorio, self.arquivo)
        except OSError as e:
            try:
                provisorio.unlink(missing_ok=True)
            except OSError:
                pass
            raise ErroGasto(f"não deu para gravar {self.arquivo} ({type(e).__name__}); parei antes de gastar") from None

    @classmethod
    def estimar(cls, provedor, kwargs):
        if not custo_valido(provedor.cfg):
            raise ErroGasto(f"custo inválido em {getattr(provedor, 'nome', provedor)}: confira o config")
        return super().estimar(provedor, kwargs)

    def registrar(self, provedor, valor):
        if not _numero(valor):
            raise ErroGasto(f"custo inválido em {provedor}: confira o config")
        self._conferir_trava()
        if not valor:
            if self._cena_ia is not None:  # pedido de clipe pago nunca é de graça: custo mal declarado
                raise ErroGasto(f"o clipe de {provedor} está com custo zero: confira o config")
            return
        pedidos = dict(self.pedidos_ia)
        if self._cena_ia is not None:
            if self._cena_ia in pedidos:
                raise ErroGasto("o clipe por IA deste vídeo já foi pedido; não peço outro")
            pedidos[self._cena_ia] = {"provedor": provedor, "valor": round(valor, 6)}
        self._gravar(self.anterior + self.gasto_usd + valor, pedidos)
        self.pedidos_ia = pedidos
        super().registrar(provedor, valor)

    @contextmanager
    def pedido_de_ia(self, cena="1"):
        """Dentro deste bloco, o gasto lançado é o do clipe por IA da cena (no máximo um por pasta)."""
        self._cena_ia = cena
        try:
            yield
        finally:
            self._cena_ia = None
