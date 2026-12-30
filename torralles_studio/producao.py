"""Vídeo completo a partir de um tema (K32): pesquisa → roteiro → imagem, voz e cena por cena → montagem.

Cada etapa usa o que já existe (loop com juiz, roteador com fallback e teto de custo, montagem com régua).
Os arquivos ficam na pasta do vídeo; rodar de novo reaproveita o que já foi feito (não paga duas vezes)
e continua de onde parou se algo falhou no meio. Cada arquivo é gravado com nome provisório e só ganha o
nome final quando fica completo, então uma interrupção nunca deixa arquivo pela metade para ser reaproveitado.
"""

import json
import os
import re
import shutil
import time
import unicodedata
from pathlib import Path

from . import funcoes
from .gasto import OrcamentoDoVideo, custo_valido
from .montagem import PADROES, ErroMontagem, duracao as duracao_midia, montar, trecho_falado, verificar_montagem
from .rede import ErroProvedor
from .roteador import TodosFalharam
from .seguranca import mascarar

_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_ASSINATURAS = (b"\x89PNG", b"\xff\xd8\xff", b"RIFF", b"GIF8")  # PNG, JPEG, WebP, GIF


# Palavras de estilo dos prompts de imagem que atrapalham a busca em bancos de fotos.
_PALAVRAS_DE_ESTILO = {"cinematic", "close", "up", "closeup", "shot", "photo", "photograph", "photography",
                       "realistic", "photorealistic", "lighting", "light", "vertical", "horizontal", "composition",
                       "4k", "8k", "hd", "ultra", "detailed", "high", "quality", "style", "soft", "warm", "bokeh",
                       "background", "view", "angle", "wide", "macro", "image", "scene", "frame", "slow"}


class ErroProducao(Exception):
    """Uma etapa não pôde ser feita (a mensagem diz qual e por quê)."""


def pasta_do_tema(tema, base="saidas"):
    t = "".join(c for c in unicodedata.normalize("NFD", tema.lower()) if unicodedata.category(c) != "Mn")
    nome = re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:50].strip("-") or "video"
    return Path(base) / (f"video-{nome}" if nome in _RESERVADOS else nome)  # "con", "nul"… são proibidos no Windows


def _pronto(arquivo):
    """Arquivo completo e legível: imagem com assinatura conhecida; áudio e vídeo com duração."""
    arquivo = Path(arquivo)
    if not arquivo.is_file() or arquivo.stat().st_size == 0:
        return False
    if arquivo.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        with arquivo.open("rb") as f:
            return f.read(4).startswith(_ASSINATURAS)
    try:
        return duracao_midia(arquivo) > 0
    except ErroMontagem:
        return False


def _tem_fala(voz):
    """A narração tem fala de verdade (não é só silêncio)."""
    try:
        ini, fim, _ = trecho_falado(voz)
    except (ErroMontagem, ErroProvedor):
        return False
    return fim > ini


def _mais_novo(a, b):
    """`a` foi gravado depois de `b` (ex.: imagem refeita depois do vídeo da cena)."""
    try:
        return Path(a).stat().st_mtime > Path(b).stat().st_mtime + 1e-3
    except OSError:
        return False


_MIDIA_DA_CENA = re.compile(r"(cena_\d{2}(\.parte)?\.(png|mp4)|voz_\d{2}(\.parte)?\.mp3|voz_\d{2}\.palavras\.json)")


def _apagar(arquivo):
    try:
        Path(arquivo).unlink(missing_ok=True)
    except OSError:  # no Windows, um ffmpeg interrompido pode ainda segurar o arquivo: fica para a próxima
        pass


def _para_juiz(imagem, pasta):
    """Cópia JPEG de até 1024 px para o juiz (menos tokens, mesmo conteúdo)."""
    from . import ff

    destino = Path(pasta) / f"{Path(imagem).stem}_juiz.jpg"
    ff.ffmpeg(["-i", str(imagem), "-vf", "scale='min(1024,iw)':-2", "-frames:v", "1", "-q:v", "3", str(destino)],
              prazo=120, falha="não deu para preparar a imagem para o juiz")
    return destino


def julgar_imagem(avaliador, cena, img, *, anterior=None, gerador=None):
    """Nota do juiz de visão para a imagem da cena (K38, spec 03 §3.3). None se não há avaliador com a rubrica."""
    if avaliador is None or "imagem" not in getattr(avaliador, "rubricas", {}):
        return None
    import tempfile

    with tempfile.TemporaryDirectory() as pasta:
        imagens = [_para_juiz(img, pasta)]
        if anterior is not None and Path(anterior).is_file():
            imagens.append(_para_juiz(anterior, pasta))
        pedido = f"Pedido da cena (o que a imagem deve mostrar): {cena.get('prompt_imagem', '')}"
        if len(imagens) > 1:
            pedido += "\nA segunda imagem é a da cena anterior: use só para julgar a consistência."
        return avaliador.avaliar("imagem", pedido, gerador=gerador, imagens=imagens)


def _gerar(destino, fazer):
    """Gera em `nome.parte.ext` e só renomeia para o nome final se ficar completo."""
    destino = Path(destino)
    parte = destino.with_name(f"{destino.stem}.parte{destino.suffix}")
    _apagar(parte)
    try:
        r = fazer(parte)
        if not _pronto(parte):
            raise ErroProducao(f"{destino.name}: o provedor {getattr(r, 'provedor', '?')} devolveu um arquivo "
                               "vazio ou ilegível")
        for tentativa in range(4):
            try:
                os.replace(parte, destino)
                break
            except PermissionError:  # no Windows, antivírus ou prévia segura o arquivo por um instante
                if tentativa == 3:
                    raise
                time.sleep(0.5)
        return r
    finally:
        _apagar(parte)


def _ler_json(arquivo):
    try:
        return json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _roteiro_guardado(pasta, tema, duracao, proporcao):
    """Roteiro salvo, só se for do mesmo tema, duração e formato e tiver o esquema certo."""
    from .roteiro import validar_esquema

    dados = _ler_json(pasta / "roteiro.json")
    if not isinstance(dados, dict) or not isinstance(dados.get("roteiro"), dict):
        return None
    if (dados.get("tema"), dados.get("duracao"), dados.get("proporcao")) != (tema, duracao, proporcao):
        return None
    if validar_esquema(dados["roteiro"]):
        return None
    return dados


