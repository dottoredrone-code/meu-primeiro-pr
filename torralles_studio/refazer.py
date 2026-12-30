"""Refazer só o item com alteração pedida (K44, spec 21): cena, voz, trilha, capa ou post.

O comentário do Diego vira a correção do item; os arquivos antigos vão para `antigos/<data>/` (nada é apagado);
a produção roda de novo na mesma pasta, com as mesmas opções da produção original, e reaproveita todo o resto sem
pagar (retomada do `produzir`). Refazer nunca pede o clipe pago da cena 1.
"""

import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

ITEM_REFAZER = re.compile(r"^(cena_\d{2}|voz_\d{2}|trilha|capa|post)$")
ID_PEDIDO = re.compile(r"^stu_[0-9a-f]{4,32}$")
LIMITE_FALA = 600
LIMITE_TITULO_CAPA = 80
LIMITE_CORRECAO = 300  # a correção entra no prompt da imagem, que tem limite: longa empurraria estilo e luz para fora
# Estimativa por item (US$, revisar no KR1): imagem + juiz; voz paga; texto do post. Trilha e capa são grátis.
ESTIMATIVA_USD = {"cena": 0.02, "voz": 0.02, "post": 0.01, "trilha": 0.0, "capa": 0.0}
_ASPAS = "\"“”«»"
# Só vale como texto novo (fala ou título) quando o comentário COMEÇA pela aspa: 'a palavra "chá" saiu errada'
# é uma observação, não a fala nova.
_TEXTO_NOVO = re.compile(r"^\s*[%s]([^%s]{1,%d})[%s]" % (_ASPAS, _ASPAS, LIMITE_FALA, _ASPAS))
_CENA = re.compile(r"\bcena\s*(\d{1,2})\b", re.I)


class ErroRefazer(Exception):
    """Pedido de refazer que não dá para atender (a mensagem diz por quê)."""


def _ler_json(arquivo):
    try:
        return json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _gravar_json(arquivo, dados, manter_data=False):
    """Grava trocando o arquivo inteiro; com manter_data, a data de alteração continua a antiga (o roteiro com
    correção de imagem não deve fazer o post ser escrito de novo sem ninguém pedir)."""
    arquivo = Path(arquivo)
    datas = None
    if manter_data and arquivo.exists():
        st = arquivo.stat()
        datas = (st.st_atime, st.st_mtime)
    provisorio = arquivo.with_name(arquivo.name + ".parte")
    provisorio.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(provisorio, arquivo)
    if datas:
        os.utime(arquivo, datas)


def texto_entre_aspas(comentario):
    """Texto novo pedido: só quando o comentário começa com ele entre aspas."""
    m = _TEXTO_NOVO.match(comentario or "")
    return m.group(1).strip() if m and m.group(1).strip() else None


def _cena_citada(comentario):
    """'cena N' fora do trecho entre aspas (o título novo pode ter a palavra 'cena')."""
    m = _TEXTO_NOVO.match(comentario or "")
    resto = (comentario or "")[m.end():] if m else (comentario or "")
    c = _CENA.search(resto)
    return int(c.group(1)) if c else None


def estimativa(itens):
    """Custo máximo esperado (US$) para refazer estes itens."""
    return round(sum(ESTIMATIVA_USD[item.split("_")[0]] for item in itens), 4)


def pasta_de_pedido(pasta):
    """Pasta de um pedido da fila (Ops/Hermes): o resultado entregue mora no banco do pedido."""
    pasta = Path(pasta)
    return bool(ID_PEDIDO.fullmatch(pasta.name)) and pasta.parent.name == "pedidos"


class Guardador:
    """Move arquivos para antigos/AAAA-MM-DD_HHMMSS/ (uma pasta por rodada). Nunca apaga nem sobrescreve."""

    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.destino = self.pasta / "antigos" / datetime.now().strftime("%Y-%m-%d_%H%M%S")
        self.movidos = []

    def guardar(self, nome):
        origem = self.pasta / nome
        if not origem.is_file() or origem.is_symlink():
            return False
        self.destino.mkdir(parents=True, exist_ok=True)
        alvo, n = self.destino / nome, 2
        while alvo.exists():
            alvo, n = self.destino / f"{origem.stem}_{n}{origem.suffix}", n + 1
        os.replace(origem, alvo)
        self.movidos.append(nome)
        return True


def _provedor_da_voz(pasta, n):
    """Quem gravou a voz da cena n: vozes.json (K44) ou o relatório da produção que a gravou."""
    vozes = _ler_json(pasta / "vozes.json")
    if isinstance(vozes, dict) and isinstance(vozes.get(str(n)), str):
        return vozes[str(n)]
    rel = _ler_json(pasta / "relatorio.json")
    etapas = rel.get("etapas") if isinstance(rel, dict) and isinstance(rel.get("etapas"), list) else []
    for e in etapas:
        if isinstance(e, dict) and e.get("etapa") == f"cena {n}: voz" and not e.get("reaproveitado") \
                and isinstance(e.get("provedor"), str):
            return e["provedor"]
    return None


