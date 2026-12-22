"""Sons feitos pelo próprio Studio com o FFmpeg (K65, spec 24): efeitos de corte, sonoplastias e ambientes simples.

São produção própria (licença `proprio`): grátis, sem download e sem termos de terceiros. A qualidade é básica,
o que basta para cortes e fundos discretos. As fórmulas são fixas, então o mesmo comando gera sempre os mesmos
arquivos, e importar de novo não duplica nada (a biblioteca guarda pelo hash).
Só biblioteca padrão + FFmpeg.
"""

from pathlib import Path

from . import ff
from .rede import ErroProvedor

FONTE = "Torralles Studio (FFmpeg)"
PRAZO_S = 60


def _ruido(seletor, envelope):
    """Ruído branco determinístico (random do aevalsrc começa sempre do mesmo estado) com um envelope."""
    return f"(random({seletor})*2-1)*({envelope})"


# nome do arquivo (palavras em inglês e português, para a busca) → (tipo, duração s, fonte do som, filtros)
SONS = {
    "whoosh-passagem": ("efeito", 0.8, "aevalsrc", _ruido(0, "pow(sin(PI*t/0.8),2)"),
                        "highpass=f=300,lowpass=f=2500,flanger=delay=2:depth=4,volume=1.6"),
    "whoosh-short-passagem-curta": ("efeito", 0.4, "aevalsrc", _ruido(0, "pow(sin(PI*t/0.4),2)"),
                                    "highpass=f=500,lowpass=f=3500,volume=1.4"),
    "pop-bolha": ("efeito", 0.18, "aevalsrc", "sin(2*PI*(600*t-1500*t*t))*exp(-25*t)", "volume=0.9"),
    "click-tique": ("efeito", 0.06, "aevalsrc", _ruido(0, "exp(-200*t)"), "highpass=f=2000,volume=0.9"),
    "impact-impacto": ("efeito", 1.2, "aevalsrc",
                       "sin(2*PI*(80*t-30*t*t))*exp(-4*t)+0.5*" + _ruido(1, "exp(-30*t)"),
                       "lowpass=f=3000,volume=0.9"),
    "riser-subida": ("efeito", 2.8, "aevalsrc",
                     "(0.6*sin(2*PI*(200*t+150*t*t))+0.4*" + _ruido(0, "1") + ")*t/2.8",
                     "highpass=f=150,lowpass=f=6000,afade=t=out:st=2.6:d=0.2"),
    "sparkle-brilho": ("efeito", 1.0, "aevalsrc",
                       "+".join(f"0.25*sin(2*PI*{f}*(t-{d}))*exp(-8*(t-{d}))*gte(t,{d})"
                                for f, d in ((2093, 0), (2637, 0.08), (3136, 0.16), (4186, 0.24))),
                       "volume=1.2"),
    "chime-bell-sino": ("efeito", 2.0, "aevalsrc",
                        "0.5*sin(2*PI*880*t)*exp(-2*t)+0.25*sin(2*PI*2210*t)*exp(-3*t)"
                        "+0.15*sin(2*PI*3520*t)*exp(-4*t)", "volume=1.0"),
    "clock-tick-relogio-loop": ("sonoplastia", 5.0, "aevalsrc", _ruido(0, "exp(-300*mod(t,1))"),
                                "highpass=f=2500,volume=1.1"),
    "heartbeat-coracao-batimento": ("sonoplastia", 4.0, "aevalsrc",
                                    "sin(2*PI*55*t)*(exp(-20*mod(t,1))+0.7*exp(-20*mod(t-0.25,1))*gte(mod(t,1),0.25))",
                                    "lowpass=f=200,volume=0.9,alimiter=limit=0.89"),
    "rain-chuva-loop": ("ambiente", 30.0, "anoisesrc", "pink:7", "highpass=f=400,lowpass=f=6000,volume=0.5"),
    "wind-vento-loop": ("ambiente", 30.0, "anoisesrc", "brown:11",
                        "lowpass=f=800,tremolo=f=0.1:d=0.6,volume=1.5"),
    "room-tone-sala-silencio-loop": ("ambiente", 30.0, "anoisesrc", "brown:5", "lowpass=f=300,volume=0.4"),
}


def _comando(nome, destino):
    tipo, dur, fonte, sinal, filtros = SONS[nome]
    if fonte == "anoisesrc":
        cor, semente = sinal.split(":")
        entrada = f"anoisesrc=color={cor}:seed={semente}:amplitude=0.5:sample_rate=44100:duration={dur}"
    else:
        entrada = f"aevalsrc='{sinal}':s=44100:d={dur}"
    return ["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", entrada, "-af", filtros,
            "-ac", "2", "-c:a", "pcm_s16le", str(destino)]


def gerar(pasta, nomes=None):
    """Gera os sons em <pasta>/<tipo>/<nome>.wav. Devolve [(nome, tipo, caminho)]. FFmpeg falhou → ErroProvedor."""
    pasta = Path(pasta)
    feitos = []
    for nome in nomes or SONS:
        if nome not in SONS:
            raise ValueError(f"som {nome!r} desconhecido")
        tipo = SONS[nome][0]
        destino = pasta / tipo / f"{nome}.wav"
        destino.parent.mkdir(parents=True, exist_ok=True)
        proc = ff.rodar(_comando(nome, destino), prazo=PRAZO_S)
        if proc.returncode != 0 or not destino.is_file() or destino.stat().st_size < 1000:
            raise ErroProvedor(f"o FFmpeg não gerou {nome}: {(proc.stderr or '').strip()[:200]}")
        feitos.append((nome, tipo, destino))
    return feitos


def gerar_e_importar(biblioteca, pasta, *, perfil=None, medir_arquivo=None):
    """Gera e põe no acervo com a licença `proprio`. Devolve (importados, problemas)."""
    from .acervo import anotar_licenca, importar_arquivo, medir

    importados, problemas = [], []
    for nome, tipo, arq in gerar(pasta):
        try:
            importados.append(importar_arquivo(biblioteca, arq, tipo, "proprio", FONTE, titulo=nome, perfil=perfil,
                                               medir_arquivo=medir_arquivo or medir, provedor="ffmpeg",
                                               anotar=False))
        except (ValueError, OSError, ErroProvedor) as e:
            problemas.append(f"{nome}: {e}")
    if importados:
        anotar_licenca(biblioteca, "proprio", FONTE)
    return importados, problemas
