# Torralles Studio 1.0.0 — notas da versão

Data: 05/12/2026 · Cartão: K64 · Marca no Git: `v1.0.0`

A 1.0 é o primeiro estado estável para o Diego usar no dia a dia. As melhorias seguem na branch de trabalho e
entram na 1.1. Ver a versão instalada: `python -m torralles_studio --versao`.

## O que funciona

**Produção de ponta a ponta** (`produzir "tema" -d 30 --pesquisa`)
- Pesquisa com fontes e citações conferidas (K16), roteiro em JSON com clima e sons por cena e juiz com loop de
  correção (K07, K09, K15).
- Imagem com fallback (Nano Banana → FLUX no fal.ai → GPT Image → Cloudflare FLUX grátis), juiz de visão quando
  há chave (K36, K38); vídeo de banco grátis antes da IA (K40); animação Kling só na cena 1, uma vez por pasta
  (K19a, K61), e Ken Burns grátis nas outras.
- Voz com fallback e conferência por transcrição (ElevenLabs → OpenAI → Gemini → Edge → Kokoro local) (K18, K42).
- Trilha pelo clima, efeitos nos cortes, legenda palavra por palavra, montagem a −14 LUFS (K21, K22, K41).
- Capa (`capa.jpg`) e texto para postar (`post.txt`) com créditos.
- Retomada sem pagar de novo (SQLite, K24) e teto de **US$ 1,50 por vídeo** somando as execuções (`gasto.json`, K19a).

**Acabamento e revisão**
- Pasta para o CapCut (K23) e acabamento no CapCut web pelo navegador do Claude (skill `capcut-navegador`, K33;
  teste real em 03/12/2026 com o vídeo do chá verde: 30,5 s, 1080×1920, −13,5 LUFS).
- Painel no navegador: `servidor` → http://127.0.0.1:8765/ (projetos, aprovar ou pedir alteração) (K43).
- Percepção (`assistir`) e juiz que assiste o vídeo com som (`avaliar-video`, Gemini) (K00b, K06).

**Base**
- Modelos e custos em `config/fallbacks.toml`; cotas grátis que duram entre execuções (K34); prompt no formato de
  cada serviço (K35); sites grátis pelo navegador do Claude (skill `midia-navegador`, K37).
- Acervo medido e etiquetado com busca para agentes (K47); biblioteca por hash com licença obrigatória (K25).
- Perfis por projeto (K26), referências e calibração (K11–K14), benchmark (K31), Cérebro (K27).
- Servidor HTTP e MCP para o Ops e o Hermes (K28).
- Segurança: chaves só no `.env`, mascaradas nas mensagens; downloads só de domínios permitidos (K03, K04);
  testes sem internet nem chaves reais (K63).

## Limites conhecidos

- **Imagens**: sem consistência garantida entre cenas (K17). Imagens de IA não podem ser apresentadas como fotos reais.
- **CapCut pelo navegador do Claude**: arrastar bordas de clipes, copiar/colar, "Substituir" e escolher arquivos
  ficam com o Diego. Downloads que abrem nova aba também precisam do clique dele.
- **Juiz de imagem** precisa de uma chave com visão; sem ela, as imagens ficam "revisar".
- **Painel**: pedir alteração ainda não refaz só o item pedido (K44).
- **Sites grátis no navegador do Claude** (skill `midia-navegador`, K37): teste real pendente (logins do Diego).
- **Freesound** só em perfis não comerciais (D22). O site do Kling não é operado pelo navegador do Claude (termos);
  o Kling entra pelo fal.ai. Arquivos da Pixabay para o acervo são baixados pelo Diego; o vídeo de banco usa a API.

## Chaves (todas opcionais; veja `docs/configurar-chaves.md`)

| Chave | Destrava |
|---|---|
| `DEEPSEEK_API_KEY`, `TAVILY_API_KEY` | Roteiro e pesquisa (já prontas) |
| `GEMINI_API_KEY` | Juiz que assiste o vídeo, voz do Gemini, transcrição na nuvem |
| `FAL_KEY` | FLUX e Kling (já pronta) |
| `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` | Imagem grátis com uso comercial |
| `PEXELS_API_KEY`, `PIXABAY_API_KEY` | Vídeo e fotos de banco grátis |
| `ANTHROPIC_API_KEY` + `CLAUDE_MODEL` (ou OpenAI) | Juiz de visão nas imagens |
| `ELEVENLABS_API_KEY` | Voz premium (plano grátis sem uso comercial) |

## Fica para a 1.1

- K32: aprovação do Diego de um vídeo feito só pelo `produzir`.
- K19b (resto do K19), K17 (consistência), K62 (imagem a partir de foto com licença).
- K44 (refazer um item pelo painel), K45 (anúncios).
- K48–K50 (acervo para agentes e o primeiro acervo com o Diego).
- K29 (Ops) e K30 (Hermes), nos outros sistemas.
- Editor visual (Camada 10): só pesquisa, nada aprovado.

## Testes

`python -m unittest discover -s tests` — 654 testes OK (4 pulados) em 05/12/2026.
