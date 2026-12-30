# Revisão de modelos, preços e limites (KR1)

Revisão mensal. Os preços entram em `config/fallbacks.toml` como **estimativa por chamada** (a favor do bolso),
usada pelo teto de US$ 1,50 por vídeo (D20). Confirmar sempre na página oficial quando possível.

## 22/12/2026 (feita da nuvem; preços oficiais do Google e da DeepSeek vistos por buscas e agregadores)

| Provedor (config) | Modelo | Preço encontrado | Custo por chamada no config | Antes | Confiança |
|---|---|---|---|---|---|
| deepseek_chat | deepseek-flash (V4 Flash) | preço por horário desde ago/2026: fontes divergem; no pico até US$ 0,44 / 1,32 por 1M | **0,005** | 0,001 | média (fontes divergem) |
| deepseek_reasoner | deepseek-v4-pro | pico US$ 1,32 / 3,96; fora do pico 0,66 / 1,98 por 1M | 0,014 (mantido; dá ~0,0125 no pico) | 0,014 | média |
| gemini_flash / gemini_video | gemini-3.6-flash | 3.6/3.7/3.8 Flash em preço de lançamento (0,75 / 3,75) **até 31/12/2026**; a partir de 01/01/2027, 1,50 / 7,50 (3.8; o 3.6 não confirmado) | mantidos (já calculados a 1,50 / 7,50) | — | média |
| gemini_voz | gemini-3.8-flash-tts | US$ 0,50 por 1M de texto + **9 por 1M de áudio** (25 tokens/s); **1,00 e 18** a partir de 01/01/2027 | **0,008** por cena (até 16 s) | 0,01 | alta (página de preços do Google Cloud) |
| claude | CLAUDE_MODEL (claude-sonnet-5-5) | Sonnet 5.5 e o novo **Sonnet 5.6**: US$ 2 / 10 por 1M; Haiku 5.5: 0,10 / 0,50 | **0,04** (o raciocínio é cobrado como saída) | 0,02 | alta (referência oficial) |
| openai_mini | gpt-5.4-mini | US$ 0,75 / 4,50 por 1M | 0,009 (mantido) | 0,009 | alta |
| fal_flux | flux/schnell | US$ 0,003 por megapixel | 0,004 (mantido) | 0,004 | alta (página do fal) |
| fal_wan | wan-25-preview | US$ 0,05 / 0,10 / 0,15 por s (480p / 720p / 1080p) | 0,10/s (mantido) | 0,10/s | alta |
| cloudflare_flux | flux-1-schnell | 10.000 neurons grátis por dia (todos os modelos juntos); depois US$ 0,011 por 1.000 | cota de 10.000 (mantida) | — | alta (docs oficiais) |

**Mudanças que importam:**
- **Gemini dobra de preço em 01/01/2027** (texto, vídeo e voz). Os custos do config já usam o preço cheio, então o
  teto de US$ 1,50 continua valendo; a conta real só fica mais perto da estimativa.
- **Claude: o raciocínio é cobrado como resposta.** No Sonnet 5.6 ele não pode ser desligado; a estimativa
  sobe para US$ 0,04 por chamada (com `esforco = "low"` no config, gasta menos).
- **DeepSeek cobra por horário** desde agosto: o roteiro feito no horário de pico custa até ~4 vezes o de antes
  (ainda menos de 1 centavo por chamada).
- **Claude:** os modelos atuais recusam `temperature` (erro 400). O provedor agora ignora `temperatura` do config
  para o Claude (para ficar mais barato, use `esforco`). Saiu o **Sonnet 5.6** pelo mesmo preço; para usar, troque
  `CLAUDE_MODEL` no `.env` (nele o raciocínio não pode ser desligado e o esforço padrão é `medium`).

**Para a próxima revisão (janeiro):** confirmar o preço do Gemini 3.6 Flash depois de 01/01/2027 e o horário de
pico da DeepSeek na página oficial; testar o `gemini-3.8-flash` no lugar do 3.6.

