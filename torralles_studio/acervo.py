"""Acervo de mídia para os agentes (K47, spec 16).

- `importar_pasta`: põe uma pasta de trilhas, efeitos, sonoplastias, ambientes, imagens ou vídeos na biblioteca,
  com a licença conferida (regras da biblioteca), **medindo cada arquivo** com o FFmpeg e etiquetando por tipo,
  clima, energia, loop e orientação. As medidas ficam guardadas (`ativos.medidas_json`): ninguém mede de novo.
- `buscar`: acha os melhores itens pelo que o projeto pede (tipo, clima, energia, duração, orientação, palavras).
- Cada importação anota a licença da fonte em `<biblioteca>/licencas/` (D18), com cópia do texto se houver.

Etiquetas (por perfil, como o resto da biblioteca): `tipo-<tipo>`, `clima-<clima>`, `energia-<baixa|media|alta>`,
`loop`, `orientacao-<vertical|horizontal|quadrado>` e as palavras do nome do arquivo e das pastas.
Efeitos ganham também as etiquetas antigas do `importar-sons` (`efeito`, `som-<nome>`), para a montagem achá-los.
Só biblioteca padrão + FFmpeg.
"""

import array
import json
import math
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import ff
from .biblioteca import TIPOS, _etiqueta, _limpo, conferir_licenca, restricao
from .efeitos import etiquetas_do_nome
from .rede import ErroProvedor

# tipo do acervo → tipo de arquivo da biblioteca
TIPOS_ACERVO = {"trilha": "audio", "efeito": "audio", "sonoplastia": "audio", "ambiente": "audio",
                "imagem": "imagem", "video": "video"}
CLIMAS = ("calmo", "alegre", "epico", "tenso", "inspirador", "curioso", "reflexivo")  # os mesmos do roteiro
# Palavras de nome de arquivo (pt e en) que sugerem o clima. A primeira que aparecer vale.
_PALAVRAS_CLIMA = {
    "calmo": {"calmo", "calma", "calm", "relax", "relaxing", "chill", "peaceful", "soft", "lofi", "ambient"},
    "alegre": {"alegre", "feliz", "happy", "upbeat", "fun", "cheerful", "joyful", "bright"},
    "epico": {"epico", "epic", "cinematic", "trailer", "heroic", "orchestral"},
    "tenso": {"tenso", "tensao", "tense", "suspense", "dark", "horror", "thriller", "mystery"},
    "inspirador": {"inspirador", "inspiring", "inspirational", "uplifting", "motivational", "hope"},
    "curioso": {"curioso", "curious", "playful", "quirky", "funny"},
    "reflexivo": {"reflexivo", "reflective", "sad", "emotional", "melancholy", "piano", "nostalgic"},
}
NIVEIS_ENERGIA = ("baixa", "media", "alta")
ORIENTACOES = ("vertical", "horizontal", "quadrado")
TAXA_MEDIR_HZ = 22050   # até 11 kHz: a 4 kHz, insetos, sinos e brilhos pareciam silêncio (K69)
SEGUNDOS_MEDIDOS = 60   # lê no máximo 1 min do áudio (a duração real vem do ffprobe)
PRAZO_MEDIR_S = 120


class ErroAcervo(ValueError):
    pass


# ------------------------------------------------------------------ medidas

def nivel_energia(energia):
    """0–1 → 'baixa' (< 0,4), 'media' (< 0,7) ou 'alta'."""
    if energia is None:
        return None
    return "baixa" if energia < 0.4 else "media" if energia < 0.7 else "alta"


def orientacao(largura, altura):
    if not largura or not altura:
        return None
    razao = largura / altura
    return "vertical" if razao < 0.9 else "horizontal" if razao > 1.1 else "quadrado"


def _sondar(arquivo):
    from .percepcao import sondar
    return sondar(arquivo, "format=duration:stream=codec_type,width,height:stream_disposition=attached_pic")


def _duracao(dados):
    try:
        return round(float(dados.get("format", {}).get("duration")), 2)
    except (TypeError, ValueError):
        return None


