"""Percepção: faz a IA "assistir" e "ouvir" um vídeo.

Junta, num relatório, o que um avaliador precisa:
- olhos: quadros com marcação de tempo (incluindo os de cada corte) e uma folha de contato;
- ouvidos técnicos: volume (LUFS), pico, silêncios, telas pretas e congelamentos;
- transcrição: Gemini (com GEMINI_API_KEY) ou Whisper local (faster-whisper), o que estiver disponível.
"""

import base64
import json
import os
import re
import shutil
from pathlib import Path

from . import ff
from .rede import ErroProvedor, post_json, sem_rede
from .seguranca import mascarar


def _ff(*args, capturar_stderr=False):
    proc = ff.rodar(["ffmpeg", "-hide_banner", "-nostats", *args])
    if proc.returncode != 0:
        raise ErroProvedor(f"ffmpeg falhou: {proc.stderr.strip()[-300:]}")
    return proc.stderr if capturar_stderr else proc.stdout


CAMPOS_SONDA = "format=duration:stream=codec_type,codec_name,pix_fmt,width,height,r_frame_rate:stream_disposition=attached_pic"


def sondar(arquivo, campos=CAMPOS_SONDA):
    """ffprobe num lugar só: {"format": {...}, "streams": [...]} do arquivo.

    Erro do ffprobe (arquivo corrompido, formato desconhecido) vira ErroProvedor com a mensagem dele.
    Capas de MP3/MP4 (fluxo de vídeo com disposition.attached_pic) saem da lista: não são vídeo de verdade.
    """
    try:
        proc = ff.rodar(["ffprobe", "-v", "error", "-show_entries", campos, "-of", "json", str(arquivo)])
    except FileNotFoundError:
        raise ErroProvedor("ffprobe não encontrado: instale o FFmpeg (ele traz o ffprobe)") from None
    if proc.returncode != 0:
        raise ErroProvedor(f"ffprobe não abriu o arquivo: {(proc.stderr or '').strip()[-300:] or 'erro desconhecido'}")
    try:
        dados = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        raise ErroProvedor("ffprobe devolveu uma resposta ilegível") from None
    dados["streams"] = [s for s in dados.get("streams", [])
                        if not (s.get("disposition") or {}).get("attached_pic")]
    return dados


def _fps(taxa):
    """'30000/1001' → 29.97; '0/0', vazio ou inválido → None (sem divisão por zero)."""
    try:
        num, _, den = str(taxa).partition("/")
        num, den = float(num), float(den or 1)
    except ValueError:
        return None
    return round(num / den, 2) if den and num > 0 else None


def _sondar(video):
    dados = sondar(video)
    try:
        duracao = round(float(dados.get("format", {}).get("duration")), 2)
    except (TypeError, ValueError):
        raise ErroProvedor("o arquivo não tem duração legível (corrompido ou sem mídia)") from None
    info = {"duracao_s": duracao, "tem_audio": False}
    for s in dados["streams"]:
        if s.get("codec_type") == "video" and "largura" not in info:
            info.update(largura=s.get("width"), altura=s.get("height"), fps=_fps(s.get("r_frame_rate")))
        elif s.get("codec_type") == "audio":
            info["tem_audio"] = True
    return info


def _cortes(video, limiar_seco=10, limiar_suave=5, amostras_por_s=2, juntar_s=1.0):
    """Cortes secos (quadro a quadro) e transições suaves (fade, slide: comparando quadros espaçados)."""
    tempos = []
    for filtro in (f"scdet=threshold={limiar_seco}", f"fps={amostras_por_s},scdet=threshold={limiar_suave}"):
        log = _ff("-i", str(video), "-vf", filtro, "-an", "-f", "null", "-", capturar_stderr=True)
        tempos += [float(t) for t in re.findall(r"lavfi\.scd\.time:\s*([\d.]+)", log)]
    cortes = []
    for t in sorted(tempos):
        if not cortes or t - cortes[-1] > juntar_s:
            cortes.append(round(t, 2))
    return cortes


def _intervalos(log, inicio, fim):
    comecos = [float(x) for x in re.findall(rf"{inicio}:\s*([\d.]+)", log)]
    finais = [float(x) for x in re.findall(rf"{fim}:\s*([\d.]+)", log)]
    return [[round(a, 2), round(b, 2)] for a, b in zip(comecos, finais)]


def _som(video):
    log = _ff("-i", str(video), "-af", "silencedetect=noise=-40dB:d=0.7,ebur128=peak=true", "-vn", "-f", "null", "-",
              capturar_stderr=True)
    resumo = log[log.rfind("Summary:"):] if "Summary:" in log else log
    lufs = re.search(r"I:\s*(-?[\d.]+) LUFS", resumo)
    pico = re.search(r"Peak:\s*(-?[\d.]+|-inf) dBFS", resumo)
    return {
        "lufs_integrado": float(lufs.group(1)) if lufs else None,
        "pico_dbfs": float(pico.group(1)) if pico and pico.group(1) != "-inf" else None,
        "silencios_s": _intervalos(log, "silence_start", "silence_end"),
    }