def _trilha_recusada(pasta):
    """Hash da trilha a trocar: a atual, ou a guardada em antigos/ por uma tentativa que parou no meio."""
    candidatos = [pasta / "trilha.json"]
    if (pasta / "antigos").is_dir():
        candidatos += sorted((pasta / "antigos").glob("*/trilha*.json"), key=lambda p: p.stat().st_mtime,
                             reverse=True)
    for arq in candidatos:
        dados = _ler_json(arq)
        h = (dados.get("ativo") or {}).get("hash") if isinstance(dados, dict) else None
        if isinstance(h, str):
            return h
    return None


def _trilhas_recusadas(pasta):
    """Todas as trilhas já trocadas nesta pasta (a atual e as de antigos/): o refazer nunca volta a uma (K65)."""
    hashes = []
    candidatos = [pasta / "trilha.json"]
    if (pasta / "antigos").is_dir():
        candidatos += sorted((pasta / "antigos").glob("*/trilha*.json"))
    for arq in candidatos:
        dados = _ler_json(arq)
        h = (dados.get("ativo") or {}).get("hash") if isinstance(dados, dict) else None
        if isinstance(h, str) and h not in hashes:
            hashes.append(h)
    return hashes


def preparar(pasta, pedidos):
    """Guarda os arquivos antigos e grava as correções. pedidos: [(item, comentario)].

    Devolve (ajustes para produzir_video, Guardador). Confere tudo antes de mover qualquer arquivo.
    """
    pasta = Path(pasta)
    doc = _ler_json(pasta / "roteiro.json")
    if not isinstance(doc, dict) or not isinstance(doc.get("roteiro"), dict) or not doc["roteiro"].get("cenas"):
        raise ErroRefazer("este projeto não tem roteiro.json: refazer um item só vale para vídeos do produzir")
    cenas = doc["roteiro"]["cenas"]
    total = len(cenas)
    planos = []
    for item, comentario in pedidos:
        item, comentario = str(item), (comentario or "").strip()
        if not ITEM_REFAZER.fullmatch(item):
            raise ErroRefazer(f"não sei refazer '{item}' (use cena_01…, voz_01…, trilha, capa ou post)")
        if not comentario:
            raise ErroRefazer(f"{item}: falta o comentário dizendo o que alterar")
        tipo, _, numero = item.partition("_")
        n = int(numero) if numero else None
        if n is not None and not 1 <= n <= total:
            raise ErroRefazer(f"{item}: o roteiro tem {total} cenas")
        if tipo == "voz" and not texto_entre_aspas(comentario) and not _provedor_da_voz(pasta, n):
            raise ErroRefazer(f"{item}: não sei qual voz gravou a cena {n} (vídeo de antes do K44), então outra "
                              'voz poderia sair igual. Comece o comentário com a nova fala entre aspas, ex.: '
                              '"Chá verde tem catequinas."')
        if tipo == "capa":
            titulo, cena = texto_entre_aspas(comentario), _cena_citada(comentario)
            if not titulo and not cena:
                raise ErroRefazer('capa: comece o comentário com o novo título entre aspas (ex.: "Chá verde sem '
                                  'mitos") ou diga a cena da imagem (ex.: cena 3)')
            if titulo and len(titulo) > LIMITE_TITULO_CAPA:
                raise ErroRefazer(f"capa: título grande demais (até {LIMITE_TITULO_CAPA} caracteres)")
            if cena and not 1 <= cena <= total:
                raise ErroRefazer(f"capa: o roteiro tem {total} cenas")
        if tipo == "trilha" and not _trilha_recusada(pasta):
            raise ErroRefazer("trilha: este vídeo não tem trilha escolhida pelo Studio para trocar")
        planos.append((tipo, n, comentario))

    g = Guardador(pasta)
    ajustes = {"cenas": set(), "vozes": {}, "trilha_evitar": [], "post_pedido": None, "sem_clipe_pago": True}
    roteiro_mudou, fala_mudou = False, False
    fotos = _ler_json(pasta / "fotos.json")
    fotos = fotos if isinstance(fotos, dict) else {}
    fotos_antes = dict(fotos)
    for tipo, n, comentario in planos:
        if tipo == "cena":
            cenas[n - 1]["correcao"] = comentario[:LIMITE_CORRECAO]
            roteiro_mudou = True
            if n == 1:  # o clipe da cena 1 pode ter sido pago: vai para antigos/ pela regra do K19a
                from .producao import _guardar_clipe

                _guardar_clipe(pasta)
            for nome in (f"cena_{n:02d}.png", f"cena_{n:02d}.jpg", f"cena_{n:02d}.mp4"):
                g.guardar(nome)
            fotos.pop(str(n), None)
            ajustes["cenas"].add(n)
        elif tipo == "voz":
            fala = texto_entre_aspas(comentario)
            if fala:
                cenas[n - 1]["narracao"] = fala
                roteiro_mudou = fala_mudou = True
                ajustes["vozes"][n] = []  # fala nova: qualquer voz serve, mas sem reaproveitar do cache
            else:
                ajustes["vozes"][n] = [_provedor_da_voz(pasta, n)]
            for nome in (f"voz_{n:02d}.mp3", f"voz_{n:02d}.palavras.json"):
                g.guardar(nome)
        elif tipo == "trilha":
            novas = [h for h in _trilhas_recusadas(pasta) if h not in ajustes["trilha_evitar"]]
            ajustes["trilha_evitar"].extend(novas)
            g.guardar("trilha.json")
        elif tipo == "capa":
            capa = _ler_json(pasta / "capa.json")
            capa = capa if isinstance(capa, dict) else {}
            titulo, cena = texto_entre_aspas(comentario), _cena_citada(comentario)
            if titulo:
                capa["titulo"] = titulo
            if cena:
                capa["cena"] = cena
            _gravar_json(pasta / "capa.json", capa)
            g.guardar("capa.jpg")
        elif tipo == "post":
            ajustes["post_pedido"] = comentario[:2000]
            g.guardar("post.txt")
            g.guardar("post.json")
    if roteiro_mudou:  # fala nova muda a data (o post acompanha a narração); só correção de imagem, não
        _gravar_json(pasta / "roteiro.json", doc, manter_data=not fala_mudou)
    if fotos != fotos_antes:
        _gravar_json(pasta / "fotos.json", fotos)
    g.guardar("video_final.mp4")
    ajustes["cenas"] = sorted(ajustes["cenas"])
    return ajustes, g


