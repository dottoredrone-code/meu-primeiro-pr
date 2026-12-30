"""Proteção dos testes (K63, spec 19): nenhum teste usa internet nem chaves reais.

Todo test_*.py começa com `from tests import PROTEGIDO`: assim a trava vale em `discover`, em `-p` e por módulo, e
rodar fora da raiz do repositório falha ao importar, em vez de rodar sem trava.
"""

import ipaddress
import os
import socket

SUFIXOS_SECRETOS = ("_KEY", "_TOKEN", "_SECRET")
LOCAIS = ("127.0.0.1", "localhost", "::1")
_originais = {n: getattr(socket.socket, n) for n in ("connect", "connect_ex", "sendto")}
_nomes = {n: getattr(socket, n) for n in ("getaddrinfo", "gethostbyname", "gethostbyname_ex")}


class RedeBloqueada(OSError):
    pass


def _texto(host):
    return host.decode("ascii", "replace") if isinstance(host, (bytes, bytearray)) else host


def _local(host):
    host = _texto(host)
    if host in (None, "") or str(host).lower() in LOCAIS:
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _conferir(endereco):
    if isinstance(endereco, tuple) and not _local(endereco[0]):
        raise RedeBloqueada(f"teste tentou usar a internet: {endereco[0]} (K63)")


def _connect(self, endereco):
    _conferir(endereco)
    return _originais["connect"](self, endereco)


def _connect_ex(self, endereco):
    _conferir(endereco)
    return _originais["connect_ex"](self, endereco)


def _sendto(self, dados, *args):
    _conferir(args[-1])
    return _originais["sendto"](self, dados, *args)


def _proteger_nome(original):
    def consulta(host, *args, **kw):
        nome = _texto(host)
        if not _local(nome) and str(nome).lower() != socket.gethostname().lower():
            raise RedeBloqueada(f"teste tentou consultar {nome} (K63)")
        return original(host, *args, **kw)
    return consulta


def _apagar_chaves():
    for nome in list(os.environ):
        if nome.upper().endswith(SUFIXOS_SECRETOS):
            del os.environ[nome]


def ligar():
    _apagar_chaves()
    os.environ["TORRALLES_SEM_REDE"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = _connect, _connect_ex, _sendto
    for nome, original in _nomes.items():
        setattr(socket, nome, _proteger_nome(original))


def _desligar():
    for nome, original in _originais.items():
        setattr(socket.socket, nome, original)
    for nome, original in _nomes.items():
        setattr(socket, nome, original)
    os.environ.pop("TORRALLES_SEM_REDE", None)
    os.environ.pop("HF_HUB_OFFLINE", None)


def liberar_rede_na_classe(cls):
    """Só para as classes de teste real, no setUpClass: suspende a trava e a religa no fim, mesmo com erro."""
    antes = dict(os.environ)

    def religar():
        os.environ.clear()
        os.environ.update(antes)
        ligar()

    cls.addClassCleanup(religar)
    _desligar()


ligar()
PROTEGIDO = True