def _imagem(video):
    log = _ff("-i", str(video), "-vf", "blackdetect=d=0.2:pix_th=0.1,freezedetect=n=0.003:d=1", "-an", "-f", "null", "-",
              capturar_stderr=True)
    return {
        "telas_pretas_s": _intervalos(log, "black_start", "black_end"),
        "congelamentos_s": _intervalos(log, r"lavfi\.freezedetect\.freeze_start", r"lavfi\.freezedetect\.freeze_end"),
    }


def _quadros(video, pasta, tempos):
    pasta.mkdir(parents=True, exist_ok=True)
    arquivos = []
    for t in tempos:
        arq = pasta / f"quadro_{t:07.2f}s.jpg"
        _ff("-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(arq))
        arquivos.append(str(arq))
    return arquivos


# Fontes comuns em Linux, Windows e Mac (o drawtext do FFmpeg no Windows não acha fonte sozinho).
_FONTES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
           "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
           "/Library/Fonts/Arial.ttf"]


def _fonte():
    """Caminho de uma fonte que existe, escapado para filtro do FFmpeg; None se não houver."""
    for f in _FONTES:
        if Path(f).is_file():
            return f.replace("\\", "/").replace(":", "\\:")
    return None


def _folha_contato(video, saida, duracao, colunas=6):
    passo = max(duracao / (colunas * 2), 0.5)
    fonte = _fonte()
    texto = (f"drawtext=fontfile='{fonte}':text='%{{pts\\:hms}}':x=10:y=10:fontsize=36:fontcolor=white:box=1:"
             "boxcolor=black@0.6," if fonte else "")  # sem fonte: folha sem o tempo escrito, mas sai
    _ff("-y", "-loglevel", "error", "-i", str(video), "-vf",
        f"fps=1/{passo:.3f},scale=360:-2,{texto}tile={colunas}x2:padding=6:color=white", "-frames:v", "1", str(saida))
    return str(saida)


def ordem_transcricao():
    """Motores na ordem de uso (K39): Whisper local primeiro (grátis, sem internet), Gemini depois.
    TRANSCRICAO_ORDEM="gemini,whisper" no .env inverte (o Gemini também lista os sons)."""
    ordem = [m.strip().lower() for m in os.environ.get("TRANSCRICAO_ORDEM", "whisper,gemini").split(",")]
    return [m for m in ordem if m in ("whisper", "gemini")] or ["whisper", "gemini"]


def whisper_disponivel():
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def transcrever(video, pasta, usar_gemini=True):
    """Whisper local e Gemini, na ordem de ordem_transcricao(). Devolve {"texto", "motor"} ou {"texto": None, "motivo"}.

    usar_gemini=False pula o Gemini (quem chama já tentou e ele falhou: não paga a mesma chamada duas vezes).
    """
    motivos = []
    for motor in ordem_transcricao():
        if motor == "whisper":
            if not whisper_disponivel():
                motivos.append("whisper: instale com 'pip install faster-whisper'")
                continue
            try:
                return _transcrever_whisper(video)
            except Exception as e:  # modelo não baixou, áudio estranho...: tenta o próximo motor
                motivos.append(mascarar(f"whisper: {type(e).__name__}: {e}"))
        elif not usar_gemini:
            continue
        elif os.environ.get("GEMINI_API_KEY"):
            try:
                return _transcrever_gemini(video, pasta)
            except Exception as e:  # cai para o próximo motor
                motivos.append(mascarar(f"gemini: {e}"))
        else:
            motivos.append("gemini: falta GEMINI_API_KEY")
    return {"texto": None, "motivo": "; ".join(motivos)}


def _transcrever_gemini(video, pasta):
    audio = pasta / "audio.mp3"
    _ff("-y", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(audio))
    modelo = os.environ.get("GEMINI_MODELO_PERCEPCAO", "gemini-3.6-flash")
    r = post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        {"contents": [{"parts": [
            {"inline_data": {"mime_type": "audio/mp3", "data": base64.b64encode(audio.read_bytes()).decode()}},
            {"text": "Transcreva fielmente o áudio em português do Brasil, com marcação [mm:ss] no início de cada frase. "
                     "Depois, numa linha 'SONS:', liste músicas, efeitos e ruídos percebidos com o momento."},
        ]}]},
        {"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
        300,
    )
    texto = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])
    return {"texto": texto, "motor": f"gemini:{modelo}"}


WHISPER_MODELO_PADRAO = "small"  # ~460 MB, baixado uma vez; "base" é mais rápido e erra mais em português
_MODELOS_WHISPER = {}