def opcoes_da_producao(pasta):
    """As opções da produção original (opcoes.json; em pasta antiga, deduzidas do relatório e da montagem).
    Refazer nunca liga o que estava desligado (trilha, post, juiz, conferência da voz): isso custaria sem pedido."""
    pasta = Path(pasta)
    salvas = _ler_json(pasta / "opcoes.json")
    if isinstance(salvas, dict):
        return salvas
    rel = _ler_json(pasta / "relatorio.json")
    rel = rel if isinstance(rel, dict) else {}
    etapas = [e for e in rel.get("etapas") or [] if isinstance(e, dict)]
    montagem = _ler_json(pasta / "montagem.json")
    trilha_montada = (montagem or {}).get("trilha") if isinstance(montagem, dict) else None
    trilha_fixa = None
    if not isinstance(rel.get("trilha"), dict) and isinstance(trilha_montada, dict) \
            and Path(str(trilha_montada.get("arquivo") or "")).is_file():
        trilha_fixa = trilha_montada["arquivo"]  # veio de --trilha: continua a mesma música
    return {
        "trilha": trilha_fixa, "bpm": (trilha_montada or {}).get("bpm") if trilha_fixa else None,
        "trilha_auto": isinstance(rel.get("trilha"), dict),
        "efeitos_auto": bool(rel.get("efeitos")),
        "sonoplastia_auto": bool(rel.get("sonoplastia")),
        "publicacao": any(k in rel for k in ("post", "capa", "post_erro", "capa_erro")),
        "juiz_imagem": any("juiz_imagem" in e or "nota_imagem" in e for e in etapas),
        "video_banco": True,
        "conferir_voz": any("erro_palavras" in e for e in etapas),
        "capcut": bool(rel.get("capcut")),
    }