CUSTO_CONFERENCIA_USD = 0.002  # estimativa por transcrição curta (revisar no KR1)


def _conferir(conferir_voz, roteador, arquivo, texto):
    """Confere a fala se houver conferência e o teto comportar a transcrição (que entra no orçamento, D20)."""
    if not conferir_voz:
        return None
    from .percepcao import ordem_transcricao, whisper_disponivel

    if ordem_transcricao()[0] != "whisper" or not whisper_disponivel():  # transcrição paga
        if not roteador.orcamento.cabe(CUSTO_CONFERENCIA_USD):
            return None
        roteador.orcamento.registrar("conferencia_voz", CUSTO_CONFERENCIA_USD)  # antes da chamada (K19a)
        return conferir_voz(arquivo, texto)
    import inspect

    extra = {}
    try:
        aceita = "transcrever" in inspect.signature(conferir_voz).parameters
    except (TypeError, ValueError):
        aceita = False
    antes = os.environ.pop("GEMINI_API_KEY", None)  # Whisper no PC é grátis (K39): se falhar, não cai no Gemini pago
    try:
        palavras = palavras_da_voz(arquivo) if aceita else None
        if palavras:  # o mesmo Whisper serve à conferência e à legenda no tempo real (K41)
            texto_falado = " ".join(p for p, _, _ in palavras)
            extra["transcrever"] = lambda a, p: {"texto": texto_falado, "motor": "faster-whisper:fala"}
        return conferir_voz(arquivo, texto, **extra)
    finally:
        if antes is not None:
            os.environ["GEMINI_API_KEY"] = antes


def prompt_da_imagem(cena, proporcao):
    formato = {"9:16": "vertical 9:16", "16:9": "horizontal 16:9", "1:1": "quadrada 1:1", "4:5": "vertical 4:5"}
    correcao = f" Fix: {cena['correcao']}." if cena.get("correcao") else ""
    return (f"{cena['prompt_imagem']}.{correcao} Composição {formato.get(proporcao, proporcao)}, assunto principal no centro, "
            "sem nenhum texto, letra ou logotipo na imagem.")


def _foto_gratuita(roteador, biblioteca, cena, img, proporcao, perfil, avisar):
    """Reserva quando nenhuma IA de imagem funcionar: foto de banco gratuito, com licença conferida (K20, D18)."""
    from .midia import SemMidia, buscar_midia, etiquetas_da_consulta

    palavras = [p for p in etiquetas_da_consulta(cena["prompt_imagem"]) if p not in _PALAVRAS_DE_ESTILO]
    consultas = list(dict.fromkeys(" ".join(palavras[:n]) or cena["prompt_imagem"] for n in (5, 3, 2)))
    # bancos de fotos exigem todas as palavras: tenta com menos se não achar. Foto que não combina com a cena
    # (título e etiquetas sem nenhuma palavra da busca) só é aceita na última tentativa, para o vídeo não parar.
    for k, consulta in enumerate(consultas):
        avisar(f"  … buscando foto gratuita para '{consulta}'")
        try:
            ativo = buscar_midia(roteador, biblioteca, consulta, "imagem", perfil=perfil.id if perfil else None,
                                 proporcao=proporcao, comercial=perfil.comercial if perfil else True,
                                 minimo_relevancia=0 if k == len(consultas) - 1 else 1)
            break
        except SemMidia as e:
            motivo = e
    else:
        raise ErroProducao(f"nem IA de imagem nem foto gratuita: {motivo}") from None
    origem = biblioteca.caminho(ativo)
    _gerar(img, lambda saida: shutil.copyfile(origem, saida))
    return {c: ativo.get(c) for c in ("hash", "caminho", "licenca", "fonte", "autor", "link", "titulo", "camada")}


def banco_de_video_pronto(roteador):
    """Há fonte de vídeo de banco configurada (Pexels ou Pixabay com chave)?"""
    cadeia = getattr(roteador, "cadeias", {}).get("midia_video") or []
    return any(roteador.provedores[n].configurado() is None for n in cadeia if n in roteador.provedores)


def _video_de_banco(roteador, biblioteca, cena, img, proporcao, perfil, avisar):
    """Clipe real de banco gratuito (Pexels/Pixabay, uso comercial) para a cena (K40). None se nada combinar.

    Diferente da foto de reserva, aqui nunca entra clipe fora do tema: sem nenhuma palavra da cena no título ou
    nas etiquetas, a cena segue para a imagem de IA (ou a foto). Um quadro do clipe vira a imagem da cena
    (capa, juiz, CapCut).
    """
    from . import ff
    from .midia import SemMidia, buscar_midia, etiquetas_da_consulta

    palavras = [p for p in etiquetas_da_consulta(cena["prompt_imagem"]) if p not in _PALAVRAS_DE_ESTILO]
    consultas = list(dict.fromkeys(" ".join(palavras[:n]) for n in (4, 2) if palavras[:n]))
    for consulta in consultas:
        avisar(f"  … buscando vídeo de banco para '{consulta}'")
        try:
            ativo = buscar_midia(roteador, biblioteca, consulta, "video", perfil=perfil.id if perfil else None,
                                 proporcao=proporcao, comercial=perfil.comercial if perfil else True,
                                 minimo_relevancia=1)
            break
        except SemMidia:
            continue
    else:
        return None
    origem = biblioteca.caminho(ativo)
    _gerar(img, lambda saida: ff.ffmpeg(["-i", str(origem), "-vf", "thumbnail=30", "-frames:v", "1", str(saida)],
                                         prazo=120, falha="não deu para tirar um quadro do vídeo de banco"))
    # guarda o ativo (não o caminho do PC): na retomada o clipe é achado pela biblioteca
    return {**{c: ativo.get(c) for c in ("hash", "caminho", "licenca", "fonte", "autor", "link", "titulo", "camada")},
            "video_banco": True}


