"""Sonoplastia e som de ambiente pelos "sons" do roteiro (K49, spec 22, D18, D22).

Cada som pedido no roteiro ("passos na madeira", "chuva na janela") vira palavras; as palavras viram termos de
busca pela tradução em config/sons.toml (os nomes dos arquivos da Pixabay costumam vir em inglês) e o som é
achado no acervo local (`acervo.buscar`, tipos `sonoplastia` e `ambiente`). Só o acervo: grátis, offline e com
licença conferida. O que não achar é pulado e listado em `faltando` (ajuda a montar o acervo, K50).

A primeira palavra com sentido é o núcleo do som ("passos" em "passos na madeira") e precisa estar no título do
arquivo; as outras e as palavras da pasta desempatam. Melhor sem som do que com o som errado (K69, spec 26): sons
estranhos, confusões conhecidas e fundo no lugar de ação ficam de fora, e o pedido vai para `faltando`. A montagem põe a sonoplastia no tempo da palavra falada (se houver) e o ambiente sob a cena inteira.
"""

import re
import tomllib
from pathlib import Path

from .biblioteca import _etiqueta

TIPOS_SOM = ("sonoplastia", "ambiente")
MAX_PALAVRAS = 6
VAZIAS_PADRAO = {"a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
                 "com", "e", "ao", "por", "para", "som", "sons", "barulho", "ruido", "ambiente", "sonoplastia"}
# Etiquetas técnicas do acervo (K47): descrevem o arquivo, não o som, e nunca contam na busca.
_TECNICAS = ("tipo-", "clima-", "energia-", "orientacao-")
LONGA_S = 10  # som de ação maior que isso perde para um curto (K69)
# Nome no padrão UCS dos pacotes: "WINDTonl_Wind Strong Gusts_The Noisery_City Rain" (código_som_autor_coleção).
_CODIGO_UCS = re.compile(r"[A-Z]{3,}[a-z]*")
DURACAO_IDEAL_S = 1.5  # sonoplastia: o som mais perto disso desempata (ambiente: o mais longo, menos emendas)


def caminho_padrao():
    from .config import RAIZ

    return RAIZ / "config" / "sons.toml"