def refazer_pasta(pasta, pedidos, *, config=None, perfil=None, teto=None, aviso=None, produzir=None):
    """Prepara os itens e roda a produção de novo na pasta (retomada). Devolve o relatório da produção.

    perfil: objeto do perfil (ou None). teto: menor teto entre config, perfil e este.
    """
    from .config import carregar_biblioteca, carregar_config, carregar_loop, carregar_roteador
    from .gasto import OrcamentoDoVideo, menor_teto, pasta_travada
    from .pronuncia import conferir_voz

    if produzir is None:
        from .producao import produzir_video as produzir
    pasta = Path(pasta)
    doc = _ler_json(pasta / "roteiro.json")
    if not isinstance(doc, dict) or not doc.get("tema"):
        raise ErroRefazer("este projeto não tem roteiro.json: refazer um item só vale para vídeos do produzir")
    if pasta_de_pedido(pasta):
        raise ErroRefazer("este vídeo é um pedido da fila (Ops/Hermes): refazer pedido ainda não está pronto "
                          "(o resultado entregue ficaria desatualizado); faça um pedido novo")
    for programa in ("ffmpeg", "ffprobe"):
        if not shutil.which(programa):
            raise ErroRefazer(f"{programa} não encontrado: instale o FFmpeg antes de refazer")
    avisar = aviso or (lambda texto: None)
    opcoes = opcoes_da_producao(pasta)
    with pasta_travada(pasta) as trava:  # primeiro trava; roteador e gasto antes de mover qualquer arquivo
        roteador = carregar_roteador(config)
        if perfil:
            roteador = perfil.roteador(roteador)
        roteador.orcamento = OrcamentoDoVideo(menor_teto(roteador.orcamento.teto_usd, teto), pasta, trava)
        roteador.aviso = avisar
        loop, biblioteca = carregar_loop(roteador, config), carregar_biblioteca(config)
        cfg_montagem = carregar_config(config).get("montagem")
        ajustes, guardador = preparar(pasta, pedidos)
        if guardador.movidos:
            avisar(f"== antigos guardados em {guardador.destino}: {', '.join(guardador.movidos)}")
        pediu_trilha = any(item == "trilha" for item, _ in pedidos)
        rel = produzir(roteador, loop, doc["tema"], pasta, duracao=doc.get("duracao") or 30, perfil=perfil,
                       proporcao=doc.get("proporcao"), biblioteca=biblioteca, cfg_montagem=cfg_montagem,
                       trilha=None if pediu_trilha else opcoes.get("trilha"),
                       bpm=None if pediu_trilha else opcoes.get("bpm"),
                       trilha_auto=pediu_trilha or bool(opcoes.get("trilha_auto")),
                       efeitos_auto=bool(opcoes.get("efeitos_auto")),
                       sonoplastia_auto=bool(opcoes.get("sonoplastia_auto")),
                       publicacao=any(i in ("capa", "post") for i, _ in pedidos) or bool(opcoes.get("publicacao")),
                       juiz_imagem=bool(opcoes.get("juiz_imagem")), video_banco=bool(opcoes.get("video_banco")),
                       capcut=bool(opcoes.get("capcut")),
                       conferir_voz=conferir_voz if opcoes.get("conferir_voz") else None,
                       aviso=avisar, ajustes=ajustes)
    rel["antigos"] = str(guardador.destino) if guardador.movidos else None
    return rel


def pendentes(revisoes, com_id=False):
    """[(item, comentario)] com 'alterar' ainda não atendido, só dos itens que dá para refazer (a última decisão
    de cada item vale; as revisões chegam da mais nova para a mais velha). com_id: também o maior id lido."""
    ultimas = {}
    for r in revisoes:
        if r["decisao"] in ("aprovado", "alterar"):
            ultimas.setdefault(r["item"], r)
    lista = [(i, r["comentario"]) for i, r in sorted(ultimas.items())
             if r["decisao"] == "alterar" and not r["atendida"] and ITEM_REFAZER.fullmatch(i)]
    if com_id:
        return lista, max((r["id"] for r in revisoes), default=0)
    return lista


def atender(pasta, projeto, caminho_banco, *, item=None, comentario=None, config=None, perfil=None, teto=None,
            aviso=None, produzir=None):
    """Refaz os pedidos de alteração pendentes do projeto (ou só `item`) e marca como atendidos.

    Com `comentario` (linha de comando), registra antes o pedido de alteração do `item`. Devolve (relatório,
    itens refeitos). Nada pendente → ErroRefazer. Pedido feito enquanto o refazer roda continua pendente.
    """
    from .banco import Banco

    if comentario is not None:
        if not item or not ITEM_REFAZER.fullmatch(item):
            raise ErroRefazer("com --comentario, diga também o --item (cena_01…, voz_01…, trilha, capa ou post)")
        if not comentario.strip() or len(comentario) > 2000:
            raise ErroRefazer("o comentário precisa ter de 1 a 2000 caracteres")
        with Banco(caminho_banco) as banco:
            banco.registrar_revisao(projeto, item, "alterar", comentario.strip())
    with Banco(caminho_banco) as banco:
        lista, ate_id = pendentes(banco.revisoes(projeto), com_id=True)
    if item:
        lista = [p for p in lista if p[0] == item]
    if not lista:
        raise ErroRefazer("nenhum pedido de alteração pendente para refazer"
                          + (f" em {item}" if item else "") + " (peça a alteração no painel, com comentário)")
    rel = refazer_pasta(pasta, lista, config=config, perfil=perfil, teto=teto, aviso=aviso, produzir=produzir)
    itens = [i for i, _ in lista]
    with Banco(caminho_banco) as banco:
        banco.marcar_atendidas(projeto, itens, ate_id=ate_id)
        for i in itens:
            banco.registrar_revisao(projeto, i, "refeito", f"refeito · US$ {rel.get('custo_usd', 0):.3f}")
    return rel, itens