def modelo_whisper():
    """Modelo carregado uma vez por execução (carregar leva segundos; transcrever cada cena é rápido)."""
    from faster_whisper import WhisperModel

    nome = os.environ.get("WHISPER_MODELO", WHISPER_MODELO_PADRAO)
    if nome not in _MODELOS_WHISPER:
        try:
            _MODELOS_WHISPER[nome] = WhisperModel(
                nome, device="cpu", compute_type="int8", **({"local_files_only": True} if sem_rede() else {}))
        except Exception as e:  # modelo não baixou (sem internet, disco): lembra e não tenta de novo nesta execução
            _MODELOS_WHISPER[nome] = e
    modelo = _MODELOS_WHISPER[nome]
    if isinstance(modelo, Exception):
        raise ErroProvedor(f"o modelo '{nome}' do Whisper não carregou: {mascarar(str(modelo))[:200]}")
    return modelo, nome


def _audio_16k(arquivo):
    """Áudio mono 16 kHz em float32 lido pelo FFmpeg do Studio (o leitor de áudio do faster-whisper, PyAV, muda
    de versão e quebra; o FFmpeg com prazo e UTF-8 é o mesmo do resto do Studio)."""
    import numpy

    proc = ff.rodar(["ffmpeg", "-nostdin", "-v", "error", "-i", str(arquivo), "-vn", "-ac", "1", "-ar", "16000",
                     "-f", "f32le", "-"], binario=True)
    if proc.returncode != 0 or not proc.stdout:
        erro = (proc.stderr or b"").decode("utf-8", "replace").strip()[-300:]
        raise ErroProvedor(f"não deu para ler o áudio para o Whisper: {erro or 'arquivo sem áudio'}")
    return numpy.frombuffer(proc.stdout, dtype=numpy.float32)


def transcrever_whisper(arquivo, palavras=False):
    """Segmentos do Whisper local em português: [{"inicio", "fim", "texto", "palavras": [(p, ini, fim)]}]."""
    modelo, _ = modelo_whisper()
    segmentos, _ = modelo.transcribe(_audio_16k(arquivo), language="pt", vad_filter=True, word_timestamps=palavras,
                                     condition_on_previous_text=False)
    saida = []
    for s in segmentos:
        item = {"inicio": round(float(s.start), 2), "fim": round(float(s.end), 2), "texto": s.text.strip()}
        if palavras:
            item["palavras"] = [(w.word.strip(), round(float(w.start), 2), round(float(w.end), 2))
                                for w in (s.words or []) if w.word.strip()]
        saida.append(item)
    return saida


def _transcrever_whisper(video):
    _, nome = modelo_whisper()
    segmentos = transcrever_whisper(video)
    linhas = [f"[{int(s['inicio'] // 60):02d}:{s['inicio'] % 60:04.1f}] {s['texto']}" for s in segmentos]
    return {"texto": "\n".join(linhas), "motor": f"faster-whisper:{nome}"}


def analisar_video(video, pasta_saida, transcrever_audio=True):
    """Gera o relatório de percepção de um vídeo e salva em pasta_saida/percepcao.json."""
    if not shutil.which("ffmpeg"):
        raise ErroProvedor("FFmpeg não instalado")
    video, pasta = Path(video), Path(pasta_saida)
    pasta.mkdir(parents=True, exist_ok=True)

    info = _sondar(video)
    cortes = _cortes(video)
    dur = info["duracao_s"]
    marcas = sorted({0.3, round(dur / 2, 2), round(max(dur - 0.5, 0), 2), *[min(c + 0.3, dur - 0.1) for c in cortes]})
    relatorio = {
        "arquivo": str(video),
        **info,
        "cortes_s": cortes,
        "cortes_por_minuto": round(len(cortes) / dur * 60, 1) if dur else 0,
        **_imagem(video),
        "som": _som(video) if info["tem_audio"] else None,
        "quadros": _quadros(video, pasta / "quadros", marcas),
        "folha_contato": _folha_contato(video, pasta / "folha_contato.jpg", dur),
        "transcricao": transcrever(video, pasta) if transcrever_audio and info["tem_audio"] else None,
    }
    (pasta / "percepcao.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2))
    return relatorio


def avaliar_video(avaliador, video, *, contexto=None, percepcao=None, gerador=None, etapa="video_final"):
    """Nível 4 (K06): juiz que assiste o vídeo inteiro, com som, e devolve a Avaliação na régua 0–100.

    video: arquivo local ou link do YouTube. percepcao: relatório de analisar_video() (níveis 1–2), que
    vai ao juiz como dado para conferir (duração, cortes, volume, transcrição).
    """
    partes = [str(contexto)] if contexto else []
    if percepcao:
        resumo = {k: v for k, v in percepcao.items() if k not in ("quadros", "folha_contato")}
        partes.append("Medições automáticas do vídeo (níveis 1–2):\n" + json.dumps(resumo, ensure_ascii=False)[:4000])
    return avaliador.avaliar(etapa, "O vídeo anexado (assista inteiro, com som).",
                             contexto="\n\n".join(partes) or None, gerador=gerador, video=video)
