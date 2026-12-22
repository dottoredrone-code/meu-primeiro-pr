"""Efeitos sonoros curtos nas transições (K21, spec 12 §3, D18, D22).

- `importar_pasta`: põe uma pasta de sons no acervo local (biblioteca), com licença conferida e etiquetas
  pelo nome do arquivo ("whoosh-short.mp3" → efeito, whoosh-short, whoosh, short). Arquivo sem licença aceita
  não entra. Serve, por exemplo, para os sons da Pixabay (uso comercial liberado, sem crédito obrigatório).
- `escolher_efeitos`: um som por transição, pelo clima da cena que entra. Só o acervo local: grátis, offline
  e sem a API do Freesound (D22). Sem som no acervo, o vídeo sai sem efeitos.
A montagem põe cada som 15 LU abaixo da voz, começando um pouco antes do corte.
"""

from pathlib import Path

from .biblioteca import TIPOS, _etiqueta
from .montagem import ErroMontagem
from .rede import ErroProvedor

# Ordem de preferência por clima da cena que entra (nomes de arquivo, sem extensão). Alterna entre os que
# existirem para não repetir o mesmo som em todo corte.
SOM_POR_CLIMA = {
    "tenso": ["impact-bass-1", "whoosh", "glitch-1"],
    "epico": ["impact-bass-2", "whoosh", "impact-bass-1"],
    "alegre": ["pop", "whoosh-short", "sparkle"],
    "inspirador": ["sparkle", "whoosh", "chime"],
    "curioso": ["whoosh-short", "pop", "whoosh"],
    "calmo": ["whoosh-short", "chime"],
    "reflexivo": ["whoosh-short", "chime"],
}
PADRAO = ["whoosh", "whoosh-short"]
# Famílias pelas palavras do nome (K65): qualquer efeito do acervo entra, não só os nomes acima.
FAMILIAS = {
    "whoosh": {"whoosh", "woosh", "swoosh", "swish", "swipe", "swoop", "transition", "transicao", "passagem"},
    "impacto": {"impact", "impacto", "hit", "boom", "thud", "slam", "punch", "batida"},
    "pop": {"pop", "bubble", "blip", "pluck", "bolha"},
    "brilho": {"sparkle", "shimmer", "glitter", "twinkle", "magic", "brilho"},
    "sino": {"chime", "bell", "ding", "sino"},
    "glitch": {"glitch", "digital", "falha"},
    "riser": {"riser", "rise", "buildup", "subida"},
    "clique": {"click", "tick", "tique", "clique"},
}
FAMILIA_POR_CLIMA = {
    "tenso": ["impacto", "whoosh", "glitch", "riser"], "epico": ["impacto", "whoosh", "riser"],
    "alegre": ["pop", "whoosh", "brilho"],
    "inspirador": ["brilho", "whoosh", "sino"], "curioso": ["whoosh", "pop", "clique"], "calmo": ["whoosh", "sino"],
    "reflexivo": ["whoosh", "sino"],
}
FAMILIA_PADRAO = ["whoosh"]
DURACAO_MAX_S = 3.0  # som longo (riser de 10 s) não serve para um corte


def etiquetas_do_nome(nome):
    """'whoosh-short' → ['efeito', 'som-whoosh-short', 'whoosh-short', 'whoosh', 'short'].

    'som-<nome>' identifica o nome exato (a etiqueta 'whoosh' também está em 'whoosh-short'); arquivo repetido
    com outro nome ganha as duas etiquetas 'som-…' e é achado pelos dois nomes."""
    inteiro = _etiqueta(Path(nome).stem)
    partes = [p for p in inteiro.split("-") if p and not p.isdigit()]
    return list(dict.fromkeys(["efeito", f"som-{inteiro}", inteiro, *partes]))


