"""Sonoplastia e som de ambiente pelos "sons" do roteiro (K49, spec 22, D18, D22).

Cada som pedido no roteiro ("passos na madeira", "chuva na janela") vira palavras; as palavras viram termos de
busca pela tradução em config/sons.toml (os nomes dos arquivos da Pixabay costumam vir em inglês) e o som é
achado no acervo local (`acervo.buscar`, tipos `sonoplastia` e `ambiente`). Só o acervo: grátis, offline e com
licença conferida. O que não achar é pulado e listado em `faltando` (ajuda a montar o acervo, K50).

A primeira palavra com sentido é o núcleo do som ("passos" em "passos na madeira") e precisa combinar; as outras
desempatam. A montagem põe a sonoplastia no tempo da palavra falada (se houver) e o ambiente sob a cena inteira.
"""

import tomllib
from pathlib import Path

from .biblioteca import _etiqueta

TIPOS_SOM = ("sonoplastia", "ambiente")
MAX_PALAVRAS = 6
VAZIAS_PADRAO = {"a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
                 "com", "e", "ao", "por", "para", "som", "sons", "barulho", "ruido", "ambiente", "sonoplastia"}
# Etiquetas técnicas do acervo (K47): descrevem o arquivo, não o som, e nunca contam na busca.
_TECNICAS = ("tipo-", "clima-", "energia-", "orientacao-")
DURACAO_IDEAL_S = 1.5  # sonoplastia: o som mais perto disso desempata (ambiente: o mais longo, menos emendas)


def caminho_padrao():
    from .config import RAIZ

    return RAIZ / "config" / "sons.toml"


def carregar_termos(caminho=None):
    """{"vazias": set, "ambientes": set, "termos": {palavra: [termos]}}. Sem o arquivo (ou estragado), só as
    palavras vazias."""
    caminho = Path(caminho) if caminho else caminho_padrao()
    try:
        dados = tomllib.loads(caminho.read_text(encoding="utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError):
        return {"vazias": set(VAZIAS_PADRAO), "ambientes": set(), "termos": {}}
    lista = (dados.get("palavras_vazias") or {}).get("lista") or []
    vazias = set(VAZIAS_PADRAO) | {_etiqueta(p) for p in lista if isinstance(p, str)}
    termos = {}
    for chave, valores in (dados.get("termos") or {}).items():
        if isinstance(valores, list):
            termos[_etiqueta(chave)] = [_etiqueta(v) for v in valores if isinstance(v, str) and _etiqueta(v)]
    ambientes = {_etiqueta(p) for p in (dados.get("ambientes") or {}).get("lista") or [] if isinstance(p, str)}
    return {"vazias": vazias, "ambientes": ambientes, "termos": termos}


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
    base = {palavra, *termos["termos"].get(palavra, ())}
    for singular in list(_variantes(palavra))[1:]:
        base.update(termos["termos"].get(singular, ()))
    return {v for b in base for v in _variantes(b)}


def gatilhos(palavras):
    """Formas faladas que disparam a sonoplastia no tempo da palavra (o núcleo, em português, com plural simples)."""
    return sorted({v for p in palavras for v in _variantes(p)})


def _catalogo(biblioteca, perfil, buscar):
    itens = []
    for tipo in TIPOS_SOM:
        for ativo in buscar(biblioteca, tipo=tipo, perfil=perfil, limite=1000):
            arq = biblioteca.caminho(ativo)
            if arq is None or not Path(arq).is_file():
                continue
            etiquetas = {v for t in ativo.get("tags", []) if not str(t).startswith(_TECNICAS) and t != "loop"
                         for parte in str(t).split("-") if parte for v in _variantes(parte)}
            itens.append({"tipo": tipo, "ativo": ativo, "arquivo": str(arq), "etiquetas": etiquetas})
    return itens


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
            candidatos, bloqueado = [], False
            for item in catalogo:
                if not (por_palavra[0] & item["etiquetas"]):
                    continue  # o núcleo do som precisa combinar
                if item["ativo"]["hash"] in usados or (item["tipo"] == "ambiente" and tem_ambiente):
                    bloqueado = True  # existe, mas já está na cena (ou a cena já tem um ambiente)
                    continue
                pontos = sum(1 for c in por_palavra if c & item["etiquetas"])
                termos_iguais = sum(len(c & item["etiquetas"]) for c in por_palavra)
                # sonoplastia evita repetir o arquivo da cena anterior; ambiente pode continuar o mesmo
                repete = item["tipo"] == "sonoplastia" and item["ativo"]["hash"] in anteriores
                candidatos.append(((-pontos, item["tipo"] != preferido, repete, -termos_iguais,
                                    _nota_duracao(item), item["ativo"]["hash"]), item))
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