def _clipe_guardado(foto, biblioteca):
    """Caminho atual do clipe de banco da cena (pela biblioteca, não pelo caminho antigo) ou None se sumiu."""
    if not foto or not foto.get("video_banco") or biblioteca is None:
        return None
    try:
        caminho = Path(biblioteca.caminho(foto)) if foto.get("caminho") else Path(foto["video_banco"])
    except (KeyError, TypeError, OSError):
        return None
    return caminho if caminho.is_file() else None


def palavras_da_voz(voz, avisar=None):
    """[(palavra, início, fim)] reais da narração pelo Whisper local (K41), guardadas ao lado da voz
    (voz_XX.palavras.json) para a retomada não transcrever de novo. None sem Whisper ou se falhar."""
    from .percepcao import transcrever_whisper, whisper_disponivel

    voz = Path(voz)
    guardado = voz.with_suffix(".palavras.json")
    if guardado.is_file() and not _mais_novo(voz, guardado):
        dados = _palavras_validas(_ler_json(guardado))
        if dados is not None:
            return dados
    if not whisper_disponivel():
        return None
    try:
        palavras = [tuple(p) for s in transcrever_whisper(voz, palavras=True) for p in s.get("palavras", [])]
    except Exception as e:  # sem o tempo real a legenda usa a estimativa de sempre
        global _AVISOU_WHISPER
        if avisar and not _AVISOU_WHISPER:  # um aviso só, não um por cena
            avisar(f"  ⚠ tempo das palavras indisponível ({mascarar(str(e))[:150]}); legenda pela estimativa")
            _AVISOU_WHISPER = True
        return None
    try:
        guardado.write_text(json.dumps(palavras, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # sem o arquivo, a retomada só transcreve de novo
    return palavras


_AVISOU_WHISPER = False


def _palavras_validas(dados):
    """Lista de (palavra, início, fim) ou None se o arquivo guardado estiver estragado."""
    if not isinstance(dados, list):
        return None
    saida = []
    for p in dados:
        if not (isinstance(p, (list, tuple)) and len(p) == 3 and isinstance(p[0], str)
                and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in p[1:])):
            return None
        saida.append((p[0], float(p[1]), float(p[2])))
    return saida


def _cena_de_banco(origem, saida, duracao, proporcao):
    """Clipe de banco no formato e na duração da cena: corta, enquadra e repete se for curto (sem o som dele)."""
    from . import ff
    from .provedores.video import TAMANHOS

    largura, altura = TAMANHOS.get(proporcao) or (1080, 1920)
    ff.ffmpeg(["-stream_loop", "-1", "-i", str(origem), "-t", f"{duracao:.2f}", "-vf",
               f"scale={largura}:{altura}:force_original_aspect_ratio=increase,crop={largura}:{altura},"
               "fps=30,setsar=1,format=yuv420p", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               str(saida)], falha="não deu para preparar o vídeo de banco")
    return saida


def _imagem_com_juiz(roteador, loop, cena, img, i, pasta, perfil, proporcao, gerador, avisar):
    """Juiz de visão na imagem da cena; reprovada, refaz uma vez com o feedback no prompt e fica a melhor.

    Devolve os campos para o relatório (nota, juiz, revisar) ou None quando não há juiz configurado.
    """
    avaliador = getattr(loop, "avaliador", None)
    anterior = pasta / f"cena_{i - 1:02d}.png" if i > 1 else None
    try:
        av = julgar_imagem(avaliador, cena, img, anterior=anterior, gerador=gerador)
    except (ErroProvedor, OSError) as e:
        avisar(f"  ⚠ juiz da imagem indisponível ({e})")
        return {"juiz_imagem": "revisar"}
    if av is None:
        return None
    if av.sem_juiz:
        return {"juiz_imagem": "revisar"}
    campos = {"nota_imagem": av.nota, "juiz_imagem": ",".join(av.juizes)}
    if av.aprovado:
        return campos
    avisar(f"  ⚠ imagem da cena {i} reprovada pelo juiz ({av.nota}); refazendo uma vez com a correção")
    feedback = "; ".join((av.correcoes or [])[:2] + (av.problemas or [])[:2])[:300]
    if feedback and cena.get("correcao"):  # a correção pedida pelo Diego no painel (K44) continua junto
        feedback = f"{cena['correcao']}; {feedback}"
    nova = {**cena, "correcao": feedback} if feedback else dict(cena)
    reserva = img.with_name(f"{img.stem}_antes{img.suffix}")
    os.replace(img, reserva)
    try:
        return _refazer_imagem(roteador, avaliador, nova, img, reserva, anterior, perfil, proporcao, av, campos, avisar,
                               gerador)
    finally:  # por qualquer motivo (Ctrl+C, cancelamento, teto): sem imagem nova, a anterior volta e não é paga de novo
        if reserva.exists() and not img.exists():
            os.replace(reserva, img)


def _refazer_imagem(roteador, avaliador, nova, img, reserva, anterior, perfil, proporcao, av, campos, avisar, gerador):
    cena = nova
    try:
        r2 = _gerar(img, lambda saida: funcoes.gerar_imagem(
            roteador, prompt_da_imagem(nova, proporcao), saida, perfil=perfil, proporcao=proporcao, cena=nova))
        av2 = julgar_imagem(avaliador, cena, img, anterior=anterior, gerador=r2.provedor)
    except (TodosFalharam, ErroProducao, ErroProvedor, OSError) as e:
        avisar(f"  ⚠ não deu para refazer ({e}); fica a primeira")
        os.replace(reserva, img)
        return {**campos, "revisar": True}
    if av2 is None or av2.sem_juiz or (av2.nota or 0) < (av.nota or 0):
        os.replace(reserva, img)  # a primeira era melhor (ou não deu para julgar a nova)
        return {**campos, "revisar": True}
    _apagar(reserva)
    return {"nota_imagem": av2.nota, "juiz_imagem": ",".join(av2.juizes), "provedor_refeito": r2.provedor,
            **({} if av2.aprovado else {"revisar": True})}


def animadores(roteador):
    """(cadeia, grátis, primeiro pago) da tarefa animar. Grátis só vale se declarar custo_usd = 0 (K19a)."""
    cadeia = list(roteador.cadeias.get(roteador._tarefa_real("animar"), []))
    gratis, pago = [], None
    for nome in cadeia:
        cfg = roteador.provedores[nome].cfg
        if not custo_valido(cfg):
            continue
        custo = cfg.get("custo_usd", 0) + cfg.get("custo_usd_por_segundo", 0)
        if custo == 0 and "custo_usd" in cfg:
            gratis.append(nome)
        elif custo > 0 and pago is None:
            pago = nome
    if not gratis:
        raise ErroProducao("a cadeia 'animar' precisa de um provedor com custo_usd = 0 (ex.: ken_burns)")
    return cadeia, gratis, pago


def _clipe_de_ia(roteador, animar, img, video, i, dur, cena, proporcao, avisar):
    """Cena 1: um pedido só ao primeiro provedor pago. None se não pode ou não deu certo (quem chama usa o zoom)."""
    cadeia, _, pago = animar
    orcamento = roteador.orcamento
    if i != 1 or pago is None or not _pode_pedir_ia(roteador):
        return None
    try:
        with orcamento.pedido_de_ia("1"):
            return _gerar(video, lambda saida: funcoes.gerar_video(
                roteador, img, cena.get("prompt_movimento", ""), saida, duracao=dur, proporcao=proporcao,
                clima=cena.get("clima"), cena=cena, excluir=set(cadeia) - {pago}, repeticoes=0))
    except (TodosFalharam, ErroProducao, ErroProvedor, OSError) as e:
        motivo = " ".join(str(e).split())[:200]
        avisar(f"  ⚠ a cena 1 ficou sem o clipe de {pago} ({mascarar(motivo)}); usando o zoom grátis")
        return None


def _pode_pedir_ia(roteador):
    o = roteador.orcamento
    return isinstance(o, OrcamentoDoVideo) and not o.so_gratis and "1" not in o.pedidos_ia


def _tem_pedido_ia(pasta, orcamento):
    """A cena 1 desta pasta pode ser um clipe pago? Sem o orçamento do vídeo, na dúvida (há registro), protege."""
    if isinstance(orcamento, OrcamentoDoVideo):
        return "1" in orcamento.pedidos_ia
    return (pasta / "gasto.json").exists()


def _guardar_clipe(pasta):
    """Move cena_01.mp4 para antigos/ com nome numerado: um clipe que pode ter sido pago nunca é apagado."""
    clipe, antigos = pasta / "cena_01.mp4", pasta / "antigos"
    if not clipe.exists():
        return
    antigos.mkdir(exist_ok=True)
    n = 1
    while (antigos / f"cena_01_{n:02d}.mp4").exists():
        n += 1
    os.rename(clipe, antigos / f"cena_01_{n:02d}.mp4")


def _gravar_opcoes(pasta, opcoes):
    """opcoes.json: com que opções o vídeo foi feito (K44: refazer usa as mesmas e não liga o que estava desligado)."""
    try:
        (pasta / "opcoes.json").write_text(json.dumps(opcoes, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _anotar_voz(pasta, i, provedor):
    """vozes.json: qual voz gravou cada cena (K44: pedir outra voz no painel evita a mesma)."""
    vozes = _ler_json(pasta / "vozes.json")
    vozes = vozes if isinstance(vozes, dict) else {}
    vozes[str(i)] = provedor
    try:
        (pasta / "vozes.json").write_text(json.dumps(vozes, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass  # só ajuda a escolher outra voz depois: nunca para a produção


def _limpar_para_roteiro_novo(pasta):
    """Mídia do roteiro antigo sai antes de o novo ser gravado (o clipe da cena 1 vai para antigos/, K19a)."""
    try:
        _guardar_clipe(pasta)
        for arq in pasta.iterdir():  # só os nomes do Studio
            if arq.is_file() and _MIDIA_DA_CENA.fullmatch(arq.name):
                arq.unlink()
    except OSError as e:
        raise ErroProducao(f"não deu para trocar o roteiro em {pasta} ({type(e).__name__}): feche o vídeo aberto e "
                           "rode de novo") from None


def _licenca_da_trilha(biblioteca, trilha, perfil=None):
    """Licença da música passada em `--trilha`, se ela veio do acervo (K68: o aviso vai para a pasta do CapCut)."""
    from .biblioteca import _hash

    if biblioteca is None or not Path(trilha).is_file():
        return None
    ativo = biblioteca.obter(_hash(Path(trilha)), getattr(perfil, "id", perfil))
    return {k: ativo.get(k) for k in ("hash", "licenca", "titulo")} if ativo else None


def produzir_video(roteador, loop, tema, pasta, *, duracao=30, perfil=None, pesquisar=False, trilha=None, bpm=None,
                   cfg_montagem=None, aviso=None, refazer_roteiro=False, biblioteca=None, trilha_auto=True,
                   capcut=False, fatos=None, proporcao=None, conferir_voz=None, perfis_referencia=None,
                   efeitos_auto=True, publicacao=True, juiz_imagem=True, video_banco=True, ajustes=None,
                   sonoplastia_auto=True):
    """Produz o vídeo e devolve o relatório (também salvo em pasta/relatorio.json).

    perfis_referencia: arquivo das faixas por categoria (K13; padrão config/perfis_referencia.toml). Vídeo fora
    da faixa da categoria do perfil ganha alertas no relatório (não reprova).

    biblioteca: com ela, cena cuja imagem nenhuma IA conseguiu gerar usa uma foto gratuita com licença, e
    (com trilha_auto e sem `trilha`) a música de fundo é escolhida pelo clima do roteiro (K21); com efeitos_auto,
    cada corte ganha um som curto do acervo local, pelo clima da cena que entra; com sonoplastia_auto, os "sons"
    do roteiro viram sonoplastia (no tempo da palavra falada) e ambiente (sob a cena) do acervo local (K49).

    ajustes (K44, refazer pelo painel; ver refazer.py): {"cenas": {n, …} sem vídeo de banco, "vozes": {n: [provedor
    a evitar]} pedindo voz nova sem cache, "trilha_evitar": [hash], "post_pedido": "texto"}. Valem só nesta rodada.
    """
    for programa in ("ffmpeg", "ffprobe"):
        if not shutil.which(programa):
            raise ErroProducao(f"{programa} não encontrado: instale o FFmpeg (ele traz o ffprobe) e abra um "
                               "terminal novo")
    avisar = aviso or (lambda texto: None)
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    aj = ajustes or {}
    cenas_refeitas = {int(n) for n in aj.get("cenas") or ()}
    vozes_novas = {int(n): {x for x in v or () if x} for n, v in (aj.get("vozes") or {}).items()}
    sem_clipe_pago = bool(aj.get("sem_clipe_pago"))  # K44: refazer nunca pede o clipe pago (custo fora da estimativa)
    proporcao = proporcao or (perfil.formato.get("proporcao") if perfil else None) or "9:16"
    c = {**PADROES, **(cfg_montagem or {})}
    gasto_inicial, inicio = roteador.orcamento.gasto_usd, time.monotonic()
    etapas = []

    def etapa(nome, provedor=None, reaproveitado=False, **extra):
        etapas.append({"etapa": nome, "provedor": provedor, "reaproveitado": reaproveitado, **extra})

    animar = animadores(roteador)  # sem animação grátis, recusa antes de gastar
    _gravar_opcoes(pasta, {"trilha": str(trilha) if trilha else None, "bpm": bpm, "trilha_auto": trilha_auto,
                           "efeitos_auto": efeitos_auto, "publicacao": publicacao, "juiz_imagem": juiz_imagem,
                           "video_banco": video_banco, "conferir_voz": conferir_voz is not None, "capcut": capcut,
                           "sonoplastia_auto": sonoplastia_auto})
    orcamento = roteador.orcamento
    if isinstance(orcamento, OrcamentoDoVideo) and orcamento.so_gratis:
        avisar("⚠ pasta de antes do registro de gasto: só uso o que é grátis (para gastar, use outra pasta)")

    guardado = None if refazer_roteiro else _roteiro_guardado(pasta, tema, duracao, proporcao)

    # 1. Pesquisa (opcional, só se o roteiro ainda vai ser feito): fontes reais para o roteiro não inventar
    resumo = None
    if pesquisar and guardado is None:
        salva = _ler_json(pasta / "pesquisa.json")
        if isinstance(salva, dict) and salva.get("tema") == tema and salva.get("resumo"):
            resumo = salva["resumo"]
            etapa("pesquisa", reaproveitado=True)
        else:
            from .pesquisa import produzir_pesquisa

            avisar("== pesquisa")
            r = produzir_pesquisa(loop, tema)
            if r.valor and r.valor.get("resumo"):
                resumo = r.valor["resumo"]
                (pasta / "pesquisa.json").write_text(json.dumps({"tema": tema, **r.valor}, ensure_ascii=False,
                                                                indent=2), encoding="utf-8")
            etapa("pesquisa", r.provedor, nota=r.nota, aprovado=r.aprovado)

    # 2. Roteiro com juiz e loop de correção
    if guardado:
        roteiro = guardado["roteiro"]
        etapa("roteiro", reaproveitado=True, aprovado=guardado.get("aprovado"), tentativas=guardado.get("tentativas"))
        if not guardado.get("aprovado"):
            avisar("⚠ usando o roteiro já feito, que não foi aprovado pelo juiz (para refazer: --refazer-roteiro)")
    else:
        from .roteiro import produzir_roteiro

        avisar("== roteiro")
        r = produzir_roteiro(loop, tema, duracao, pesquisa=resumo, perfil=perfil, fatos=fatos or None)
        if not r.valor or not r.valor.get("cenas"):
            raise ErroProducao(f"não saiu roteiro: {r.motivo}")
        roteiro = r.valor
        _limpar_para_roteiro_novo(pasta)
        (pasta / "roteiro.json").write_text(json.dumps(
            {"tema": tema, "duracao": duracao, "proporcao": proporcao, "aprovado": r.aprovado, "nota": r.nota,
             "tentativas": len(r.tentativas or []) or 1, "roteiro": roteiro}, ensure_ascii=False, indent=2), encoding="utf-8")
        etapa("roteiro", r.provedor, nota=r.nota, aprovado=r.aprovado, tentativas=len(r.tentativas or []) or 1,
              problemas=list(getattr(r.avaliacao, "problemas", None) or [])[:5])
        _apagar(pasta / "fotos.json")
        _apagar(pasta / "creditos.txt")
        _apagar(pasta / "trilha.json")  # roteiro novo pode ter outro clima
        _apagar(pasta / "vozes.json")
        _apagar(pasta / "capa.json")  # título da capa era do roteiro antigo

    # 3. Cada cena: imagem → voz → cena animada com a duração da fala
    cenas, total = [], len(roteiro["cenas"])
    fotos = _ler_json(pasta / "fotos.json") or {}  # cena → foto gratuita usada (fonte, autor, licença)
    so_fotos = False  # depois que a IA de imagem falha numa cena, as próximas vão direto para a foto
    folga = c["folga_inicio_s"] + c["folga_fim_s"] + c["transicao_s"] + 0.5  # + pausa extra que a montagem dá
    usar_banco = bool(video_banco and biblioteca is not None and banco_de_video_pronto(roteador))
    karaoke_real = (cfg_montagem or {}).get("karaoke", PADROES.get("karaoke", True))  # K41: legenda no tempo da fala
    for i, cena in enumerate(roteiro["cenas"], 1):
        img, voz, video = pasta / f"cena_{i:02d}.png", pasta / f"voz_{i:02d}.mp3", pasta / f"cena_{i:02d}.mp4"
        try:
            if _pronto(img):
                foto = fotos.get(str(i))
                tipo = "vídeo de banco" if (foto or {}).get("video_banco") else "foto gratuita"
                etapa(f"cena {i}: imagem", f"{tipo} ({foto['fonte']})" if foto else None, reaproveitado=True,
                      **({"licenca": foto["licenca"]} if foto else {}))
            else:
                avisar(f"== cena {i}/{total}: imagem")
                banco = None
                # a cena 1 não procura banco enquanto puder pedir o clipe por IA (K19a)
                cena_de_ia = (i == 1 and not sem_clipe_pago and animar[2] is not None and _pode_pedir_ia(roteador)
                              and roteador.provedores[animar[2]].configurado() is None)
                if usar_banco and not cena_de_ia and i not in cenas_refeitas:  # K40: movimento real de banco grátis antes da imagem de IA
                    try:
                        banco = _video_de_banco(roteador, biblioteca, cena, img, proporcao, perfil, avisar)
                    except (ErroProvedor, ErroProducao, OSError) as e:
                        avisar(f"  ⚠ vídeo de banco indisponível ({e}); seguindo com imagem")
                if banco:
                    fotos[str(i)] = banco
                    (pasta / "fotos.json").write_text(json.dumps(fotos, ensure_ascii=False, indent=2), encoding="utf-8")
                    etapa(f"cena {i}: imagem", f"vídeo de banco ({banco['fonte']})", licenca=banco["licenca"])
                if not banco:  # sem vídeo de banco: imagem de IA, com a foto gratuita de reserva
                    try:
                        if so_fotos and biblioteca is not None:
                            raise ErroProducao("IA de imagem já falhou nesta rodada")
                        r = _gerar(img, lambda saida: funcoes.gerar_imagem(
                            roteador, prompt_da_imagem(cena, proporcao), saida, perfil=perfil, proporcao=proporcao,
                            cena=cena, usar_cache=i not in cenas_refeitas))
                        fotos.pop(str(i), None)
                        nota = None
                        if juiz_imagem:
                            nota = _imagem_com_juiz(roteador, loop, cena, img, i, pasta, perfil, proporcao, r.provedor,
                                                    avisar)
                        etapa(f"cena {i}: imagem", r.provedor, **(nota or {}))
                    except (TodosFalharam, ErroProducao):
                        if biblioteca is None:
                            raise
                        so_fotos = True
                        fotos[str(i)] = _foto_gratuita(roteador, biblioteca, cena, img, proporcao, perfil, avisar)
                        etapa(f"cena {i}: imagem", f"foto gratuita ({fotos[str(i)]['fonte']})",
                              licenca=fotos[str(i)]["licenca"])
                (pasta / "fotos.json").write_text(json.dumps(fotos, ensure_ascii=False, indent=2), encoding="utf-8")
            if _pronto(voz) and _tem_fala(voz):
                etapa(f"cena {i}: voz", reaproveitado=True)
            else:
                avisar(f"== cena {i}/{total}: narração")
                if i in vozes_novas:  # K44: voz nova pedida no painel (outra voz, sem reaproveitar do cache)
                    r = _gerar(voz, lambda saida: roteador.executar(
                        "voz", texto=cena["narracao"], saida=Path(saida), excluir=vozes_novas[i], usar_cache=False))
                else:
                    r = _gerar(voz, lambda saida: funcoes.gerar_voz(roteador, cena["narracao"], saida))
                conferencia = _conferir(conferir_voz, roteador, voz, cena["narracao"])
                if conferencia and not conferencia["ok"]:  # fala diferente do roteiro: tenta a próxima voz (K18)
                    avisar(f"  ⚠ a narração de {r.provedor} errou {conferencia['erros']} palavra(s) "
                           f"({conferencia['wer']:.0%}); tentando outra voz")
                    outra = voz.with_name(f"{voz.stem}_b{voz.suffix}")
                    try:  # cache liberado: se a outra voz já foi paga antes, vem de graça
                        r2 = _gerar(outra, lambda saida: roteador.executar(
                            "voz", texto=cena["narracao"], saida=Path(saida), excluir={r.provedor} | vozes_novas.get(i, set())))
                        c2 = _conferir(conferir_voz, roteador, outra, cena["narracao"])
                        if c2 is None or c2["wer"] < conferencia["wer"]:  # fica com a que errou menos
                            os.replace(outra, voz)
                            r, conferencia = r2, c2
                        else:
                            avisar("  ⚠ a outra voz não foi melhor: fica a primeira")
                    except (TodosFalharam, ErroProducao):
                        avisar("  ⚠ nenhuma outra voz disponível: fica a primeira")
                    finally:
                        _apagar(outra)
                etapa(f"cena {i}: voz", r.provedor,
                      **({"erro_palavras": conferencia["wer"]} if conferencia else {}))
                _anotar_voz(pasta, i, r.provedor)
            fala = trecho_falado(voz)  # medida uma vez: a montagem reaproveita (não mede a voz de novo)
            ini, fim, _ = fala
            # com o pedido por IA já feito, o clipe da cena 1 não é refeito por voz ou imagem mais nova (K19a)
            guardado_ia = i == 1 and _tem_pedido_ia(pasta, orcamento)
            if _pronto(video) and (guardado_ia or (not _mais_novo(img, video) and not _mais_novo(voz, video))):
                etapa(f"cena {i}: vídeo", reaproveitado=True)
            else:
                avisar(f"== cena {i}/{total}: movimento")
                if i == 1:  # ilegível agora (ou vindo do cache) pode ser um clipe pago: guarda antes de trocar
                    try:
                        _guardar_clipe(pasta)
                    except OSError as e:
                        raise ErroProducao(f"não deu para guardar o clipe da cena 1 ({type(e).__name__}): feche o "
                                           "vídeo aberto e rode de novo") from None
                dur = round((fim - ini) + folga + (1.5 if i == total else 0), 2)  # a última segura mais no fim
                clipe = _clipe_guardado(fotos.get(str(i)), biblioteca) if usar_banco else None
                feito = False
                if clipe:
                    try:
                        _gerar(video, lambda saida: _cena_de_banco(clipe, saida, dur, proporcao))
                        etapa(f"cena {i}: vídeo", f"vídeo de banco ({fotos[str(i)]['fonte']})")
                        feito = True
                    except (ErroProvedor, ErroProducao, OSError) as e:
                        avisar(f"  ⚠ não deu para usar o vídeo de banco ({e}); usando o movimento da imagem")
                elif usar_banco and (fotos.get(str(i)) or {}).get("video_banco"):
                    avisar(f"  ⚠ o vídeo de banco da cena {i} não está mais na biblioteca; usando o movimento da imagem")
                if not feito:
                    r = None if sem_clipe_pago else _clipe_de_ia(roteador, animar, img, video, i, dur, cena,
                                                                  proporcao, avisar)
                    if r is None:
                        r = _gerar(video, lambda saida: funcoes.gerar_video(
                            roteador, img, cena.get("prompt_movimento", ""), saida, duracao=dur, proporcao=proporcao,
                            clima=cena.get("clima"), cena=cena, excluir=set(animar[0]) - set(animar[1])))
                    etapa(f"cena {i}: vídeo", r.provedor)
        except TodosFalharam as e:
            raise ErroProducao(f"cena {i}: {e}") from None
        palavras = palavras_da_voz(voz, avisar) if karaoke_real else None
        cenas.append({"video": str(video), "voz": str(voz), "narracao": cena["narracao"], "fala": fala, "palavras": palavras,
                      "texto_tela": cena.get("texto_tela"), "duracao": cena.get("duracao"), "clima": cena.get("clima")})

    # 4. Trilha pelo clima do roteiro (K21): reaproveita a escolhida antes; sem trilha, o vídeo sai só com voz
    musica = None
    if trilha is None and trilha_auto and biblioteca is not None:
        guardada = _ler_json(pasta / "trilha.json")
        if isinstance(guardada, dict) and guardada.get("tema") == tema and Path(guardada.get("arquivo", "")).is_file():
            musica = guardada
            etapa("trilha", reaproveitado=True, licenca=(guardada.get("ativo") or {}).get("licenca"))
        else:
            from .trilha import SemTrilha, escolher_trilha

            avisar("== trilha")
            try:
                t = escolher_trilha(roteador, biblioteca, roteiro, duracao, perfil=perfil, aviso=avisar,
                                    evitar=aj.get("trilha_evitar"))
                ativo = {k: t["ativo"].get(k) for k in ("hash", "caminho", "licenca", "fonte", "autor", "link",
                                                        "titulo")}
                musica = {"tema": tema, "arquivo": t["arquivo"], "bpm": t["bpm"], "clima": t["clima"],
                          "nota": t["nota"], "ativo": ativo}
                (pasta / "trilha.json").write_text(json.dumps(musica, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
                etapa("trilha", ativo.get("fonte"), nota=t["nota"], licenca=ativo.get("licenca"))
            except SemTrilha as e:
                avisar(f"  ⚠ sem trilha: {e} (o vídeo sai só com a narração)")
                etapa("trilha", None, aviso=str(e))
        if musica:
            trilha, bpm = musica["arquivo"], bpm or musica.get("bpm")

    # 4b. Efeitos sonoros nos cortes (K21): só do acervo local (grátis, licença conferida, sem Freesound — D22)
    sons = []
    if efeitos_auto and biblioteca is not None and len(cenas) > 1:
        from .efeitos import escolher_efeitos
        from .montagem import duracao as duracao_audio

        escolhas = escolher_efeitos(biblioteca, [c.get("clima") for c in cenas], perfil=perfil,
                                    duracao_de=duracao_audio)
        for i, (cena, e) in enumerate(zip(cenas, escolhas), 1):
            if e:
                cena["efeito"] = e["arquivo"]
                sons.append({"cena": i, "nome": e["nome"],
                             **{k: e["ativo"].get(k) for k in ("hash", "caminho", "licenca", "fonte", "autor",
                                                               "link", "titulo")}})
        if sons:
            etapa("efeitos", "acervo", quantidade=len(sons))
        else:
            aviso_sons = ("sem efeitos sonoros no acervo; para ter: importar-sons <pasta> --licenca pixabay "
                          "--fonte Pixabay")
            avisar(f"  · {aviso_sons}")
            etapa("efeitos", None, aviso=aviso_sons)

    # 4c. Sonoplastia e ambiente pelos "sons" do roteiro (K49, spec 22): só do acervo local, grátis
    sonoplastia, sons_faltando = [], []
    if sonoplastia_auto and biblioteca is not None:
        from .sonoplastia import escolher_sons

        pedidos = [(roteiro["cenas"][i].get("sons") if i < len(roteiro["cenas"]) else None) or []
                   for i in range(len(cenas))]
        if any(pedidos):
            escolhas, sons_faltando = escolher_sons(biblioteca, pedidos, perfil=perfil)
            for i, (cena, da_cena) in enumerate(zip(cenas, escolhas), 1):
                if da_cena:
                    cena["sons"] = [{"arquivo": s["arquivo"], "tipo": s["tipo"], "gatilhos": s["gatilhos"]}
                                    for s in da_cena]
                for s in da_cena:
                    sonoplastia.append({"cena": i, "pedido": s["pedido"], "tipo": s["tipo"],
                                        **{k: s["ativo"].get(k) for k in ("hash", "caminho", "licenca", "fonte",
                                                                          "autor", "link", "titulo")}})
            if sonoplastia:
                etapa("sonoplastia", "acervo", quantidade=len(sonoplastia), faltando=len(sons_faltando))
            if sons_faltando:
                lista = "; ".join(f"cena {f['cena']}: {f['som']}" for f in sons_faltando[:8])
                avisar(f"  · sons do roteiro sem arquivo no acervo ({len(sons_faltando)}): {lista}. Para ter: "
                       "importar-acervo <pasta> --tipo sonoplastia (ou ambiente) --licenca pixabay --fonte Pixabay")
                if not sonoplastia:
                    etapa("sonoplastia", None, aviso=f"{len(sons_faltando)} sons do roteiro sem arquivo no acervo")

    # 5. Montagem final + régua da spec 03 §3.6
    avisar("== montagem final")
    final = pasta / "video_final.mp4"
    try:
        resultado = montar(cenas, final, proporcao=proporcao, trilha=trilha, bpm=bpm, cfg=cfg_montagem,
                           pasta_trabalho=pasta / "montagem", duracao_alvo=duracao)
    except (ErroMontagem, ErroProvedor) as e:
        if not musica and not sons and not sonoplastia:
            raise
        avisar(f"  ⚠ a montagem falhou com trilha/efeitos/sons ({e}); tentando só com a narração")
        for cena in cenas:
            cena.pop("efeito", None)
            cena.pop("sons", None)
        # Se falhar de novo, o problema não era a trilha nem os efeitos: o erro sobe e a trilha escolhida fica
        resultado = montar(cenas, final, proporcao=proporcao, cfg=cfg_montagem, pasta_trabalho=pasta / "montagem",
                           duracao_alvo=duracao)
        if musica:
            _apagar(pasta / "trilha.json")
            etapas.append({"etapa": "trilha", "provedor": None, "reaproveitado": False, "aviso": str(e)})
        if sons:
            etapas.append({"etapa": "efeitos", "provedor": None, "reaproveitado": False, "aviso": str(e)})
        if sonoplastia:
            etapas.append({"etapa": "sonoplastia", "provedor": None, "reaproveitado": False, "aviso": str(e)})
        musica, sons, sonoplastia = None, [], []
    conferencia = verificar_montagem(resultado, duracao_pedida=duracao)
    relatorio = {
        "tema": tema, "video": str(final), "proporcao": proporcao, "duracao_s": resultado["duracao_s"],
        "aprovado": conferencia["aprovado"], "problemas": conferencia["problemas"],
        "medidas": conferencia["medidas"], "custo_usd": round(roteador.orcamento.gasto_usd - gasto_inicial, 4),
        "tempo_s": round(time.monotonic() - inicio), "etapas": etapas,
        "titulo": roteiro.get("titulo"), "cta": roteiro.get("cta"),
        "fotos_gratuitas": {k: v for k, v in fotos.items() if int(k) <= total},
        "trilha": musica,
        "trilha_manual": (_licenca_da_trilha(biblioteca, trilha, perfil)
                          if trilha and not musica and resultado.get("trilha") else None),
        "efeitos": sons,  # som de cada corte, com fonte e licença (D18)
        "sonoplastia": sonoplastia,  # K49: sons de ação e de fundo do roteiro, com fonte e licença
        "sons_faltando": sons_faltando,  # sons pedidos pelo roteiro sem arquivo no acervo (para o K50)
    }
    categoria = getattr(perfil, "categoria", None)
    if categoria:
        from .config import RAIZ
        from .referencias import alertas_referencia, carregar_perfil, medidas_do_video

        faixas = carregar_perfil(perfis_referencia or RAIZ / "config" / "perfis_referencia.toml", categoria)
        medidas = medidas_do_video(resultado, roteiro)
        relatorio["referencia"] = {"categoria": categoria, "medidas": medidas, "perfil_medido": bool(faixas),
                                   "alertas": alertas_referencia(medidas, faixas, categoria) if faixas else []}
    terceiros = (list(relatorio["fotos_gratuitas"].values()) + ([musica["ativo"]] if musica else [])
                 + [{k: v for k, v in s.items() if k not in ("cena", "nome")} for s in sons]
                 + [{k: v for k, v in s.items() if k not in ("cena", "pedido", "tipo")} for s in sonoplastia])
    if biblioteca is not None and terceiros:
        creditos = biblioteca.creditos(terceiros)
        relatorio["creditos"] = creditos  # vai na descrição do vídeo (CC-BY exige crédito)
        (pasta / "creditos.txt").write_text(creditos or "Nenhuma mídia exige crédito.\n", encoding="utf-8")
    elif not terceiros:
        _apagar(pasta / "creditos.txt")  # sem mídia de terceiros: crédito antigo não pode ir para a descrição
    if publicacao:  # capa e texto para postar (não bloqueiam: o vídeo já está pronto)
        from .provedores.video import TAMANHOS
        from .publicacao import escrever_post, gerar_capa, gerar_texto

        avisar("== capa e texto para postar")
        largura, altura = TAMANHOS.get(proporcao) or (1080, 1920)
        capa_cfg = _ler_json(pasta / "capa.json")  # K44: título e cena escolhidos no painel
        capa_cfg = capa_cfg if isinstance(capa_cfg, dict) else {}
        n_capa = capa_cfg.get("cena") if isinstance(capa_cfg.get("cena"), int) and 1 <= capa_cfg["cena"] <= total else 1
        titulo_capa = capa_cfg.get("titulo")
        titulo_capa = titulo_capa.strip() if isinstance(titulo_capa, str) and titulo_capa.strip() else None
        try:
            relatorio["capa"] = str(gerar_capa(pasta / f"cena_{n_capa:02d}.png",
                                               titulo_capa or roteiro.get("titulo") or tema,
                                               pasta / "capa.jpg", largura=largura, altura=altura))
        except (ErroProvedor, OSError) as e:
            relatorio["capa_erro"] = str(e)
            avisar(f"  ⚠ não deu para gerar a capa ({e})")
        guardado = _ler_json(pasta / "post.json")
        roteiro_arq = pasta / "roteiro.json"
        if (not aj.get("post_pedido") and isinstance(guardado, dict) and guardado.get("titulo")
                and (pasta / "post.txt").is_file()
                and not _mais_novo(roteiro_arq, pasta / "post.json")):  # roteiro igual: reaproveita sem pagar
            post = {**guardado, "creditos": relatorio.get("creditos") or ""}
        else:
            post = gerar_texto(roteador, roteiro, tema, creditos=relatorio.get("creditos"), perfil=perfil,
                               pedido=aj.get("post_pedido"))
        try:
            relatorio["post"] = str(escrever_post(post, pasta))
        except OSError as e:
            relatorio["post_erro"] = str(e)
            avisar(f"  ⚠ não deu para gravar o post.txt ({e})")
        relatorio["custo_usd"] = round(roteador.orcamento.gasto_usd - gasto_inicial, 4)  # inclui o texto do post
    # dados da montagem: permitem exportar para o CapCut depois sem refazer nada
    (pasta / "montagem.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=str),
                                         encoding="utf-8")
    if capcut:
        from .exportar import ErroExportacao, avisos_de_licenca, exportar_capcut

        avisar("== exportação para o CapCut")
        try:
            relatorio["capcut"] = str(exportar_capcut(resultado, pasta / "capcut", creditos=relatorio.get("creditos"),
                                                      titulo=roteiro.get("titulo"), roteiro=roteiro,
                                                      avisos=avisos_de_licenca(relatorio)))
        except (ErroExportacao, ErroProvedor, OSError) as e:  # o vídeo já está pronto: só avisa
            relatorio["capcut_erro"] = str(e)
            avisar(f"  ⚠ não deu para gerar a pasta do CapCut ({e}). Feche o CapCut se estiver com a pasta aberta "
                   "e rode: exportar-capcut")
    (pasta / "relatorio.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    return relatorio
