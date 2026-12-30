"""Chamadas HTTP usando só a biblioteca padrão, com erros padronizados."""

import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

# Códigos que indicam problema passageiro: vale tentar de novo.
STATUS_TEMPORARIOS = {408, 409, 425, 429, 500, 502, 503, 504, 529}


class ErroProvedor(Exception):
    """Falha ao chamar um provedor.

    status: código HTTP (None para falhas de rede).
    temporario: True quando repetir a chamada pode resolver.
    retry_after: segundos pedidos pelo serviço no cabeçalho Retry-After (None se não veio); ajuda a
    distinguir "excesso por minuto" de "cota do dia acabou" (K34).
    """

    def __init__(self, mensagem, status=None, temporario=False, retry_after=None):
        from .seguranca import mascarar

        super().__init__(mascarar(mensagem))
        self.status = status
        self.temporario = temporario
        self.retry_after = retry_after


class ErroSemRede(ErroProvedor):
    """A trava TORRALLES_SEM_REDE=1 (testes e conferências, K63) recusou um acesso à internet. Nunca é temporário."""


def sem_rede():
    return os.environ.get("TORRALLES_SEM_REDE") == "1"


def recusar_se_sem_rede(url):
    """Com a trava ligada, só aceita o próprio PC."""
    if not sem_rede():
        return
    try:
        partes = urllib.parse.urlparse(str(url))
        local = partes.scheme in ("http", "https") and partes.hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        local = False
    if not local:
        raise ErroSemRede("internet bloqueada por TORRALLES_SEM_REDE=1 (K63)")


class _SoLocal(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        recusar_se_sem_rede(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _abrir(req, timeout):
    """urlopen; com a trava ligada, sem proxy e sem seguir redirecionamento para fora do PC (K63)."""
    if not sem_rede():
        return urllib.request.urlopen(req, timeout=timeout)
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _SoLocal()).open(req, timeout=timeout)


def _retry_after(cabecalhos):
    """Segundos do Retry-After (número ou data HTTP); None se faltar ou não der para ler."""
    valor = (cabecalhos or {}).get("Retry-After") if cabecalhos is not None else None
    if not valor:
        return None
    valor = str(valor).strip()
    if valor.isdigit():
        return int(valor)
    try:
        from email.utils import parsedate_to_datetime
        from datetime import datetime, timezone

        quando = parsedate_to_datetime(valor)
        if quando.tzinfo is None:
            quando = quando.replace(tzinfo=timezone.utc)
        return max(0, int((quando - datetime.now(timezone.utc)).total_seconds()))
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


# Downloads de arquivos devolvidos pelos provedores: só destes domínios (D8).
# Ajustável em [seguranca] no config/fallbacks.toml.
DOMINIOS_DOWNLOAD = ["fal.media", "storage.googleapis.com", "image.pollinations.ai"]
TAMANHO_MAXIMO_DOWNLOAD = 300 * 1024 * 1024


def configurar_downloads(dominios=None, tamanho_maximo_mb=None):
    global DOMINIOS_DOWNLOAD, TAMANHO_MAXIMO_DOWNLOAD
    if dominios is not None:
        DOMINIOS_DOWNLOAD = [d.lower() for d in dominios]
    if tamanho_maximo_mb is not None:
        TAMANHO_MAXIMO_DOWNLOAD = int(tamanho_maximo_mb * 1024 * 1024)


def dominio_permitido(url, permitidos=None):
    partes = urllib.parse.urlparse(url)
    host = (partes.hostname or "").lower()
    if partes.scheme != "https" or not host:
        return False
    lista = DOMINIOS_DOWNLOAD if permitidos is None else permitidos
    return any(host == d or host.endswith("." + d) for d in lista)


class _RedirecionamentoSeguro(urllib.request.HTTPRedirectHandler):
    """Confere o destino ANTES de seguir um redirecionamento (evita requisições a endereços internos)."""

    def __init__(self, permitidos):
        self.permitidos = permitidos

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not dominio_permitido(newurl, self.permitidos):
            raise ErroProvedor("download recusado: redirecionamento para domínio não permitido")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def baixar(url, *, timeout=120, permitidos=None, tamanho_maximo=None, prazo_total=600, relogio=time.monotonic):
    """Baixa um arquivo só de domínio permitido, por HTTPS, até um tamanho máximo e dentro de um prazo total."""
    limite = TAMANHO_MAXIMO_DOWNLOAD if tamanho_maximo is None else tamanho_maximo
    if not dominio_permitido(url, permitidos):
        raise ErroProvedor(f"download recusado: domínio não permitido ({urllib.parse.urlparse(url).hostname})")
    recusar_se_sem_rede(url)
    abridor = urllib.request.build_opener(_RedirecionamentoSeguro(permitidos))
    req = urllib.request.Request(url, headers={"User-Agent": "torralles-studio/0.1"})
    inicio = relogio()
    try:
        with abridor.open(req, timeout=timeout) as resp:
            if not dominio_permitido(resp.geturl(), permitidos):
                raise ErroProvedor("download recusado: redirecionado para domínio não permitido")
            declarado = resp.headers.get("Content-Length")
            if declarado:
                try:
                    tamanho = int(declarado)
                except ValueError:
                    raise ErroProvedor(f"download recusado: Content-Length inválido ({declarado!r})") from None
                if tamanho > limite:
                    raise ErroProvedor(f"download recusado: arquivo maior que {limite} bytes")
            partes = []
            recebido = 0
            while True:
                bloco = resp.read(64 * 1024)
                if not bloco:
                    break
                recebido += len(bloco)
                if recebido > limite:
                    raise ErroProvedor(f"download recusado: arquivo maior que {limite} bytes")
                if relogio() - inicio > prazo_total:
                    raise ErroProvedor(f"download recusado: passou do prazo total de {prazo_total} s", temporario=True)
                partes.append(bloco)
    except urllib.error.HTTPError as e:
        raise ErroProvedor(f"HTTP {e.code} no download", status=e.code, temporario=e.code in STATUS_TEMPORARIOS) from e
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException) as e:
        raise ErroProvedor(f"falha de rede no download: {e}", temporario=True) from e
    return b"".join(partes)


def requisitar(url, *, metodo="GET", corpo=None, cabecalhos=None, timeout=120):
    recusar_se_sem_rede(url)
    cab = {"User-Agent": "torralles-studio/0.1", **(cabecalhos or {})}
    dados = None
    if corpo is not None:
        dados = json.dumps(corpo).encode()
        cab.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    try:
        with _abrir(req, timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        detalhe = e.read()[:300].decode(errors="replace")
        raise ErroProvedor(
            f"HTTP {e.code}: {detalhe}",
            status=e.code,
            temporario=e.code in STATUS_TEMPORARIOS,
            retry_after=_retry_after(e.headers),
        ) from e
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException) as e:
        raise ErroProvedor(f"falha de rede: {e}", temporario=True) from e


def post_json(url, corpo, cabecalhos=None, timeout=120):
    return json.loads(requisitar(url, metodo="POST", corpo=corpo, cabecalhos=cabecalhos, timeout=timeout))


def get_json(url, cabecalhos=None, timeout=120):
    return json.loads(requisitar(url, cabecalhos=cabecalhos, timeout=timeout))