def carregar_termos(caminho=None):
    """{"vazias", "ambientes", "estranhos", "so_acao", "verbos": set, "termos": {palavra: [termos]},
    "confusoes": {palavra: [conjuntos de palavras]}}. Sem o arquivo (ou estragado), só as palavras vazias."""
    caminho = Path(caminho) if caminho else caminho_padrao()
    try:
        dados = tomllib.loads(caminho.read_text(encoding="utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError):
        return {"vazias": set(VAZIAS_PADRAO), "ambientes": set(), "termos": {}, "estranhos": set(),
                "so_acao": set(), "verbos": set(), "confusoes": {}}
    lista = (dados.get("palavras_vazias") or {}).get("lista") or []
    vazias = set(VAZIAS_PADRAO) | {_etiqueta(p) for p in lista if isinstance(p, str)}

    def tabela(nome):
        return {_etiqueta(chave): [_etiqueta(v) for v in valores if isinstance(v, str) and _etiqueta(v)]
                for chave, valores in (dados.get(nome) or {}).items() if isinstance(valores, list)}

    def conjunto(nome):
        return {_etiqueta(p) for p in (dados.get(nome) or {}).get("lista") or [] if isinstance(p, str)}

    verbos = tabela("verbos")
    confusoes = {c: [frozenset(v.split("-")) for v in valores] for c, valores in tabela("confusoes").items()}
    return {"vazias": vazias, "ambientes": conjunto("ambientes"), "termos": {**tabela("termos"), **verbos},
            "estranhos": conjunto("estranhos"), "so_acao": conjunto("so_acao"), "verbos": set(verbos),
            "confusoes": confusoes}


def _variantes(palavra):
    """A palavra e o singular simples ("passos" → "passo"; "steps" → "step")."""
    saida = {palavra}
    if len(palavra) > 3 and palavra.endswith("s"):
        saida.add(palavra[:-1])
    return saida


def palavras_do_som(texto, termos):
    """Palavras com sentido do som pedido, sem acento e sem as vazias, na ordem (a 1ª é o núcleo)."""
    partes = [p for p in _etiqueta(texto).split("-") if p and not p.isdigit() and p not in termos["vazias"]]
    return list(dict.fromkeys(partes))[:MAX_PALAVRAS]


def chaves(palavra, termos):
    """Termos que valem para uma palavra: ela mesma e a tradução, com as variantes de plural."""
    base = {palavra}
    for forma in _variantes(palavra):  # todas: a ordem de um conjunto muda a cada execução ("sinos" perdia "sino")
        base.update(termos["termos"].get(forma, ()))
    return {v for b in base for v in _variantes(b)}


def gatilhos(palavras):
    """Formas faladas que disparam a sonoplastia no tempo da palavra (o núcleo, em português, com plural simples)."""
    return sorted({v for p in palavras for v in _variantes(p)})


def _palavras_do_titulo(titulo):
    """(palavras que dizem o som, todas as palavras) do título, com as coladas separadas ("CLOCKTick").

    No padrão UCS, o autor e a coleção ("City Rain" num som de vento) só entram em "todas"."""
    from .acervo import _palavras_do_som

    def palavras(texto):
        return {v for p in [*_etiqueta(texto).split("-"), *_palavras_do_som(texto)] if p for v in _variantes(p)}

    partes = [p for p in str(titulo or "").split("_") if p.strip()]
    if len(partes) >= 3 and _CODIGO_UCS.fullmatch(partes[0]):
        return palavras(" ".join(partes[:2])), palavras(titulo)
    return palavras(titulo), palavras(titulo)


def _ordem(nucleo, no_titulo, termos):
    """0 se o título tem a palavra pedida ou a 1ª tradução; 1, 2… para as mais genéricas."""
    traducoes = termos["termos"].get(nucleo) or next(
        (termos["termos"][v] for v in _variantes(nucleo) if v in termos["termos"]), [])
    if _variantes(nucleo) & no_titulo:
        return 0
    return next((i for i, t in enumerate(traducoes) if _variantes(t) & no_titulo), len(traducoes))


def _serve(item, palavras, por_palavra, termos):
    """O som é mesmo o que o roteiro pediu? (K69) Na dúvida, não: melhor sem som do que com o errado."""
    nucleo = _variantes(palavras[0])
    if not (por_palavra[0] & item["titulo"]):
        return False
    verbos = termos.get("verbos", set())
    coisas = [c for p, c in zip(palavras, por_palavra) if not _variantes(p) & verbos]
    if nucleo & verbos and coisas and not any(c & item["titulo"] for c in coisas):
        return False  # "batendo na porta" pede a porta, não uma batida qualquer
    pedidas = set().union(*por_palavra)
    estranhas = termos.get("estranhos", set()) & item["etiquetas"]
    if estranhas and not estranhas & pedidas:
        return False
    confusoes = termos.get("confusoes", {})
    if any(c <= item["titulo"] and not c <= pedidas for p in palavras for v in _variantes(p)
           for c in confusoes.get(v, ())):
        return False
    if item["tipo"] == "ambiente" and not nucleo & termos.get("ambientes", set()):
        if nucleo & (termos.get("so_acao", set()) | verbos):
            return False
        dos_verbos = [c for p, c in zip(palavras, por_palavra) if _variantes(p) & verbos]
        if dos_verbos and not any(c & item["titulo"] for c in dos_verbos):
            return False  # "água servindo" não é um lago
    return True


def _catalogo(biblioteca, perfil, buscar):
    itens = []
    for tipo in TIPOS_SOM:
        for ativo in buscar(biblioteca, tipo=tipo, perfil=perfil, limite=1000):
            arq = biblioteca.caminho(ativo)
            if arq is None or not Path(arq).is_file():
                continue
            etiquetas = {v for t in ativo.get("tags", []) if not str(t).startswith(_TECNICAS) and t != "loop"
                         for parte in str(t).split("-") if parte for v in _variantes(parte)}
            titulo, todas = _palavras_do_titulo(ativo.get("titulo"))
            etiquetas |= todas
            if (ativo.get("provedor") or "acervo") != "acervo":
                titulo = titulo | etiquetas  # `acervo abastecer`: as etiquetas são o próprio pedido, não uma pasta
            itens.append({"tipo": tipo, "ativo": ativo, "arquivo": str(arq), "etiquetas": etiquetas,
                          "titulo": titulo})
    return itens


def _longa(item):
    dur = (item["ativo"].get("medidas") or {}).get("duracao_s")
    return item["tipo"] == "sonoplastia" and isinstance(dur, (int, float)) and dur > LONGA_S


def _nota_duracao(item):
    dur = (item["ativo"].get("medidas") or {}).get("duracao_s")
    if not isinstance(dur, (int, float)):
        return float("inf")
    return -dur if item["tipo"] == "ambiente" else abs(dur - DURACAO_IDEAL_S)


def escolher_sons(biblioteca, sons_por_cena, *, perfil=None, termos=None, buscar=None):
    """([[{"pedido", "tipo", "arquivo", "ativo", "gatilhos"}] por cena], [{"cena", "som"} que faltaram]).

    sons_por_cena: lista com os "sons" do roteiro de cada cena (listas de textos). No máximo um ambiente por cena;
    o mesmo arquivo não entra duas vezes na cena e, havendo outro igual de bom, o som de ação não repete o da cena
    anterior (o ambiente pode continuar o mesmo).
    """
    if buscar is None:
        from .acervo import buscar
    termos = termos or carregar_termos()
    pid = getattr(perfil, "id", perfil)
    catalogo = _catalogo(biblioteca, pid, buscar)
    escolhas, faltando, anteriores = [], [], set()
    for n, sons in enumerate(sons_por_cena, 1):
        da_cena, usados, tem_ambiente = [], set(), False
        for pedido in sons if isinstance(sons, list) else []:
            if not isinstance(pedido, str) or not pedido.strip():
                continue
            palavras = palavras_do_som(pedido, termos)
            if not palavras:
                continue
            por_palavra = [chaves(p, termos) for p in palavras]
            nucleo = palavras[0]
            fundo = bool(_variantes(nucleo) & termos.get("ambientes", set()))
            preferido = "ambiente" if fundo else "sonoplastia"  # empate entre tipos: ação, salvo som de fundo
            pedidas = set().union(*por_palavra)
            candidatos, bloqueado = [], False
            for item in catalogo:
                if not _serve(item, palavras, por_palavra, termos):
                    continue
                if item["ativo"]["hash"] in usados or (item["tipo"] == "ambiente" and tem_ambiente):
                    bloqueado = True  # existe, mas já está na cena (ou a cena já tem um ambiente)
                    continue
                pontos = sum(1 for c in por_palavra if c & item["titulo"])
                da_pasta = sum(1 for c in por_palavra if c & item["etiquetas"])
                # sonoplastia evita repetir o arquivo da cena anterior; ambiente pode continuar o mesmo
                repete = item["tipo"] == "sonoplastia" and item["ativo"]["hash"] in anteriores
                estranhas = len((termos.get("estranhos", set()) & item["etiquetas"]) - pedidas)
                candidatos.append(((-pontos, estranhas, _ordem(nucleo, item["titulo"], termos), _longa(item),
                                    item["tipo"] != preferido, repete, -da_pasta,
                                    -len(por_palavra[0] & item["titulo"]), _nota_duracao(item),
                                    item["ativo"]["hash"]), item))
            if not candidatos:
                if not bloqueado:  # só o que não existe no acervo vai para a lista do K50
                    faltando.append({"cena": n, "som": pedido.strip()[:80]})
                continue
            item = min(candidatos, key=lambda c: c[0])[1]
            usados.add(item["ativo"]["hash"])
            tem_ambiente = tem_ambiente or item["tipo"] == "ambiente"
            da_cena.append({"pedido": pedido.strip()[:80], "tipo": item["tipo"], "arquivo": item["arquivo"],
                            "ativo": item["ativo"], "gatilhos": gatilhos(palavras[:1])})
        anteriores = usados
        escolhas.append(da_cena)
    return escolhas, faltando