def importar_pasta(biblioteca, pasta, licenca, fonte, *, link=None, autor=None, perfil=None):
    """Guarda cada áudio da pasta no acervo. Devolve (importados, problemas)."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FileNotFoundError(f"pasta não encontrada: {pasta}")
    importados, problemas = [], []
    for arq in sorted(pasta.iterdir()):
        if not arq.is_file() or arq.suffix.lower() not in TIPOS["audio"]:
            continue
        try:
            ativo = biblioteca.adicionar(arq, licenca, fonte, autor=autor, link=link, titulo=arq.stem,
                                         tags=etiquetas_do_nome(arq.name), perfil=perfil, provedor="acervo")
        except (ValueError, OSError) as e:  # licença recusada ou arquivo ilegível: os outros seguem
            problemas.append(f"{arq.name}: {e}")
            continue
        importados.append(ativo)
    return importados, problemas


def _familias(tags):
    """Famílias do som pelas palavras do nome ('whoosh-6316' → {'whoosh'})."""
    palavras = set(tags)
    return {f for f, termos in FAMILIAS.items() if palavras & termos}


def escolher_efeitos(biblioteca, climas, *, perfil=None, duracao_de=None):
    """[{"arquivo", "ativo", "nome"} ou None] para cada cena; a 1ª é sempre None (não há corte antes dela).

    Primeiro os nomes conhecidos (SOM_POR_CLIMA, os da skill media-use); depois qualquer efeito do acervo pela
    família do nome (K65: "whoosh-6316.mp3" é um whoosh), girando entre todos para não repetir.
    duracao_de(caminho) → segundos (opcional): descarta sons longos demais para um corte. A duração medida pelo
    acervo, se houver, vale antes.
    """
    pid = getattr(perfil, "id", perfil)
    cache, usados, escolhas = {}, {}, [None]

    def curto(ativo):
        arq = biblioteca.caminho(ativo) if ativo else None
        if arq is None or not arq.is_file():
            return False
        medida = (ativo.get("medidas") or {}).get("duracao_s")
        if medida is not None:
            return medida <= DURACAO_MAX_S
        if duracao_de is None:
            return True
        try:
            return duracao_de(arq) <= DURACAO_MAX_S
        except (ErroMontagem, ErroProvedor, OSError):  # duração ilegível: arquivo ruim não entra
            return False

    def achar(nome):
        if nome not in cache:
            achados = biblioteca.buscar(["efeito", f"som-{nome}"], tipo="audio", perfil=pid, limite=1)
            cache[nome] = achados[0] if achados and curto(achados[0]) else None
        return cache[nome]

    por_familia = None

    def familia(nome):
        nonlocal por_familia
        if por_familia is None:
            ja = {a["hash"] for a in (achar(n) for ns in SOM_POR_CLIMA.values() for n in ns + PADRAO) if a}
            por_familia = {}
            for a in biblioteca.buscar(["efeito"], tipo="audio", perfil=pid, limite=1000):
                if a["hash"] in ja or not curto(a):
                    continue
                for f in sorted(_familias(a["tags"])):
                    por_familia.setdefault(f, []).append(a)
        return por_familia.get(nome, [])

    for clima in list(climas)[1:]:
        clima = str(clima or "").strip().lower()
        opcoes = []  # (chave, nome, ativo)
        for n in dict.fromkeys(SOM_POR_CLIMA.get(clima, PADRAO) + PADRAO):
            if achar(n):
                opcoes.append((("nome", n), n, cache[n]))
        for f in dict.fromkeys(FAMILIA_POR_CLIMA.get(clima, FAMILIA_PADRAO) + FAMILIA_PADRAO):
            for a in familia(f):
                if all(o[0] != ("hash", a["hash"]) for o in opcoes):
                    opcoes.append((("hash", a["hash"]), a.get("titulo") or f, a))
        if not opcoes:
            escolhas.append(None)
            continue
        i = min(range(len(opcoes)), key=lambda k: (usados.get(opcoes[k][0], 0), k))  # o menos usado, na ordem
        chave, nome, ativo = opcoes[i]
        usados[chave] = usados.get(chave, 0) + 1
        escolhas.append({"arquivo": str(biblioteca.caminho(ativo)), "ativo": ativo, "nome": nome})
    return escolhas