def _energia_audio(arquivo):
    """(energia 0–1, rms por janela de 10 ms) dos primeiros 60 s. Silêncio → ErroProvedor."""
    proc = ff.rodar(["ffmpeg", "-nostdin", "-v", "error", "-t", str(SEGUNDOS_MEDIDOS), "-i", str(arquivo), "-ac", "1",
                     "-ar", str(TAXA_MEDIR_HZ), "-f", "s16le", "-"], prazo=PRAZO_MEDIR_S, binario=True)
    if proc.returncode != 0 or not proc.stdout:
        raise ErroProvedor("não consegui ler o áudio")
    amostras = array.array("h")
    amostras.frombytes(proc.stdout[: len(proc.stdout) // 2 * 2])
    passo = TAXA_MEDIR_HZ // 100
    janelas = [math.sqrt(sum(x * x for x in amostras[i:i + passo]) / passo) / 32768
               for i in range(0, len(amostras) - passo + 1, passo)]
    if not janelas or max(janelas) <= 0:
        raise ErroProvedor("áudio em silêncio")
    rms = math.sqrt(sum(e * e for e in janelas) / len(janelas))
    db = 20 * math.log10(max(rms, 1e-9))
    if db < -60:
        raise ErroProvedor(f"áudio quase em silêncio ({db:.0f} dB)")
    return round(min(1.0, max(0.0, (db + 40) / 32)), 2), janelas  # mesma escala da trilha (−40 dB → 0, −8 → 1)


def _parece_loop(janelas, duracao):
    """Fim e começo com o mesmo nível (até 3 dB) e sem silêncio: a emenda não pula. Só para sons de 2 s ou mais
    lidos até o fim (o loop é um indício; o nome com 'loop' também vale)."""
    if not duracao or duracao < 2 or duracao > SEGUNDOS_MEDIDOS or len(janelas) < 60:
        return False
    def db(trecho):
        return 20 * math.log10(max(math.sqrt(sum(e * e for e in trecho) / len(trecho)), 1e-9))
    ini, fim = db(janelas[:30]), db(janelas[-30:])
    return ini > -45 and fim > -45 and abs(ini - fim) <= 3


def medir(arquivo, tipo):
    """Medidas do arquivo para o tipo do acervo. Áudio: duracao_s, energia, bpm (trilha), loop.
    Imagem e vídeo: largura, altura, orientacao (vídeo também duracao_s). Arquivo ilegível → ErroProvedor."""
    base = TIPOS_ACERVO[tipo]
    dados = _sondar(arquivo)
    duracao = _duracao(dados)
    if base == "audio":
        if not any(s.get("codec_type") == "audio" for s in dados.get("streams", [])):
            raise ErroProvedor("o arquivo não tem áudio")
        energia, janelas = _energia_audio(arquivo)
        medidas = {"duracao_s": duracao, "energia": energia, "loop": _parece_loop(janelas, duracao)}
        if tipo == "trilha":
            medidas["bpm"] = _bpm(arquivo, duracao)
        return medidas
    video = next((s for s in dados.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video or not video.get("width") or not video.get("height"):
        raise ErroProvedor("não consegui ler o tamanho da imagem")
    medidas = {"largura": int(video["width"]), "altura": int(video["height"]),
               "orientacao": orientacao(int(video["width"]), int(video["height"]))}
    if base == "video":
        if not duracao:
            raise ErroProvedor("o vídeo não tem duração legível")
        medidas["duracao_s"] = duracao
    return medidas


def _bpm(arquivo, duracao):
    """BPM pela medição da trilha (K21); trilha curta, sem batida clara ou ilegível → None."""
    if not duracao or duracao < 3:
        return None
    from .trilha import medir_ritmo
    try:
        return medir_ritmo(arquivo, SEGUNDOS_MEDIDOS).get("bpm")
    except ErroProvedor:
        return None


# ------------------------------------------------------------------ etiquetas

def _palavras(arquivo, pasta):
    """Palavras do nome do arquivo e das pastas abaixo da pasta importada (sem números soltos)."""
    rel = Path(arquivo).relative_to(pasta)
    partes = [*rel.parent.parts, rel.stem]
    return [p for parte in partes for p in _etiqueta(parte).split("-") if p and not p.isdigit()]


def clima_do_nome(palavras):
    for p in palavras:
        for clima, termos in _PALAVRAS_CLIMA.items():
            if p in termos:
                return clima
    return None


def etiquetas(arquivo, pasta, tipo, medidas, clima=None):
    palavras = _palavras(arquivo, pasta)
    clima = clima or clima_do_nome(palavras)
    tags = [f"tipo-{tipo}"]
    if clima:
        tags.append(f"clima-{clima}")
    if medidas.get("energia") is not None:
        tags.append(f"energia-{nivel_energia(medidas['energia'])}")
    if medidas.get("loop") or "loop" in palavras:
        tags.append("loop")
    if medidas.get("orientacao"):
        tags.append(f"orientacao-{medidas['orientacao']}")
    if tipo == "efeito":  # compatível com o importar-sons e a escolha de efeitos da montagem
        tags += etiquetas_do_nome(Path(arquivo).name)
    if tipo == "trilha":  # compatível com a escolha de trilha do `produzir` (busca "trilha" + clima)
        tags += ["trilha"] + ([clima] if clima else [])
    return list(dict.fromkeys(tags + palavras)), clima


# ------------------------------------------------------------------ licença da fonte

def _conferir_arquivo_licenca(arquivo_licenca):
    origem = Path(arquivo_licenca)
    if not origem.is_file():
        raise FileNotFoundError(f"arquivo de licença não encontrado: {origem}")
    return origem


def anotar_licenca(biblioteca, licenca, fonte, *, link=None, arquivo_licenca=None):
    """Guarda em <biblioteca>/licencas/ a licença da fonte (D18): um resumo e, se houver, cópia do texto."""
    codigo, regras = conferir_licenca(licenca)
    pasta = Path(biblioteca.raiz) / "licencas"
    pasta.mkdir(parents=True, exist_ok=True)
    nome = _etiqueta(fonte) or "fonte"
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    copia = None
    if arquivo_licenca:
        origem = _conferir_arquivo_licenca(arquivo_licenca)
        copia = pasta / f"{nome}-{codigo}{origem.suffix.lower() or '.txt'}"
        if copia.resolve() != origem.resolve():  # já é a cópia guardada: nada a copiar
            shutil.copyfile(origem, copia)
    with open(pasta / f"{nome}.txt", "a", encoding="utf-8") as f:
        f.write(f"{agora} · fonte: {_limpo(fonte)} · licença: {regras['nome']} ({codigo}) · "
                f"uso comercial: {'sim' if regras['comercial'] else 'não'} · crédito: "
                f"{'obrigatório' if regras['credito'] else 'não'}"
                + (f" · link: {_limpo(link)}" if link else "") + (f" · texto: {copia.name}" if copia else "") + "\n")
    return pasta / f"{nome}.txt"


# ------------------------------------------------------------------ importação

def importar_pasta(biblioteca, pasta, tipo, licenca, fonte, *, clima=None, link=None, autor=None, perfil=None,
                   arquivo_licenca=None, medir_arquivo=medir):
    """Guarda cada arquivo do tipo na pasta (e subpastas) no acervo, medido e etiquetado.

    Devolve (importados, problemas). Licença recusada: nada entra (lança ErroLicenca antes de abrir a pasta).
    """
    if tipo == "som":
        if clima is not None:
            raise ErroAcervo("--clima não vale com --tipo som: o clima vem do nome de cada som")
        return importar_sons_soltos(biblioteca, pasta, licenca, fonte, link=link, autor=autor, perfil=perfil,
                                    arquivo_licenca=arquivo_licenca, medir_arquivo=medir_arquivo)
    if tipo == "auto":
        return _importar_por_subpasta(biblioteca, pasta, licenca, fonte, clima=clima, link=link, autor=autor,
                                      perfil=perfil, arquivo_licenca=arquivo_licenca, medir_arquivo=medir_arquivo)
    if tipo not in TIPOS_ACERVO:
        raise ErroAcervo(f"tipo {tipo!r} desconhecido (use: {', '.join(TIPOS_ACERVO)}, auto ou som)")
    if clima is not None and clima not in CLIMAS:
        raise ErroAcervo(f"clima {clima!r} desconhecido (use: {', '.join(CLIMAS)})")
    conferir_licenca(licenca)
    if arquivo_licenca:
        _conferir_arquivo_licenca(arquivo_licenca)  # antes de importar: nada entra sem a licença anotada (D18)
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FileNotFoundError(f"pasta não encontrada: {pasta}")
    extensoes = TIPOS[TIPOS_ACERVO[tipo]]
    arquivos = sorted(a for a in pasta.rglob("*") if a.is_file() and a.suffix.lower() in extensoes
                      and not a.name.endswith(".parcial"))
    importados, problemas = [], []
    for arq in arquivos:
        try:
            medidas = medir_arquivo(arq, tipo)
            tags, clima_arq = etiquetas(arq, pasta, tipo, medidas, clima)
            ativo = biblioteca.adicionar(arq, licenca, fonte, autor=autor, link=link, titulo=arq.stem, tags=tags,
                                         perfil=perfil, provedor="acervo",
                                         parametros={"tipo_acervo": tipo, "clima": clima_arq})
            medidas = {**(ativo.get("medidas") or {}), **medidas}  # mesmo arquivo com outro tipo: soma, não apaga
            biblioteca.gravar_medidas(ativo["hash"], medidas)
        except (ValueError, OSError, ErroProvedor) as e:  # licença, arquivo ilegível ou mudo: os outros seguem
            problemas.append(f"{arq.relative_to(pasta)}: {e}")
            continue
        ativo["medidas"] = medidas
        importados.append(ativo)
    if importados:
        anotar_licenca(biblioteca, licenca, fonte, link=link, arquivo_licenca=arquivo_licenca)
    return importados, problemas


# Nome da subpasta → tipo do acervo (`--tipo auto`, K65): trilhas/, efeitos/, sonoplastia/, ambiente/...
SUBPASTAS = {"trilha": "trilha", "trilhas": "trilha", "musica": "trilha", "musicas": "trilha",
             "efeito": "efeito", "efeitos": "efeito", "sonoplastia": "sonoplastia", "sonoplastias": "sonoplastia",
             "ambiente": "ambiente", "ambientes": "ambiente", "imagem": "imagem", "imagens": "imagem",
             "video": "video", "videos": "video"}


def _importar_por_subpasta(biblioteca, pasta, licenca, fonte, **opcoes):
    """`--tipo auto`: cada subpasta de 1º nível com nome conhecido vira um tipo. Arquivos soltos na raiz ou em
    pasta de nome desconhecido não entram (vão para os problemas). Devolve (importados, problemas)."""
    conferir_licenca(licenca)
    if opcoes.get("clima") is not None and opcoes["clima"] not in CLIMAS:
        raise ErroAcervo(f"clima {opcoes['clima']!r} desconhecido (use: {', '.join(CLIMAS)})")
    if opcoes.get("arquivo_licenca"):
        _conferir_arquivo_licenca(opcoes["arquivo_licenca"])
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FileNotFoundError(f"pasta não encontrada: {pasta}")
    todos = {e for exts in TIPOS.values() for e in exts}
    importados, problemas, achou = [], [], False
    for item in sorted(pasta.iterdir()):
        if item.is_file():
            if item.suffix.lower() in todos:
                problemas.append(f"{item.name}: fora de uma subpasta de tipo (trilhas, efeitos, sonoplastia, "
                                 "ambiente, imagens, videos)")
            continue
        tipo = SUBPASTAS.get(_etiqueta(item.name))
        if tipo is None:
            if any(a.is_file() and a.suffix.lower() in todos for a in item.rglob("*")):
                problemas.append(f"{item.name}/: pasta sem tipo conhecido (use trilhas, efeitos, sonoplastia, "
                                 "ambiente, imagens ou videos)")
            continue
        achou = True
        i, p = importar_pasta(biblioteca, item, tipo, licenca, fonte, **opcoes)
        importados += i
        problemas += [f"{item.name}/{x}" for x in p]
    if not achou and not problemas:
        problemas.append("nenhuma subpasta de tipo (trilhas, efeitos, sonoplastia, ambiente, imagens, videos)")
    return importados, problemas


# ------------------------------------------------------------------ busca

# Não dizem nada sobre o som pedido (K68). "sem" fica de fora de propósito: "sem voz" não é "voz".
_SEM_SENTIDO = {"a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
                "com", "e", "ao", "por", "para", "som", "sons", "barulho", "ruido", "efeito", "efeitos"}


def _grupos_de_palavras(palavras):
    """(exigidos, preferidos): cada palavra vira os termos que valem por ela (português → inglês, config/sons.toml).

    "som de chuva" vale "chuva" (K68). As outras palavras vazias do config ("forte", "leve") só desempatam: "vento
    forte" traz todos os ventos, com o forte primeiro. Se só houver palavras vazias ("som ambiente"), elas valem."""
    if not palavras:
        return [], []
    from .sonoplastia import carregar_termos, chaves

    termos = carregar_termos()
    partes = [parte for p in palavras for parte in _etiqueta(p).split("-") if parte]
    partes = list(dict.fromkeys(partes))
    partes = [p for p in partes if p not in _SEM_SENTIDO] or partes
    exigidas = [p for p in partes if p == "sem" or p not in termos["vazias"]] or partes
    return ([chaves(p, termos) for p in exigidas], [chaves(p, termos) for p in partes if p not in exigidas])


def buscar(biblioteca, *, tipo=None, clima=None, energia=None, duracao=None, orientacao=None, palavras=(),
           loop=None, perfil=None, limite=10):
    """Itens do acervo que atendem aos filtros, os melhores primeiro.

    duracao (s): trilha e ambiente preferem as que cobrem o tempo (a montagem faz o loop das curtas); efeito,
    sonoplastia e vídeo preferem a mais próxima. Sem medidas, o item vai para o fim.
    """
    for valor, aceitos, nome in ((tipo, TIPOS_ACERVO, "tipo"), (clima, CLIMAS, "clima"),
                                 (energia, NIVEIS_ENERGIA, "energia"), (orientacao, ORIENTACOES, "orientação")):
        if valor is not None and valor not in aceitos:
            raise ErroAcervo(f"{nome} {valor!r} desconhecido (use: {', '.join(aceitos)})")
    if int(limite) < 1:
        raise ErroAcervo("o limite precisa ser 1 ou mais")
    tags = [f"tipo-{tipo}"] if tipo else []
    if clima:
        tags.append(f"clima-{clima}")
    if energia:
        tags.append(f"energia-{energia}")
    if orientacao:
        tags.append(f"orientacao-{orientacao}")
    if loop:
        tags.append("loop")
    grupos, preferidos = _grupos_de_palavras(palavras)  # "chuva" também acha "rain" (K65)
    base = TIPOS_ACERVO.get(tipo) if tipo else None
    achados = [a for a in biblioteca.buscar(tags, tipo=base, perfil=perfil, limite=5000)
               if any(t.startswith("tipo-") for t in a["tags"])  # só o que entrou pelo acervo
               and all(g & set(a["tags"]) for g in grupos)]
    if loop is False:
        achados = [a for a in achados if "loop" not in a["tags"]]

    def nota(a):
        dur = (a.get("medidas") or {}).get("duracao_s")
        if duracao is None:
            return (0, 0)
        if dur is None:
            return (2, 0)
        if tipo in ("trilha", "ambiente"):
            return (0, dur - duracao) if dur >= duracao else (1, duracao - dur)
        return (0, abs(dur - duracao))
    return sorted(achados, key=lambda a: (-sum(bool(g & set(a["tags"])) for g in preferidos), nota(a)))[: int(limite)]


def resumo(ativo, tipo=None, clima=None):
    """Dicionário enxuto para agentes (JSON): caminho, tipo, clima, medidas, licença e crédito.

    tipo/clima: os pedidos na busca (o mesmo arquivo pode ter entrado com mais de um tipo ou clima)."""
    tags = ativo.get("tags", [])
    return {
        "hash": ativo["hash"], "titulo": ativo.get("titulo"), "caminho": ativo.get("caminho"),
        "tipo": tipo or next((t[5:] for t in tags if t.startswith("tipo-")), None),
        "clima": clima or next((t[6:] for t in tags if t.startswith("clima-")), None),
        "medidas": ativo.get("medidas") or {}, "licenca": ativo["licenca"], "uso_comercial": ativo["uso_comercial"],
        "restricao": restricao(ativo["licenca"]),
        "fonte": ativo["fonte"], "autor": ativo.get("autor"), "link": ativo.get("link"), "etiquetas": tags,
    }



# ------------------------------------------------------------------ busca e uso pelos agentes (K48, spec 23)

LIMITE_AGENTES = 50
_HASH_CURTO = re.compile(r"^[0-9a-f]{12,64}$")


def buscar_para_agentes(biblioteca, filtros=None, perfil=None):
    """Lista de resumos (JSON) para agentes: mesmos filtros do `acervo buscar`. ErroAcervo se algum for inválido.

    filtros: {"tipo", "clima", "energia", "duracao", "orientacao", "palavras", "loop", "limite"} (todos opcionais).
    """
    f = dict(filtros or {})
    desconhecidos = set(f) - {"tipo", "clima", "energia", "duracao", "orientacao", "palavras", "loop", "limite"}
    if desconhecidos:
        raise ErroAcervo(f"filtro desconhecido: {', '.join(sorted(desconhecidos))}")
    duracao = f.get("duracao")
    if duracao is not None:
        if isinstance(duracao, bool) or not isinstance(duracao, (int, float, str)):
            raise ErroAcervo("duração precisa ser um número de segundos")
        try:
            duracao = float(duracao)
        except ValueError:
            raise ErroAcervo("duração precisa ser um número de segundos") from None
        if not (0 < duracao <= 3600) or math.isnan(duracao):
            raise ErroAcervo("duração precisa ficar entre 0 e 3600 segundos")
    palavras = f.get("palavras") or []
    if isinstance(palavras, str):
        palavras = [palavras]
    if not isinstance(palavras, list) or not all(isinstance(p, str) for p in palavras) or len(palavras) > 10:
        raise ErroAcervo("palavras precisa ser uma lista de até 10 textos")
    loop = f.get("loop")
    if loop is not None and not isinstance(loop, bool):
        raise ErroAcervo("loop precisa ser verdadeiro ou falso")
    limite = f.get("limite", 10)
    if isinstance(limite, bool) or not isinstance(limite, int):
        raise ErroAcervo("o limite precisa ser um número inteiro")
    limite = min(int(limite), LIMITE_AGENTES)
    for chave in ("tipo", "clima", "energia", "orientacao"):
        if f.get(chave) is not None and not isinstance(f[chave], str):
            raise ErroAcervo(f"{chave} precisa ser um texto")
    achados = buscar(biblioteca, tipo=f.get("tipo") or None, clima=f.get("clima") or None,
                     energia=f.get("energia") or None, duracao=duracao, orientacao=f.get("orientacao") or None,
                     palavras=[p[:40] for p in palavras], loop=loop, perfil=perfil, limite=limite)
    return [dict(resumo(a, f.get("tipo") or None, f.get("clima") or None), arquivo=str(biblioteca.caminho(a)))
            for a in achados]


def achar_por_hash(biblioteca, inicio, perfil=None):
    """Ativo visível pelo hash inteiro ou pelos 12+ primeiros caracteres. ErroAcervo se faltar ou for ambíguo."""
    inicio = str(inicio or "").strip().lower()
    if not _HASH_CURTO.fullmatch(inicio):
        raise ErroAcervo("hash inválido: use o hash inteiro ou os 12 primeiros caracteres")
    hashes = [l["hash"] for l in biblioteca.con.execute(
        "SELECT hash FROM ativos WHERE substr(hash, 1, ?) = ? ORDER BY hash LIMIT 6", (len(inicio), inicio))]
    visiveis = [a for a in (biblioteca.obter(h, perfil) for h in hashes) if a]
    if not visiveis:
        raise ErroAcervo("nenhum item do acervo com esse hash (ou sem licença aceita)")
    if len(visiveis) > 1:
        lista = ", ".join(f"{a['hash'][:16]} ({_limpo(a.get('titulo')) or '?'})" for a in visiveis[:5])
        raise ErroAcervo(f"mais de um item começa com esse hash: {lista}. Use mais caracteres")
    return visiveis[0]


def linha_credito(ativo):
    """Uma linha de crédito para creditos.txt (D18): título, autor, licença, fonte, link e se é obrigatório."""
    from .biblioteca import LICENCAS

    regras = LICENCAS.get(ativo["licenca"], {})
    partes = [_limpo(ativo.get("titulo")) or Path(ativo["caminho"]).stem]
    if ativo.get("autor"):
        partes.append(f"por {_limpo(ativo['autor'])}")
    partes += [regras.get("nome", ativo["licenca"]), _limpo(ativo.get("fonte")) or "fonte?"]
    if ativo.get("link"):
        partes.append(_limpo(ativo["link"]))
    partes.append("crédito obrigatório" if regras.get("credito") else "crédito opcional")
    if regras.get("restricao"):
        partes.append(regras["restricao"])
    return " — ".join(partes)


def _nome_legivel(ativo, origem):
    base = _etiqueta(ativo.get("titulo") or "")[:60].strip("-") or ativo["hash"][:12]
    return base + origem.suffix.lower()


def _fora_do_git(pasta, nome):
    """Põe o arquivo no .gitignore da pasta (K68): som que não pode ser redistribuído não vai para o GitHub."""
    ignorar = pasta / ".gitignore"
    if ignorar.is_symlink() or (ignorar.exists() and not ignorar.is_file()):
        raise ErroAcervo(".gitignore da pasta não é um arquivo comum")
    atual = ignorar.read_bytes() if ignorar.is_file() else b""
    linha = f"/{nome}".encode("utf-8")
    linhas = atual.splitlines()
    ultima = max((i for i, l in enumerate(linhas) if l == linha), default=None)
    # no Git vale a última regra: um "!*.wav" depois da nossa linha traria o som de volta
    if ultima is None or any(l.startswith(b"!") for l in linhas[ultima + 1:]):
        with open(ignorar, "ab") as f:
            f.write((b"\n" if atual and not atual.endswith(b"\n") else b"") + linha + b"\n")


def usar(biblioteca, inicio_hash, para, perfil=None):
    """Copia um item do acervo para a pasta `para` e anota o crédito em <para>/creditos.txt (K48).

    Devolve {"arquivo", "copiado", "credito", "hash", "licenca", "restricao"}. Item com restrição na licença entra
    no .gitignore da pasta antes de ser copiado (K68). Nunca sobrescreve outro arquivo; recusa pasta
    dentro do próprio acervo ou que seja um arquivo.
    """
    from .biblioteca import _hash

    ativo = achar_por_hash(biblioteca, inicio_hash, perfil)
    origem = biblioteca.caminho(ativo)
    if not origem.is_file():
        raise ErroAcervo("o arquivo deste item sumiu do acervo")
    destino = Path(para)
    if destino.exists() and not destino.is_dir():
        raise ErroAcervo(f"o destino não é uma pasta: {destino}")
    raiz = Path(biblioteca.raiz).resolve()
    proibidas = [raiz, raiz.parent] if raiz.parent.name == "dados" else [raiz]
    alvo_resolvido = destino.resolve()
    for p in proibidas:
        try:
            alvo_resolvido.relative_to(p)
        except ValueError:
            continue
        raise ErroAcervo("o destino não pode ficar dentro do acervo (dados/)")
    destino.mkdir(parents=True, exist_ok=True)
    creditos = destino / "creditos.txt"
    if creditos.is_symlink() or (creditos.exists() and not creditos.is_file()):
        raise ErroAcervo("creditos.txt da pasta não é um arquivo comum")
    # lido antes de copiar: arquivo nunca fica sem crédito (texto em outra codificação não impede)
    atuais = creditos.read_text(encoding="utf-8", errors="replace").splitlines() if creditos.is_file() else []
    nome = _nome_legivel(ativo, origem)
    arquivo, n, copiado = destino / nome, 1, False
    while arquivo.exists():
        if arquivo.is_file() and not arquivo.is_symlink() and _hash(arquivo) == ativo["hash"]:
            break  # o mesmo arquivo já está lá
        n += 1
        arquivo = destino / f"{Path(nome).stem}_{n}{Path(nome).suffix}"
    proibido = restricao(ativo["licenca"])
    if proibido:
        _fora_do_git(destino, arquivo.name)
    if not arquivo.exists():
        temporario = arquivo.with_name(arquivo.name + ".parcial")
        try:
            shutil.copyfile(origem, temporario)
            temporario.replace(arquivo)
        except OSError:  # disco cheio: não deixa pedaço do som na pasta
            temporario.unlink(missing_ok=True)
            raise
        copiado = True
    credito = f"{arquivo.name}: {linha_credito(ativo)}"
    if credito not in atuais:
        with open(creditos, "a", encoding="utf-8") as f:
            f.write(credito + "\n")
    return {"arquivo": str(arquivo), "copiado": copiado, "credito": credito, "hash": ativo["hash"],
            "licenca": ativo["licenca"], "restricao": proibido}


# ------------------------------------------------------------------ itens antigos, lista de compras e abastecer (K65)

def _sem_jamendo(ativo):
    """Jamendo fora (D29): a API dele só é grátis para uso não comercial. O arquivo fica guardado, sem uso."""
    texto = " ".join(str(ativo.get(c) or "") for c in ("fonte", "link", "provedor")).lower()
    return "jamendo" not in texto


def _palavras_do_titulo(titulo):
    return [p for p in _etiqueta(titulo or "").split("-") if p and not p.isdigit()]


def atualizar(biblioteca, *, medir_arquivo=medir):
    """Mede e etiqueta o que entrou antes do acervo (K65): efeitos do `importar-sons` e trilhas baixadas.

    Devolve {"atualizados": [ativos], "pulados": [(titulo, motivo)]}. Nada é baixado nem apagado.
    """
    linhas = biblioteca.con.execute(
        "SELECT DISTINCT a.hash FROM ativos a JOIN ativo_perfil l ON l.hash = a.hash WHERE a.tipo = 'audio' "
        "ORDER BY a.id").fetchall()
    atualizados, pulados, fontes, sem_tipo = [], [], set(), 0
    for linha in linhas:
        digest = linha["hash"]
        perfis = [l["perfil"] for l in biblioteca.con.execute(
            "SELECT perfil FROM ativo_perfil WHERE hash = ? ORDER BY perfil", (digest,))]
        for perfil in perfis:
            ativo = biblioteca.obter(digest, perfil or None)
            if not ativo or any(t.startswith("tipo-") for t in ativo["tags"]):
                continue  # licença não aceita (invisível) ou já está no acervo
            titulo = ativo.get("titulo") or digest[:12]
            tipo = "efeito" if "efeito" in ativo["tags"] else "trilha" if "trilha" in ativo["tags"] else None
            if tipo is None:  # áudio guardado por outro caminho (ex.: buscar_midia): fica como está
                sem_tipo += 1
                continue
            if not _sem_jamendo(ativo):
                pulados.append((titulo, "veio do Jamendo (uso comercial não liberado pela API; fica sem uso)"))
                continue
            arq = biblioteca.caminho(ativo)
            try:
                medidas = {**(ativo.get("medidas") or {}), **medir_arquivo(arq, tipo)}
            except (OSError, ErroProvedor) as e:
                pulados.append((titulo, f"arquivo ilegível: {e}"))
                continue
            clima = next((t for t in ativo["tags"] if t in CLIMAS), None)
            palavras = _palavras_do_titulo(titulo)
            tags, _ = etiquetas(Path(f"{'-'.join(palavras) or 'som'}.mp3"), Path("."), tipo, medidas, clima)
            biblioteca.adicionar_tags(digest, tags, perfil=perfil or None)
            biblioteca.gravar_medidas(digest, medidas)
            fontes.add((ativo["licenca"], ativo.get("fonte") or "fonte", ativo.get("link")))
            atualizados.append(biblioteca.obter(digest, perfil or None))
    if sem_tipo:
        pulados.append((f"{sem_tipo} outros áudios", "não são efeito nem trilha; ficam como estão"))
    for licenca, fonte, link in sorted(fontes, key=lambda f: (f[0], f[1], f[2] or "")):
        anotar_licenca(biblioteca, licenca, fonte, link=link)
    return {"atualizados": atualizados, "pulados": pulados}


def medir_de_novo(biblioteca, *, medir_arquivo=medir):
    """Mede de novo a energia e o loop de todos os áudios do acervo (K69: a medição passou a ouvir os agudos).

    A etiqueta de energia corrigida à mão no painel (K48) fica: é a que não bate com a medida antiga. Arquivo que
    falhar fica como está. Devolve {"medidos": n, "mudaram": [(titulo, antes, depois)], "loops": n,
    "pulados": [(titulo, motivo)]}.
    """
    linhas = biblioteca.con.execute(
        "SELECT l.hash, l.perfil FROM ativo_perfil l JOIN ativos a ON a.hash = l.hash WHERE a.tipo = 'audio' "
        "ORDER BY a.id, l.perfil").fetchall()
    medidos, loops, mudaram, pulados, vistos = 0, 0, [], [], set()
    for linha in linhas:
        digest = linha["hash"]
        if digest in vistos:
            continue
        ativo = biblioteca.obter(digest, linha["perfil"] or None)
        if not ativo or not any(t.startswith("tipo-") for t in ativo["tags"]):
            continue  # licença não aceita, ou fora do acervo neste perfil
        vistos.add(digest)
        titulo = ativo.get("titulo") or digest[:12]
        try:
            novas = medir_arquivo(biblioteca.caminho(ativo), "ambiente")  # sem o BPM, que não muda
        except (OSError, ErroProvedor) as e:
            pulados.append((titulo, str(e)))
            continue
        antigas = ativo.get("medidas") or {}
        antes, depois = nivel_energia(antigas.get("energia")), nivel_energia(novas["energia"])
        biblioteca.gravar_medidas(digest, {**antigas, "energia": novas["energia"], "loop": novas["loop"]})
        medidos += 1
        etiqueta = {t[8:] for t in ativo["tags"] if t.startswith("energia-")}
        if len(etiqueta) != 1 or etiqueta == {antes}:  # duas etiquetas são sobra de reimportação, não correção
            if etiqueta != {depois}:
                biblioteca.trocar_etiquetas(digest, lambda t: t.startswith("energia-"), [f"energia-{depois}"])
                mudaram.append((titulo, antes, depois))
        tinha = "loop" in ativo["tags"]
        do_nome = "loop" in _palavras_do_titulo(titulo) or (tinha and antigas.get("loop") is False)  # ou da pasta
        loop = novas["loop"] or do_nome
        if loop != tinha:
            loops += 1
            biblioteca.trocar_etiquetas(digest, lambda t: t == "loop", ["loop"] if loop else [])
    return {"medidos": medidos, "mudaram": mudaram, "loops": loops, "pulados": pulados}


def faltando(biblioteca, saidas="saidas", *, perfil=None):
    """Lista de compras do K50: sons pedidos pelos roteiros sem arquivo (relatorio.json de cada vídeo em `saidas`),
    climas sem trilha e quantos itens há de cada tipo."""
    pedidos = {}
    pasta = Path(saidas)
    for rel in sorted(pasta.glob("*/relatorio.json")) if pasta.is_dir() else []:
        try:
            dados = json.loads(rel.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lista = dados.get("sons_faltando") if isinstance(dados, dict) else None
        for f in lista if isinstance(lista, list) else []:
            som = str((f or {}).get("som") or "").strip().lower()[:80] if isinstance(f, dict) else ""
            if som:
                pedidos.setdefault(som, set()).add(rel.parent.name)
    contagem = {t: len(buscar(biblioteca, tipo=t, perfil=perfil, limite=5000)) for t in TIPOS_ACERVO}
    climas_sem_trilha = [c for c in CLIMAS if not buscar(biblioteca, tipo="trilha", clima=c, perfil=perfil, limite=1)]
    sons = sorted(({"som": s, "videos": sorted(v)} for s, v in pedidos.items()),
                  key=lambda x: (-len(x["videos"]), x["som"]))
    return {"sons": sons, "climas_sem_trilha": climas_sem_trilha, "quantos": contagem}


def importar_arquivo(biblioteca, arquivo, tipo, licenca, fonte, *, autor=None, link=None, titulo=None,
                     palavras_extra=(), perfil=None, medir_arquivo=medir, provedor="acervo", anotar=True):
    """Um arquivo com licença própria (abastecer, gerar-sons): medido, etiquetado e com a licença anotada."""
    if tipo not in TIPOS_ACERVO:
        raise ErroAcervo(f"tipo {tipo!r} desconhecido (use: {', '.join(TIPOS_ACERVO)})")
    arquivo = Path(arquivo)
    medidas = medir_arquivo(arquivo, tipo)
    nome = "-".join(_palavras_do_titulo(titulo) + [p for e in palavras_extra for p in _palavras_do_titulo(e)])
    tags, clima = etiquetas(Path(f"{nome or arquivo.stem}{arquivo.suffix}"), Path("."), tipo, medidas)
    ativo = biblioteca.adicionar(arquivo, licenca, fonte, autor=autor, link=link, titulo=titulo or arquivo.stem,
                                 tags=tags, perfil=perfil, provedor=provedor,
                                 parametros={"tipo_acervo": tipo, "clima": clima})
    medidas = {**(ativo.get("medidas") or {}), **medidas}
    biblioteca.gravar_medidas(ativo["hash"], medidas)
    if anotar:
        anotar_licenca(biblioteca, licenca, fonte, link=link)
    ativo["medidas"] = medidas
    return ativo


# Duração aceita por tipo ao abastecer (s): efeito curto para corte, sonoplastia curta, ambiente que dá loop.
DURACAO_ABASTECER = {"efeito": (0.1, 3.0), "sonoplastia": (0.2, 10.0), "ambiente": (8.0, 180.0)}
MAX_ABASTECER = 30  # arquivos por execução: poucos de cada vez, para respeitar o limite do Openverse


def abastecer(roteador, biblioteca, tipo, palavras, *, quantos=2, perfil=None, baixar_arquivo=None,
              aviso=None, medir_arquivo=medir):
    """Busca no Openverse (Freesound e Wikimedia; sem Jamendo, D29) sons CC0 ou CC BY com autor e importa.

    palavras: em português (traduzidas pelo config/sons.toml). Devolve (importados, problemas).
    """
    import tempfile

    from .midia import _extensao, _parece_pagina, candidatos_aceitos
    from .rede import baixar
    from .roteador import TodosFalharam
    from .sonoplastia import carregar_termos, palavras_do_som

    if tipo not in DURACAO_ABASTECER:
        raise ErroAcervo(f"abastecer serve para {', '.join(DURACAO_ABASTECER)} (trilhas: baixe à mão)")
    if not 1 <= int(quantos) <= 5:
        raise ErroAcervo("quantos precisa ficar entre 1 e 5")
    baixar_arquivo = baixar_arquivo or baixar
    avisar = aviso or (lambda texto: None)
    termos = carregar_termos()
    lo, hi = DURACAO_ABASTECER[tipo]
    importados, problemas, baixados, buscadas = [], [], 0, set()
    for palavra in dict.fromkeys(p.strip().lower() for p in palavras if p and p.strip()):
        chave = _etiqueta(palavra)
        partes = [p for p in palavras_do_som(palavra, termos) if p not in _SEM_SENTIDO] or [chave]
        inteira = termos["termos"].get(chave)  # a frase inteira no config vale antes de palavra por palavra
        traducao = (inteira[0] if inteira else " ".join(
            (termos["termos"].get(p) or termos["termos"].get(p.removesuffix("s")) or [p])[0]
            for p in partes)).replace("-", " ")  # "chuva na janela" → "rain window"
        if traducao in buscadas:
            continue
        buscadas.add(traducao)
        avisar(f"  … {tipo}: buscando '{traducao}' ({palavra}) no Openverse")
        try:
            r = roteador.executar("acervo_abastecer", consulta=traducao, tipo="audio", max_resultados=12,
                                  categoria="sound_effect", usar_cache=False)
        except (TodosFalharam, KeyError) as e:
            problemas.append(f"{palavra}: busca falhou ({e})")
            continue
        aceitos = [c for c in candidatos_aceitos(r.valor) if c["licenca"] in ("cc0", "cc-by")
                   and "jamendo" not in str(c.get("fonte") or "").lower() + str(c.get("url") or "").lower()
                   and (c.get("duracao") is None or lo <= c["duracao"] <= hi)]
        entrou = 0
        with tempfile.TemporaryDirectory() as pasta:
            for i, c in enumerate(aceitos):
                if entrou >= int(quantos) or baixados >= MAX_ABASTECER:
                    break
                extensao = _extensao(c["url"], "audio")
                if extensao is None:
                    problemas.append(f"{palavra}: {c.get('titulo')}: o link não é de um arquivo de áudio")
                    continue
                try:
                    dados = baixar_arquivo(c["url"])
                except (ErroProvedor, ValueError) as e:
                    problemas.append(f"{palavra}: {c.get('titulo')}: {e}")
                    continue
                baixados += 1
                if _parece_pagina(dados):
                    problemas.append(f"{palavra}: {c.get('titulo')}: o link devolveu uma página")
                    continue
                arq = Path(pasta) / f"som_{i}{extensao}"
                arq.write_bytes(dados)
                try:
                    medidas = medir_arquivo(arq, tipo)
                    dur = medidas.get("duracao_s")
                    if dur is not None and not lo <= dur <= hi:  # a duração do Openverse nem sempre é a do arquivo
                        problemas.append(f"{palavra}: {c.get('titulo')}: {dur:.1f} s (fora de {lo:g}–{hi:g} s)")
                        continue
                    ativo = importar_arquivo(biblioteca, arq, tipo, c["licenca"], c.get("fonte") or "Openverse",
                                             autor=c.get("autor"), link=c.get("link"), titulo=c.get("titulo"),
                                             palavras_extra=[" ".join(partes), traducao], perfil=perfil,
                                             medir_arquivo=lambda _a, _t: medidas, provedor=r.provedor)
                except (ValueError, OSError, ErroProvedor) as e:
                    problemas.append(f"{palavra}: {c.get('titulo')}: {e}")
                    continue
                entrou += 1
                importados.append(ativo)
        if not entrou:
            problemas.append(f"{palavra}: nada com CC0 ou CC BY (com autor) em {lo:g}–{hi:g} s")
    return importados, problemas


# ------------------------------------------------------------------ pacotes de sons (K67, Sonniss GDC)

# Som de fundo (ambiente) em nomes de pacotes profissionais: FUNDO_CERTO basta sozinho, até no nome da pasta;
# FUNDO_PROVAVEL, na pasta, só vale acima de 10 s ("wind chime" e "car interior door" curtos são sons de ação).
FUNDO_CERTO = {"ambience", "ambiences", "ambiance", "ambient", "ambiente", "amb", "atmos", "atmosphere",
               "atmospheres", "atmo", "roomtone", "background", "backgrounds", "bg", "drone", "walla"}  # walla: vozes de multidão, sem fala clara
FUNDO_PROVAVEL = {"rain", "wind", "forest", "city", "traffic", "crowd", "night", "birds", "ocean", "waves", "river",
                  "nature", "urban", "storm", "rainstorm", "thunderstorm", "thunder", "chuva", "vento", "cidade",
                  "floresta"}
# Só no nome do arquivo e em som com mais de 10 s: curtos, são sons de ação (uma badalada, um tique de relógio).
FUNDO_LONGO = {"interior", "exterior", "campfire", "bonfire", "bells", "clock", "fridge", "hum", "train", "tram",
               "subway", "boat", "fireworks", "restaurant", "fogueira", "sinos", "relogio", "geladeira", "trem",
               "barco", "fogos", "restaurante"}
# Nunca tocam sozinhos nos cortes, mesmo com nome de efeito ("Gore Impact"): só se o roteiro pedir.
FORA_DOS_CORTES = {"gore", "blood", "bloody", "orc", "orcs", "creature", "creatures", "monster", "monsters", "zombie",
                   "zombies", "growl", "growls", "sangue", "criatura", "criaturas", "monstro", "monstros", "zumbi",
                   "zumbis"}
# Música fica de fora (pelo nome da pasta, só acima de 10 s: "Acme Music" pode ser a editora):
# a trilha entra pelo `--tipo trilha`, que mede BPM e voz.
PALAVRAS_MUSICA = {"music", "musica", "musicas", "musical", "stinger", "stingers", "soundtrack"}
# Só acima de 10 s: "heart beat" curto não é música, e "MUSCInst" (código UCS) curto é uma nota ou tecla.
MUSICA_LONGA = {"beat", "beats", "bpm", "lofi", "musc"}
_NAO_E_AMB = ("ambul", "amber", "ambus", "ambit", "ambig", "ambid", "ambiv", "ambl", "ambro", "ambass")  # inglês
MAX_MEMBRO_ZIP = 500 * 1024 * 1024  # um som de pacote maior que isso não é um som de efeito ou ambiente
DURACAO_MAX_AMBIENTE = 900
# Limites de uma importação por ZIP (K68): o Sonniss GDC tem ~7,5 GB e algumas centenas de sons.
MAX_TOTAL_ZIP = 20 * 1024 ** 3
MAX_SONS_ZIP = 20_000
MAX_COMPRESSAO = 100  # áudio de verdade encolhe pouco; acima disso, em arquivo grande, é ZIP malicioso


_COLADAS = re.compile(  # onde separar: aA, AAa ("AMBForest"), a1 e 1a
    r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Ý])|(?<=[A-ZÀ-Ý])(?=[A-ZÀ-Ý][a-zà-ÿ])"
    r"|(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])")


def _palavras_do_som(*partes):
    """Palavras de cada parte do caminho, também separadas quando vêm coladas: "Whoosh01", "RainHeavy", "AMBForest".

    "BOOM Library" / "BOOM_LIB" é a editora, não uma explosão: a palavra "boom" sai."""
    todas = []
    for parte in partes:
        solto = _COLADAS.sub(" ", parte)
        palavras = [p for t in (parte, solto) for p in _etiqueta(t).split("-") if p and not p.isdigit()]
        if {"library", "lib"} & set(palavras):
            palavras = [p for p in palavras if p != "boom"]
        if "whsh" in palavras:  # código UCS de whoosh
            palavras.append("whoosh")
        todas += palavras
    return list(dict.fromkeys(todas))


def _e_musica(palavras, dur):
    palavras = list(palavras)
    if ("music", "box") in zip(palavras, palavras[1:]):  # caixinha de música é um objeto
        palavras = [p for p in palavras if p != "music"]
    longa = dur > 10 and not _fundo_certo(set(palavras))  # "HeartBeat Ambience" é ambiente
    return bool(set(palavras) & (PALAVRAS_MUSICA | MUSICA_LONGA if longa else PALAVRAS_MUSICA))


def _fundo_certo(palavras):
    return bool(palavras & FUNDO_CERTO) or any(  # "AMBForest", "ATMOSCity" (estilo UCS), não "ambulance"
        p.startswith(("amb", "atmos")) and not p.startswith(_NAO_E_AMB) for p in palavras)


def _com_singular(palavras):
    """Soma o singular das palavras conhecidas ("whooshes" → "whoosh") e junta "room tone"."""
    from .efeitos import FAMILIAS

    conhecidas = set().union(*FAMILIAS.values()) | FUNDO_CERTO | FUNDO_PROVAVEL
    palavras = list(palavras)
    extras = [s for p in palavras for s in (p.removesuffix("s"), p.removesuffix("es")) if s != p and s in conhecidas]
    if ("room", "tone") in zip(palavras, palavras[1:]):
        extras.append("roomtone")
    return list(dict.fromkeys(palavras + extras))


def tipo_do_som(palavras, medidas, pasta=()):
    """Efeito, sonoplastia ou ambiente pelo nome do arquivo e pela duração; None = fica de fora.

    `pasta`: palavras das pastas e do ZIP. Quase sempre é o nome da editora ("BOOM Library"), por isso nunca decide
    que um som é efeito: só tira música e confirma o som de fundo, e só em som com mais de 10 s.
    Até 3 s com nome de efeito (whoosh, impacto…) → efeito; som de fundo com 8 s ou mais → ambiente;
    até 10 s → sonoplastia; mais longo sem nome de fundo → None (pode ser música ou som desenhado longo).
    """
    from .efeitos import FAMILIAS

    dur = (medidas or {}).get("duracao_s")
    if dur is None:
        return None
    if _e_musica(palavras, dur):
        return None
    palavras, pasta = set(_com_singular(palavras)), set(_com_singular(pasta))
    de_efeito = bool(palavras & set().union(*FAMILIAS.values())) and not palavras & FORA_DOS_CORTES
    if dur <= 3 and de_efeito:
        return "efeito"
    if dur > 10:
        if pasta & PALAVRAS_MUSICA and not _fundo_certo(palavras):
            return None
        fundo = (_fundo_certo(palavras) or palavras & (FUNDO_PROVAVEL | FUNDO_LONGO)
                 or pasta & (FUNDO_CERTO | FUNDO_PROVAVEL))
        return "ambiente" if fundo and dur <= DURACAO_MAX_AMBIENTE else None
    if dur >= 8 and (_fundo_certo(palavras) or (palavras & FUNDO_PROVAVEL and not de_efeito)):
        return "ambiente"
    return "sonoplastia"


def _etiquetas_do_som(rel, tipo, medidas, ja=(), do_zip=False):
    """Etiquetas pelo nome do arquivo; as palavras das pastas entram só para a busca, sem as que mudariam a escolha
    dos cortes ("BOOM Library" não faz de tudo um impacto) nem o clima ("Epic Stock Media" não é épico).

    `ja`: etiquetas que o som já tem no acervo. O tipo, o clima e a energia dele valem: dois tipos ou dois climas no
    mesmo som confundem a busca. `do_zip`: a 1ª pasta é o nome do ZIP, igual em todos os sons, e não vira etiqueta."""
    from .efeitos import FAMILIAS

    do_nome = _com_singular(_palavras_do_som(rel.stem))
    tags, _ = etiquetas(Path(rel.name), Path("."), tipo, medidas, clima=clima_do_nome(do_nome))
    if "boom" not in do_nome:
        tags = [t for t in tags if t != "boom"]
    tags += do_nome
    if any(t.startswith("tipo-") and t != f"tipo-{tipo}" for t in ja) or (tipo != "efeito" and "efeito" in ja):
        tags = [t for t in tags if t != "efeito" and not t.startswith(("tipo-", "som-"))]
    for grupo in ("clima-", "energia-"):
        if any(t.startswith(grupo) for t in ja):
            tags = [t for t in tags if not t.startswith(grupo)]
    fora = set().union(*_PALAVRAS_CLIMA.values()) | {"efeito", "trilha", "loop"}
    pastas = rel.parent.parts[1:] if do_zip else rel.parent.parts
    if tipo == "efeito" or "efeito" in ja:
        fora |= set().union(*FAMILIAS.values())
    da_pasta = [p for p in _com_singular(_palavras_do_som(*pastas)) if p not in fora]
    return list(dict.fromkeys(tags + da_pasta))


def _membro_seguro(nome):
    partes = Path(nome.replace("\\", "/")).parts
    return bool(partes) and not nome.startswith(("/", "\\")) and ".." not in partes and ":" not in partes[0]


def _lixo_do_mac(rel):
    return rel.name.startswith("._") or "__MACOSX" in rel.parts


def _sons_de(origem):
    """(caminho relativo, abrir) de cada áudio da pasta, das subpastas e dos ZIPs dentro dela (ou de um ZIP)."""
    import struct
    import zipfile

    origem = Path(origem)
    zips = [origem] if origem.is_file() and origem.suffix.lower() == ".zip" else \
        sorted(z for z in origem.rglob("*") if z.suffix.lower() == ".zip" and z.is_file()
               and not _lixo_do_mac(z.relative_to(origem))) \
        if origem.is_dir() else []
    if origem.is_dir():
        for arq in sorted(a for a in origem.rglob("*") if a.is_file()):
            rel, sufixo = arq.relative_to(origem), arq.suffix.lower()
            if _lixo_do_mac(rel):
                continue
            if sufixo in (".aif", ".aiff"):
                yield rel, None, f"formato {sufixo} não é lido (converta para WAV)"
            elif sufixo in TIPOS["audio"]:
                yield rel, arq, None
    total = sons = 0
    for z in zips:
        try:
            pacote = zipfile.ZipFile(z)
        except (zipfile.BadZipFile, OSError, NotImplementedError, ValueError, struct.error) as e:
            yield Path(z.name), None, f"ZIP ilegível: {e}"
            continue
        with pacote:
            for info in pacote.infolist():
                rel = Path(z.stem) / Path(info.filename.replace("\\", "/"))
                sufixo = rel.suffix.lower()
                if info.is_dir() or _lixo_do_mac(rel):
                    continue
                if sufixo in (".zip", ".aif", ".aiff"):
                    yield rel, None, f"formato {sufixo} não é lido (descompacte ou converta para WAV)"
                    continue
                if sufixo not in TIPOS["audio"]:
                    continue
                if not _membro_seguro(info.filename):
                    yield Path(z.name), None, f"caminho inseguro dentro do ZIP ({info.filename})"
                elif info.file_size > MAX_MEMBRO_ZIP:
                    yield rel, None, f"grande demais ({info.file_size // 1024 // 1024} MB)"
                elif info.file_size > max(10 * 1024 * 1024, MAX_COMPRESSAO * info.compress_size):
                    yield rel, None, "compressão suspeita (ZIP malicioso?)"
                elif total + info.file_size > MAX_TOTAL_ZIP or sons >= MAX_SONS_ZIP:
                    yield rel, None, (f"limite da importação ({MAX_TOTAL_ZIP // 1024 ** 3} GB ou {MAX_SONS_ZIP} sons): "
                                      "parei aqui; importe os outros ZIPs separados")
                    return
                else:
                    total, sons = total + info.file_size, sons + 1
                    yield rel, (pacote, info), None


def importar_sons_soltos(biblioteca, origem, licenca, fonte, *, link=None, autor=None, perfil=None,
                         arquivo_licenca=None, medir_arquivo=medir):
    """`--tipo som`: pasta (com subpastas e ZIPs) ou um ZIP de pacote de sons. Cada som vira efeito, sonoplastia
    ou ambiente pelo nome e pela duração (`tipo_do_som`). Os ZIPs são lidos sem descompactar no disco: cada som
    passa por um arquivo temporário e só a cópia do acervo fica. Devolve (importados, problemas)."""
    import lzma
    import shutil as _shutil
    import tempfile

    codigo, _ = conferir_licenca(licenca)
    if arquivo_licenca:
        _conferir_arquivo_licenca(arquivo_licenca)
    origem = Path(origem)
    if not origem.exists():
        raise FileNotFoundError(f"pasta ou ZIP não encontrado: {origem}")
    import zipfile
    import zlib

    from .biblioteca import _hash

    importados, problemas = [], []
    erros_zip = (zipfile.BadZipFile, NotImplementedError, RuntimeError, zlib.error, lzma.LZMAError, EOFError)
    try:
        from compression.zstd import ZstdError  # Python 3.14+ lê ZIP com zstd
        erros_zip += (ZstdError,)
    except ImportError:
        pass
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for n, (rel, fonte_arq, erro) in enumerate(_sons_de(origem)):
                if erro:
                    # o limite vem primeiro: a tela mostra só os 5 primeiros avisos
                    problemas.insert(0 if erro.startswith("limite da importação") else len(problemas),
                                     f"{rel.as_posix()}: {erro}")
                    continue
                arq = fonte_arq
                try:
                    if isinstance(fonte_arq, tuple):
                        pacote, info = fonte_arq
                        arq = Path(tmp) / f"som{n}{Path(info.filename).suffix.lower()}"
                        try:
                            with pacote.open(info) as de, open(arq, "wb") as para:
                                _shutil.copyfileobj(de, para)
                        except erros_zip as e:  # CRC errado, compressão sem suporte, senha: os outros seguem
                            problemas.append(f"{rel.as_posix()}: membro ilegível do ZIP ({e})")
                            continue
                    ja = biblioteca.obter(_hash(arq), perfil)  # já no acervo: não mede de novo
                    medidas = (ja or {}).get("medidas") or medir_arquivo(arq, "ambiente")  # áudio, sem BPM
                    palavras, pasta = _palavras_do_som(rel.stem), _palavras_do_som(*rel.parent.parts)
                    tipo = tipo_do_som(palavras, medidas, pasta)
                    if tipo is None:
                        dur = medidas.get("duracao_s")
                        motivo = "música" if any(_e_musica(p, dur or 0) for p in (palavras, pasta)) else \
                            f"{dur} s sem nome de som de fundo"
                        problemas.append(f"{rel.as_posix()}: {motivo} (fica de fora)")
                        continue
                    tags = _etiquetas_do_som(rel, tipo, medidas, ja["tags"] if ja else (),
                                             do_zip=isinstance(fonte_arq, tuple))
                    ativo = biblioteca.adicionar(arq, licenca, fonte, autor=autor, link=link, titulo=rel.stem,
                                                 tags=tags, perfil=perfil, provedor="acervo",
                                                 parametros={"tipo_acervo": tipo, "origem": rel.as_posix()[:200]})
                    if ativo["licenca"] != codigo:
                        problemas.append(f"{rel.as_posix()}: já estava no acervo com a licença {ativo['licenca']}, "
                                         f"que foi mantida (este pacote é {codigo})")
                    medidas = {**(ativo.get("medidas") or {}), **medidas}
                    biblioteca.gravar_medidas(ativo["hash"], medidas)
                except (ValueError, OSError, ErroProvedor) as e:
                    problemas.append(f"{rel.as_posix()}: {e}")
                    continue
                finally:
                    if isinstance(fonte_arq, tuple) and isinstance(arq, Path):
                        try:
                            arq.unlink(missing_ok=True)
                        except OSError:  # em uso (antivírus): a pasta temporária é limpa no fim
                            pass
                ativo["medidas"] = medidas
                importados.append(ativo)
    finally:
        if importados:  # mesmo se algo inesperado parar no meio, o que entrou fica com a licença anotada (D18)
            anotar_licenca(biblioteca, licenca, fonte, link=link, arquivo_licenca=arquivo_licenca)
    return importados, problemas
