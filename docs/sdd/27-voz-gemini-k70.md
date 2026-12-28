# 27 — Spec: a voz do Gemini não lê mais a instrução de tom (K70)

**Status:** aprovada pelo Diego em 28/12/2026, **sem o teste pago por enquanto**. Código pronto; **falta confirmar no
Gemini real** (item 3 do aceite). **Origem:** teste de voz de 27/12/2026.
**Depende de:** K18. Nada para instalar. Custo: até US$ 0,02, só no teste real do fim.

## Objetivo
A voz do Gemini fala só a narração da cena, e o tom continua valendo.

## O defeito
- `GeminiVoz` (`provedores/voz.py`) manda `"{tom}: {texto}"` como um texto só. O modelo `gemini-3.8-flash-tts` trata esse
  campo como a fala exata e lê o tom em voz alta. Aconteceu nas 2 frases do teste.
- O Gemini vem antes do Edge e do Kokoro na cadeia `voz`. Num vídeo, a fala é paga (cerca de US$ 0,008 por cena), a
  conferência deve recusá-la e o Studio passa para outra voz.
- O teste atual não pega o defeito: só confere se a narração está *dentro* do texto enviado.

## O que a documentação do Google diz (lida em 28/12/2026)
- `text` é a fala exata; o tom vai em `annotations: [{"type": "speech_metadata", "style": "…"}]`.
- O exemplo oficial usa o endereço `v1beta/interactions`. A resposta traz o áudio em `steps[]` (`model_output`) →
  `content[]` (`audio`) → `data`, em WAV de 24 kHz.
- No endereço que usamos hoje (`generateContent`), o modelo funciona, mas não há exemplo do tom separado.
- `store` diz se o Google guarda o pedido e a resposta. O valor padrão não foi encontrado na documentação.

## O que entra
1. **Pedido no formato oficial** (`GeminiVoz.executar`): endereço `v1beta/interactions`, `text` só com a narração, tom em
   `style`, voz em `generation_config.speech_config` e `store: false`, para não deixar o pedido guardado.
2. **Leitura da nova resposta:** pega o último áudio de `steps[]`. Sem áudio ou com áudio vazio, dá o erro de hoje e a
   cadeia segue para a próxima voz. A conversão para MP3 (`_gravar_audio`) não muda.
3. **Tom no `config/fallbacks.toml`** (`tom` em `[provedores.gemini_voz]`), curto: "natural e claro, em ritmo de vídeo
   curto". Sem tom, o campo não é enviado. O `tom` já entra na chave do cache; hoje não há voz do Gemini guardada nele.

## Alternativa descartada
Tirar o tom e continuar no endereço atual. É uma mudança menor, mas perde o controle do tom.

## Fora deste cartão
Trocar a ordem das vozes, a voz Kore ou o modelo; tom diferente por cena; marcas como `<short pause>`.

## Aceite
1. Testes sem rede: `text` **igual** à narração; tom só em `style`; sem tom, sem `annotations`; `store` falso; WAV da nova
   resposta vira MP3 com a duração certa; resposta sem áudio ou vazia dá erro. O primeiro teste falha no código de hoje.
2. Um agente diferente confere o código.
3. Teste real pago, até US$ 0,02: as 2 frases de 27/12 no Gemini. A transcrição não pode ter nada da instrução, e o Diego
   ouve o resultado, com atenção ao sotaque e à pronúncia (o tom novo não cita mais "português do Brasil" nem "lh, nh, r").
   **Adiado pelo Diego em 28/12/2026.** Até lá, se o Google recusar o pedido, a cadeia segue para a próxima voz.
4. Suíte completa; só então commit `fix(K70): …` e push.

## Acréscimos da verificação
- Taxa de áudio absurda vira erro da voz (antes escapava do `testar-voz`).
- Resposta com `status` diferente de `completed` é recusada: áudio pela metade não serve.
- O pedido diz `audio/wav` de forma explícita, em vez de depender do padrão.