**Fontes:** [Gemini 3.8 Flash (Apidog)](https://apidog.com/blog/gemini-3-8-flash-pricing/) ·
[Gemini 3.8 Flash (eesel)](https://eesel.ai/blog/gemini-3-8-flash-pricing) ·
[Vertex AI pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing) ·
[Text-to-Speech pricing (Google Cloud)](https://cloud.google.com/text-to-speech/pricing) ·
[DeepSeek Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing) ·
[DeepSeek preços por horário (InfoWorld)](https://www.infoworld.com/article/4209439/deepseek-raises-some-v4-prices-by-more-than-10x-as-ai-demand-strains-capacity.html) ·
[GPT-5.4 mini (OpenAI)](https://developers.openai.com/api/docs/models/gpt-5.4-mini) ·
[Wan 2.5 (fal)](https://fal.ai/models/fal-ai/wan-25-preview/image-to-video/llms.txt) ·
[FLUX.1 schnell (fal)](https://fal.ai/models/fal-ai/flux-1/schnell/llms.txt) ·
[Workers AI pricing (Cloudflare)](https://developers.cloudflare.com/workers-ai/platform/pricing/)

## 30/11/2026 — só o Kling (K61); a revisão mensal completa continua pendente

| Provedor (config) | Modelo | Preço encontrado | Custo por chamada no config | Antes | Confiança |
|---|---|---|---|---|---|
| fal_kling | kling v3 standard | US$ 0,084/s sem áudio; 0,126/s com áudio (ligado por padrão) | 0,084/s com `gerar_audio = false` | 0,14/s | alta ([página do modelo](https://fal.ai/models/fal-ai/kling-video/v3/standard/image-to-video)); falta conferir a cobrança no painel |

## 24/10/2026 (feita da nuvem; páginas oficiais do Google e de alguns provedores inacessíveis daqui)

| Provedor (config) | Modelo | Preço encontrado | Custo por chamada no config | Antes | Confiança |
|---|---|---|---|---|---|
| deepseek_chat | deepseek-flash (V4 Flash) | US$ 0,14 / 0,28 por 1M tokens | 0,001 | 0,001 | média (agregadores) |
| deepseek_reasoner | deepseek-v4-pro | US$ 1,74 / 3,48 por 1M (promoção de 75% citada, talvez encerrada) | 0,014 | 0,003 | média |
| gemini_flash | gemini-3.6-flash | US$ 1,50 / 7,50 por 1M (3.8 Flash citado a 0,75 / 3,75) | 0,015 | 0,003 | média — **testar 3.8 Flash** |
| gemini_video | gemini-3.6-flash | ~290 tokens/s de vídeo + áudio | 0,003 + 0,0009/s (30 s ≈ 0,03; sem duração conhecida, conta 60 s) | 0,05 | média |
| gemini_voz | gemini-3.8-flash-tts | não encontrado | 0,01 (mantido) | — | baixa — confirmar no teste real |
| nano_banana | gemini-3.1-flash-image | não encontrado (exige faturamento) | 0,06 (mantido) | 0,06 | baixa |
| claude | CLAUDE_MODEL (claude-sonnet-5-5) | US$ 2 / 10 por 1M (Haiku 5.5: 0,10 / 0,50) | 0,02 | 0,02 | alta (referência oficial) |
| openai_mini | gpt-5.4-mini | US$ 0,75 / 4,50 por 1M (página oficial) | 0,009 | 0,003 | alta |
| openai_imagem / openai_voz | gpt-image-2 / gpt-4o-mini-tts | não confirmado | mantidos | — | baixa (sem chave em uso) |
| fal_flux | flux/schnell | US$ 0,003 por megapixel | 0,004 | 0,004 | média |
| fal_kling | kling v3 standard | US$ 0,112–0,14 por segundo (v3) | 0,14/s | 0,084/s | média |
| fal_wan | wan-25-preview | US$ 0,05 / 0,10 / 0,15 por s (480p / 720p / 1080p) | 0,10/s | 0,05/s | média |
| tavily | busca | 1.000 créditos grátis/mês; depois US$ 0,008 por crédito | 0 (dentro do grátis) | 0 | alta (docs oficiais) |

**Mudanças de API que importam:**
- Claude: desde 21/10/2026 a API recusa `temperature`/`top_p`/`top_k` (o Studio não envia). Modelos atuais pensam
  antes de responder e o raciocínio conta no `max_tokens`: o provedor agora pede 16.000 e trata "resposta cortada"
  e "recusa" como falha (vai para o próximo da cadeia).
- ElevenLabs grátis não permite uso comercial (D2): só com plano pago.

**Para a próxima revisão:** testar `gemini-3.8-flash` no lugar do 3.6 (mais barato, se confirmado); confirmar
TTS e imagem do Gemini; preço real da promoção do DeepSeek V4 Pro; resolução que o fal usa no Wan sem parâmetro.

**Fontes:** [DeepSeek API Pricing (Puter)](https://developer.puter.com/tutorials/deepseek-api-pricing/) ·
[DeepSeek V4 Pro (Trevor Fox)](https://trevorfox.com/tools/calculators/llm-cost/deepseek/deepseek-v4-pro/) ·
[Gemini API Pricing 2026 (Morph)](https://www.morphllm.com/gemini-api-pricing) ·
[Gemini 3.8 Flash Pricing](https://anotherwrapper.com/llm-pricing/gemini-3.8-flash) ·
[Gemini API pricing 2026 (Hashnode)](https://hashnode.com/blog/gemini-api-pricing-2026) ·
[OpenAI API Pricing](https://openai.com/api/pricing/) ·
[fal.ai pricing (Wireflow)](https://www.wireflow.ai/fal-ai-pricing) ·
[Kling API vs fal (CostBench)](https://costbench.com/compare/fal-vs-kling-api/) ·
[Tavily API credits](https://docs.tavily.com/documentation/api-credits.md)
