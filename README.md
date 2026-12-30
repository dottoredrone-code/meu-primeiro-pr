# Torralles Studio

**Versão 1.0.0** — notas em [`docs/versao-1.0.md`](docs/versao-1.0.md).

Transforma uma ideia ou um briefing em **vídeo pronto para publicar** (9:16 ou 16:9), com capa e texto para
o post. Escolhe o melhor modelo de IA em cada etapa, troca de modelo quando um falha, confere a qualidade
com juízes e respeita um teto de custo de **US$ 1,50 por vídeo**.

## Primeiro vídeo em 5 passos

1. Instale o **Python 3.11+** e o **FFmpeg** (o núcleo não precisa de outras bibliotecas).
2. Copie `.env.example` para `.env` e preencha só as chaves que tiver
   ([como obter cada chave](docs/configurar-chaves.md)). Nunca coloque chaves no Git.
3. Veja o que está pronto: `python -m torralles_studio status`
4. Produza: `python -m torralles_studio produzir "benefícios do chá verde" -d 30 --pesquisa`
   (o vídeo, a `capa.jpg` e o `post.txt` ficam em `saidas/<tema>/`; rodar de novo retoma sem pagar outra vez).
5. Revise no painel: `python -m torralles_studio servidor` e abra http://127.0.0.1:8765/
   (aprovar ou pedir alteração). Para acabamento no CapCut, use `--capcut` ou `exportar-capcut`.

Versão instalada: `python -m torralles_studio --versao`.

## Fallback entre modelos

Gera ideias, roteiros, pesquisas, imagens, vozes e vídeos. Cada função tem uma
**cadeia de fallback**: se o modelo preferido não tiver chave, atingir o limite
ou der erro, o próximo da lista assume automaticamente.

| Função | Cadeia (em ordem) |
|---|---|
| ideias | DeepSeek → Gemini → Claude → GPT → OpenRouter (grátis) → Ollama (local) |
| roteiro | DeepSeek → Claude → Gemini → GPT → OpenRouter (grátis) → Ollama (local) |
| pesquisa | Busca (Tavily → Brave) + síntese DeepSeek Reasoner → DeepSeek → Gemini → Claude → … |
| imagem | Nano Banana (Gemini) → FLUX (fal.ai) → GPT Image → Cloudflare FLUX (grátis, comercial) → Pollinations (fora: marca d'água) |
| voz | ElevenLabs → OpenAI TTS → Gemini TTS → Edge TTS (grátis) → Kokoro (local, opcional) |
| animar (imagem → vídeo) | Kling (fal.ai) → Wan (fal.ai) → Ken Burns com FFmpeg (grátis, local) |
| juízes | texto: Claude → Gemini → GPT → …; imagem: modelos com visão; vídeo final: Gemini (assiste com som) |

As cadeias e os modelos ficam em [`config/fallbacks.toml`](config/fallbacks.toml):
para mudar a ordem ou trocar um modelo, edite esse arquivo, sem tocar no código.

## Como funciona o fallback

- Provedor **sem chave** → pulado.
- **Erro temporário** (429, 5xx, rede) → tenta de novo com espera; persistindo, vai para o próximo.
- **Erro definitivo** (400, resposta inválida) → vai direto para o próximo.
- **Limite (429)** ou **chave inválida (401/403)** → o provedor fica "em descanso" e é evitado nas próximas chamadas.
- **Cota grátis acabou** (padrão de mensagem do config ou Retry-After longo) → o serviço fica fora até a cota
  renovar, mesmo numa nova execução (`python -m torralles_studio cotas`).
- **Licença** (D24): serviço com termos não conferidos, só não comercial ou com marca d'água fica fora dos vídeos
  comerciais; cada mídia guarda fonte e licença.
- **Prompt por serviço**: cada serviço recebe o prompt no formato dele, conferido antes de gastar cota.
- Roteiro que não vem em JSON válido conta como falha e passa para o próximo modelo.

## Uso

Requer Python 3.11+ e nenhuma biblioteca extra (o FFmpeg é necessário para montar vídeos;
`pip install edge-tts` opcional, para voz grátis).

```bash
cp .env.example .env              # preencha só as chaves que tiver
python -m torralles_studio status       # mostra cada cadeia e o que está pronto
python -m torralles_studio ideias "história do café"
python -m torralles_studio roteiro "história do café" -d 30
python -m torralles_studio pesquisa "origem do café no Brasil"
python -m torralles_studio imagem "coffee farm at sunrise, cinematic" -o saidas/cena1.png
python -m torralles_studio voz "O café chegou ao Brasil em 1727." -o saidas/cena1.mp3
python -m torralles_studio video saidas/cena1.png "slow camera push-in" -o saidas/cena1.mp4
python -m torralles_studio produzir "benefícios do chá verde" -d 30 --pesquisa   # vídeo completo + capa + post.txt
python -m torralles_studio prompt-midia "a cup of green tea" -m animar --movimento "pan to the right"
python -m torralles_studio refazer saidas/<tema> --item cena_02 --comentario "mais luz"   # refaz só um item
python -m torralles_studio importar-acervo dados/acervo-entrada --tipo auto --licenca pixabay --fonte Pixabay
python -m torralles_studio gerar-sons                   # efeitos e ambientes feitos pelo FFmpeg (grátis)
python -m torralles_studio acervo buscar --tipo ambiente --palavra chuva --json
python -m torralles_studio acervo faltando              # o que os roteiros pediram e o acervo não tem
```
Guia do acervo de sons e mídia: [`docs/acervo.md`](docs/acervo.md).

A lista completa de comandos está no [`CLAUDE.md`](CLAUDE.md).

## Testes

```bash
python -m unittest discover -s tests -v
```
