# Kanban — Torralles Studio

> Atualizado em 22/12/2026. Cada cartão aponta para a spec que o define (`docs/sdd/`).
> Fluxo de cada cartão: **Backlog → Especificado → Em andamento → Em verificação → Pronto**.

## Regras do quadro
- **Pronto para começar** (Especificado): tem spec, critérios de aceite e dependências resolvidas.
- **Pronto de verdade** (Pronto): testes passando, critérios de aceite cumpridos e **verificado por um agente diferente de quem fez** (protocolo, fase 7). Reprovado → volta para "Em andamento" com o feedback.
- **No máximo 3 cartões em andamento** ao mesmo tempo; cartões da mesma camada sem dependência entre si podem rodar em paralelo.
- Bloqueios ficam marcados com 🔒 e o que falta.
- Toda decisão nova vai para `docs/sdd/decisoes.md`; aprendizados de cada fase vão para o Cérebro (D16).

---

## ✅ Pronto
| ID | Cartão | Spec |
|---|---|---|
| K32 | Primeiro vídeo real ponta a ponta: comando `produzir` (pesquisa → roteiro com juiz → imagem, voz e cena → montagem, com retomada; foto gratuita com licença quando a IA de imagem falha). Rodou no PC em 21/10: "não ficou tão ruim, faltam animações e efeitos". Feito depois: legenda palavra por palavra, título animado, transição pelo clima, movimento com aceleração suave, efeitos por clima, trilha (K21), sonoplastia (K49) e acervo (K65). Aprovado pelo Diego em 27/12: chá verde com a voz Kokoro Dora, 28,5 s, custo zero | D19 |
| K69 | Sons certos (26/12): volume medido a 22 kHz (os agudos pareciam silêncio), `acervo atualizar --medir-de-novo`; o som pedido precisa estar no título do arquivo, com listas de estranhos, confusões, sons só de ação e verbos em `config/sons.toml` (melhor sem som do que com o errado); `acervo testar-sons`; corrigida a escolha que mudava a cada execução; verificado por agente | [26](docs/sdd/26-sons-certos-k69.md) |
| K68 | Acertos do acervo (26/12): a licença do Sonniss avisa "não redistribuir, não treinar IA" na busca, no `acervo usar` (que põe o arquivo no `.gitignore` da pasta) e na pasta do CapCut; "som de chuva" acha o mesmo que "chuva" e o `abastecer` traduz a frase; limites por importação de ZIP (20 GB, 20.000 sons, 100:1); trilha pela narração quando falta título; docs do Gemini. `License.pdf` do pacote conferido; verificado por agente | [25](docs/sdd/25-acertos-licenca-busca-k68.md) · D29 |
| K67 | Pacote Sonniss GDC (22/12): licença lida (comercial, sem crédito; proíbe redistribuir os sons e treinar IA) e licença `sonniss` no Studio; `importar-acervo <pasta ou ZIP> --tipo som` lê os ZIPs sem descompactar, recusa caminho inseguro e membro ilegível sem parar, e decide efeito, sonoplastia ou ambiente pelo nome do arquivo e pela duração (26/12: a pasta da editora não muda o tipo; música fica de fora; reimportar mantém tipo, clima e licença). Os Termos do site proíbem baixar por script: o Diego baixou os 5 ZIPs à mão. **Teste real em 26/12:** 295 dos 347 sons no acervo (26 efeitos, 177 sonoplastias, 92 ambientes); 45 longos sem uso e 7 medidos como quase em silêncio ficaram de fora; verificado por agente | [24](docs/sdd/24-acervo-pronto-k50.md) · D29 |
| K65 | Acervo pronto para o K50 (22/12): efeitos dos cortes pela família do som no nome (`whoosh-6316.mp3` toca), `importar-sons` virou atalho do acervo, `acervo atualizar` mede os itens antigos, trilha do acervo pelas medidas e pelo tema (sem voz, sem repetir entre temas), refazer nunca volta a trilha recusada, `importar-acervo --tipo auto` pela subpasta, busca em português (`chuva` acha `rain`), `acervo faltando`, `gerar-sons` (13 sons do FFmpeg, licença própria) e `acervo abastecer` (Openverse CC0/CC BY, sem Jamendo, D29); custo US$ 0; verificado por agente | [24](docs/sdd/24-acervo-pronto-k50.md) · D29 |
| K48 | Busca no acervo para os agentes (22/12): `acervo usar <hash> --para <pasta>` copia com nome legível, sem sobrescrever, e anota o crédito em `creditos.txt`; MCP `buscar_midia` e `GET /v1/midia` (só leitura); Biblioteca do painel com filtros de acervo, clima, energia e duração e correção de clima e energia; `docs/acervo.md`. Teste real com o Remotion depende de sons no acervo (K50); verificado por agente | [23](docs/sdd/23-busca-acervo-agentes.md) |
| K49 | Sonoplastia e ambiente pelos "sons" do roteiro (11/12): tradução em `config/sons.toml`, busca no acervo local (`sonoplastia.py`), som de ação no tempo da palavra falada ou logo após o corte (12 LU abaixo da voz), ambiente em loop sob a cena (22 LU), faixa `sons.wav` (também no CapCut), créditos, `sons_faltando` no relatório e `--sem-sonoplastia`; custo US$ 0. Teste real depende de sons no acervo (K50); verificado por agente | [22](docs/sdd/22-sonoplastia.md) |
| K44 | Refazer pelo painel só o item com alteração pedida (09/12): cena (correção no prompt, sem cache), voz (fala nova entre aspas ou outra voz), trilha (outra do mesmo clima), capa (título ou cena) e post; antigos em `antigos/`, mesmas opções da produção (`opcoes.json`), nunca pede o clipe pago; botão **Refazer agora** com estimativa e comando `refazer`. Teste real: cena 2 do chá verde refeita e remontada (US$ 0,00). Pedidos da fila ficam para depois; verificado por agente | [21](docs/sdd/21-refazer-item.md) |
| K64 | Versão 1.0 (05/12): `__version__ = "1.0.0"`, `--versao` e versão no `status`, README com o primeiro vídeo em 5 passos, notas em `docs/versao-1.0.md` e marca `v1.0.0` no Git; verificado por agente | — |
| K33 | CapCut operado pelo Claude no navegador do Claude: skill `capcut-navegador` (montagem + acabamento no CapCut web, login e aprovação do Diego, só mídia do Studio) e `linha_do_tempo.json`; teste real em 03/12/2026 (chá verde: imagens FLUX, convite final, 30,5 s, −13,5 LUFS, aprovado pelo Diego). Arrastar bordas, Substituir, escolher arquivos e downloads em nova aba ficam com o Diego | [13](docs/sdd/13-capcut-navegador.md) · D23 |
| K19a | Um pedido pago por vídeo e teto somando as execuções (01/12): `gasto.json` lançado antes de cada chamada, trava da pasta, só a cena 1 anima com IA e as demais usam zoom; vale em `produzir`, no servidor e no `benchmark`. 649 testes, 29 quebras propositais acusadas, demonstração com provedores falsos (sem gasto). Verificado por agente e corrigido | 20 |
| K63 | Testes nunca usam internet nem chaves reais (30/11): trava `TORRALLES_SEM_REDE=1` no produto e bloqueio em `tests/__init__.py`, exigido na primeira linha de todo teste. 591 testes, conferido por outro agente | [19](docs/sdd/19-testes-sem-rede.md) |
| K61 | Custo certo do Kling (30/11): sem áudio (`gerar_audio = false`, US$ 0,084/s) e estimativa pela duração cobrada; o perfil não muda esses campos. 573 testes com a internet bloqueada, conferido por outro agente. Falta, no próximo clipe pago, ver no painel do fal a cobrança real | [18](docs/sdd/18-imagem-referencia.md) · D20 |
| K51 | Ollama local na RX 580 (26/11): `ollama_local` troca o `qwen2.5:7b` (texto sem sentido na placa, via Vulkan) pelo `qwen3:latest` (100% na GPU); campo `pensar = false` no `openai_compat` envia `reasoning_effort: none`; bloco `<think>` do começo é retirado, raciocínio sem fechar e `finish_reason = length` viram erro (vai ao próximo); família `qwen`. Teste real: roteiro de 20 s em 36 s e post em 12 s, só pelo Ollama. Primeira carga do modelo ~2 min. Verificado por agente e corrigido | — |
| K00a | Roteador com fallback por função, provedores e CLI (protótipo) | — |
| K34 | Cotas gratuitas que duram entre execuções (tabela `cotas`, UTC no banco, Brasília na tela; cota esgotada só por padrão declarado ou Retry-After > 1 h), licença por modalidade no perfil (D24), tarefa `video` renomeada para `animar` (apelido mantido) e comando `cotas`; verificado por agente e corrigido | [14](docs/sdd/14-fila-gratuita-midia.md) · D24 |
| K35 | Prompts por serviço (`prompts_midia.py`, moldes em `config/prompts_midia.toml`): cada serviço recebe o prompt no formato dele; checagem por regra antes de gastar cota (texto pedido na imagem, nomes que o perfil evita, campos, limite, movimento); Ken Burns nunca barrado; comando `prompt-midia` | [14](docs/sdd/14-fila-gratuita-midia.md) |
| K36 | Cloudflare Workers AI (FLUX schnell, 10.000 neurons/dia, uso comercial) na cadeia `imagem`; termos de 17 serviços conferidos; Pollinations fora (marca d'água vista na imagem real, termos não abriram) — falta a chave grátis do Diego | [14](docs/sdd/14-fila-gratuita-midia.md) · D24 |
| K37 | Sites grátis no navegador do Claude: skill `midia-navegador`, `pedidos-navegador`, `importar-midia` (tipo pelos bytes, tamanho antes de abrir, só a pasta do pedido, licença do config), fila `[sites.*]` com 9 sites (hoje entra só o Adobe Firefly) — teste real pendente (logins do Diego) | [14](docs/sdd/14-fila-gratuita-midia.md) · D24 |
| K38 | Juiz de visão nas imagens (`[avaliacao.imagem]`, cadeia `juiz_imagem`, família diferente de quem gerou); reprovada, refaz uma vez com a correção e fica a melhor; sem juiz, fica "revisar" — teste real pendente (chave com visão) | [03](docs/sdd/03-parametros-avaliacao.md) · [14](docs/sdd/14-fila-gratuita-midia.md) |
| K39 | Transcrição grátis no PC (faster-whisper, modelo small) antes do Gemini: conferência da narração, percepção e tempo de cada palavra; conferência local não entra no orçamento; áudio lido pelo FFmpeg do Studio (D25) | D25 |
| K47 | Acervo medido e etiquetado (`acervo.py`): `importar-acervo <pasta> --tipo trilha|efeito|sonoplastia|ambiente|imagem|video` confere a licença, mede com o FFmpeg (duração, energia, BPM, loop, tamanho e orientação; guardado em `ativos.medidas_json`), etiqueta tipo, clima (do `--clima`, da pasta ou do nome), energia e orientação, e anota a licença da fonte em `licencas/`; `acervo buscar` (com `--json` para agentes) ordena pela duração pedida; trilhas importadas já servem ao `produzir`. Verificado por agente e corrigido. O `importar-sons` virou atalho no K65 | [16](docs/sdd/16-acervo-midia.md) |
| K46 | Skills de motion graphics só no Studio (`.claude/skills`, nível do projeto): motion-design (LottieFiles `2e1f3c0`, MIT), 8 do GSAP (`aed9cfd`, MIT), 13 do Remotion (`6f55706`) e 6 do HyperFrames (v0.9.69 `3229c3a`, Apache-2.0); projetos de teste em `motion/` (Remotion 4.0.545 e HyperFrames 0.9.69, versões exatas); teste de 10 s em 1080x1920 renderizado nos dois. Ficam fora do Git: `node_modules/`, `.hyperframes/`, `.claude/fontes-motion/` e os vídeos (`saidas/`) | D27 |
| K43 | Painel do Studio no navegador (`python -m torralles_studio servidor` → `http://127.0.0.1:8765/`): projetos e pedidos, vídeo, cenas (imagem, trecho, fala, fonte e licença), capa, post, créditos e régua; aprovar ou pedir alteração com comentário por item (tabela `revisoes`); pedido novo; biblioteca; controle (provedores, cotas, fila, gasto). Só biblioteca padrão, sem CDN, CSP só `'self'`, arquivos por lista fechada, token por cookie HttpOnly. Refazer sozinho o item com alteração pedida fica para a etapa 2 (K44) | [15](docs/sdd/15-painel.md) |
| K42 | Voz Kokoro-82M em português no PC, grátis, última reserva da cadeia de voz (pf_dora e pm_alex com 0% de erro na frase de lh/nh/rr); roda em processo separado porque o fonemizador é GPL-3 (D26); conferência da voz aceita hífen junto ou separado | D26 |
| K41 | Legenda karaokê no tempo real de cada palavra: tempo do Whisper alinhado ao texto do roteiro (palavra falada diferente, como "30"/"trinta", fica entre as vizinhas), guardado em `voz_XX.palavras.json` para a retomada; sem Whisper ou com fala que não bate, vale a estimativa; regras de leitura da legenda mantidas | D25 · [03](docs/sdd/03-parametros-avaliacao.md) |
| K40 | Vídeo de banco grátis (Pexels/Pixabay, uso comercial) nas cenas antes da imagem de IA: só clipe que combina com a cena, cortado no formato e na duração da fala, com licença e crédito; liga sozinho quando houver a chave — falta `PEXELS_API_KEY`/`PIXABAY_API_KEY` do Diego | D25 · [11](docs/sdd/11-banco-midia-gratuita.md) |
| — | Capa com título (`capa.jpg`) e texto para postar (`post.txt`: título, descrição, hashtags, créditos), ideia tirada dos concorrentes | — |
| — | Auditoria geral de 17/11 (5 agentes) corrigida: config lido em UTF-8 (acentos chegavam errados aos juízes), FFmpeg sempre com prazo e UTF-8 (`ff.py`), servidor aprova/cancela e recusa JSON malicioso, um processo por pasta de pedido, juiz com evidência no feedback e temperatura, fatos com "N por cento", retomada refaz vídeo velho e não aceita voz muda, perfil não afrouxa licença | — |
| K00b | Percepção níveis 1 e 2: quadros, cortes, som, transcrição com fallback | [10](docs/sdd/10-percepcao.md) |
| K06 | Juiz que assiste o vídeo inteiro (Gemini, vídeo + áudio, também por link do YouTube) — teste real no PC em 18/10: nota 90/100 no vídeo de demonstração | [10](docs/sdd/10-percepcao.md) |
| K21 | Trilha pelo clima do roteiro (`trilha.py`): música instrumental com licença comercial, BPM e energia medidos com FFmpeg, voz eliminatória, crédito; trilha ruim nunca derruba o vídeo; efeitos curtos nos cortes pelo clima, do acervo local (`efeitos.py`, `importar-sons`), 15 LU abaixo da voz — teste real no PC pendente (Jamendo) | [12](docs/sdd/12-pesquisa-qualidade-concorrentes.md) · D19 |
| K23 | Exportação para o CapCut (`exportar.py`, `produzir --capcut`, `exportar-capcut`): clipes por quadros, áudios alinhados no volume do vídeo, legenda .srt, guia e créditos — abrir no CapCut no PC pendente | D5 |
| K28 | Servidor do Studio para o Ops e o Hermes: contrato da spec 08, fila assíncrona no SQLite (sem produção em dobro, retomada de órfãos, teto nas retomadas), HTTP local protegido (CSRF, host, token) e MCP por stdio — teste real com o Ops/Hermes pendente | [08](docs/sdd/08-contrato-ops-studio.md) · D13 · D14 |
| K18 | Voz com fallback (voz do Gemini antes do Edge) e conferência da narração por transcrição (erro de palavras ≤ 10%, números por extenso, refaz com outra voz e fica com a melhor, dentro do teto); `testar-voz` — teste real no PC pendente (nome do modelo TTS) | [11](docs/sdd/11-banco-midia-gratuita.md) |
| K12 | `analisar-referencia` (`referencias.py`): métricas, estrutura do roteiro, tipo de gancho, 4 critérios de potencial com evidência e âncoras sugeridas; link do YouTube sem baixar, arquivo local medido pelo FFmpeg; JSON em `dados/referencias/` — teste real no PC pendente | [12](docs/sdd/12-pesquisa-qualidade-concorrentes.md) · [09](docs/sdd/09-referencias-qualidade.md) |
| K13 | Perfil de referência por categoria (`perfil-referencia -c A --salvar`): faixa 25º–75º das referências positivas (negativas ficam fora), tipos de gancho, potencial mínimo; vídeo fora da faixa da categoria do perfil ganha alerta no relatório — gerar `config/perfis_referencia.toml` com as análises reais no PC pendente | [09](docs/sdd/09-referencias-qualidade.md) |
| K14 | Calibração (`nota-referencia`, `calibrar`): suas notas 0–10 × notas do juiz por critério e por juiz (generoso, rígido, discorda muito) com recomendação; âncoras aprovadas em `config/ancoras.toml` entram no prompt da análise; reanálise mantém suas notas — suas notas nas referências (PC) pendentes | [03](docs/sdd/03-parametros-avaliacao.md) · [09](docs/sdd/09-referencias-qualidade.md) |
| K31 | Benchmark prático (`benchmark` com `briefings`, `produzir`, `dados` e `avaliar`): os 3 briefings da spec 04, vídeos do Studio com um teto por vídeo, dados anotados à mão das outras ferramentas, mesma régua para todos (checagens do FFmpeg + mesmo juiz) e relatório comparativo (`--doc` grava a 04b) — rodar no PC e gerar os vídeos nas outras ferramentas pendente | [04](docs/sdd/04-benchmark.md) |
| K00c | Planejamento: specs 00–12 e decisões D1–D20 | [decisões](docs/sdd/decisoes.md) |
| K01 | Modelos atualizados + Kling v3 `start_image_url` (teste de contrato por família) | [00](docs/sdd/00-descoberta.md) |
| K02 | Pacote renomeado para `torralles_studio` | D1 |
| K03 | Downloads seguros: domínios permitidos, redirecionamento conferido antes de seguir, limite de tamanho e prazo total | [05](docs/sdd/05-dados-seguranca-memoria.md) · D8 |
| K04 | Chaves mascaradas + teto de custo de US$ 1,50 | D8 · D20 |
| K05 | `CLAUDE.md` do projeto | [05](docs/sdd/05-dados-seguranca-memoria.md) |
| K07 | Avaliador na régua 0–100: eliminatórios, pesos, pisos, juízes de outra família, desempate | [03](docs/sdd/03-parametros-avaliacao.md) · D15 |
| K08 | Checador de fatos travados (preço, link, percentual, obrigatórios) | [08](docs/sdd/08-contrato-ops-studio.md) · D15 |
| K10 | Relatório de qualidade e custo por peça (JSON) | [01](docs/sdd/01-controle-qualidade.md) |
| K09 | Loop de correção: refaz só a peça, feedback delimitado, limites, teto de custo, melhor tentativa | [01](docs/sdd/01-controle-qualidade.md) |
| K24 | SQLite: projetos, peças, tentativas, avaliações, custo; retomada sem pagar de novo e cache | [05](docs/sdd/05-dados-seguranca-memoria.md) · D6 |
| K26 | Perfis por projeto que não se misturam (estilo, voz, formato, kit visual, memória; ligação com o Hermes) | D11 · D13 |
| K25 | Biblioteca de mídia por hash, licença obrigatória, busca por etiqueta, procedência e etiquetas por perfil | [05](docs/sdd/05-dados-seguranca-memoria.md) · [11](docs/sdd/11-banco-midia-gratuita.md) |
| K15 | Roteiro em JSON com clima e sons por cena (esquema + régua + fatos travados + perfil) | [03](docs/sdd/03-parametros-avaliacao.md) |
| K16 | Pesquisa com fontes delimitadas e citações sempre conferidas (2 domínios) | [03](docs/sdd/03-parametros-avaliacao.md) |
| K27 | Aprendizados de produção para o Cérebro (só tentativas julgadas; instruções positivas com números) | D16 |
| K11 | Canais de referência: lista base aprovada, categoria A completa (`config/referencias.toml`); C, D e F aguardam suas indicações | [09](docs/sdd/09-referencias-qualidade.md) · D17 |
| K20 | Mídia gratuita em 3 camadas com licença por arquivo (Freesound só em projetos não comerciais, D22) — teste real pendente com as chaves | [11](docs/sdd/11-banco-midia-gratuita.md) · D18 · D22 |
| K22 | Montagem final (`montagem.py`, comando `montar`): tempo da fala, cortes na batida, legendas sincronizadas na área segura, trilha 12 LU abaixo da voz, −14 LUFS e conferência automática. A escolha da trilha (K21) e a voz com fallback (K18) entram depois | [03](docs/sdd/03-parametros-avaliacao.md) · [12](docs/sdd/12-pesquisa-qualidade-concorrentes.md) |

## 🔍 Em verificação
| ID | Cartão | Spec |
|---|---|---|

## 🛠️ Em andamento
| ID | Cartão | Spec |
|---|---|---|

## 📋 Especificado (pronto para começar)

### Camada 0 — Fundação
✅ Concluída em 16/10/2026 (verificada por agente independente; ver `docs/sdd/aprendizados.md`).

### Camada 1 — Qualidade (depende da Camada 0)
K07–K10 prontos em 16/10/2026. Falta só o K06 (roda no PC, com a chave do Gemini).

| ID | Cartão | Spec | Depende de | Critérios de aceite |
|---|---|---|---|---|

### Camada 2 — Referências (D17; corre em paralelo à Camada 1)
| ID | Cartão | Spec | Depende de | Critérios de aceite |
|---|---|---|---|---|

### Camada 3 — Produção (depende das Camadas 0 e 1)
| ID | Cartão | Spec | Depende de | Critérios de aceite |
|---|---|---|---|---|
| K17 | 🔒 Imagens com consistência entre cenas (Nano Banana 2 / FLUX) | [03](docs/sdd/03-parametros-avaliacao.md) | K01 · K09 · **chaves** | Juízes aprovam consistência e anatomia |
| K70 | Voz do Gemini sem ler a instrução de tom em voz alta: tom em campo separado, no formato oficial do Google. Código pronto e verificado por agente em 28/12; **não confirmado no Gemini real** | [27](docs/sdd/27-voz-gemini-k70.md) | 🔒 teste real de até US$ 0,02 (o Diego adiou em 28/12) | As 2 frases de 27/12 sem a instrução na fala, ouvidas pelo Diego |
| K19b | Melhorias que restam do K19 (K19a pronto em 01/12: só a cena 1 pede clipe pago, spec 20) — zoom local já segue a proporção do perfil e o movimento da cena (17/10) | D20 | K01 · K04 · chave fal.ai ✅ (21/11: `FAL_KEY` no `.env`; Kling animou 5 s da cena do chá verde) | Custo dentro do teto; sem congelamento indevido |

### Camada 4 — Dados e memória (pode começar junto com a Camada 1)
✅ Concluída em 16/10/2026 (K24–K27).

| ID | Cartão | Spec | Depende de | Critérios de aceite |
|---|---|---|---|---|

### Camada 5 — Integração (depende das Camadas 1, 3 e 4)
| ID | Cartão | Spec | Depende de | Critérios de aceite |
|---|---|---|---|---|
| K29 | No Torralles Ops (outro repositório): botão "Produzir no Studio" + colunas novas | [08](docs/sdd/08-contrato-ops-studio.md) | K28 | Peça volta com arquivo, nota e custo |
| K30 | Hermes: skill/perfil que chama o Studio | [06](docs/sdd/06-estudo-hermes.md) | K28 | Pedido pelo Hermes gera vídeo |

### Camada 6 — Validação
| ID | Cartão | Spec | Depende de | Critérios de aceite |
|---|---|---|---|---|

### Camada 8 — Painel (spec 15)
| ID | Cartão | Spec | Depende de | Aceite |
|---|---|---|---|---|
| K45 | Anúncios (chamada para ação, formatos por plataforma, cuidado com promessas) como novo tipo de peça no painel | — | K43 | Spec própria aprovada pelo Diego |

### Camada 9 — Acervo de mídia para os agentes (spec 16, aprovada pelo Diego em 21/11/2026)
| ID | Cartão | Spec | Depende de | Aceite |
|---|---|---|---|---|
| K50 | Primeiro acervo com o Diego (~20 trilhas, ~40 efeitos, ~20 sonoplastias e ambientes): 10 trilhas já baixadas em `dados/acervo-entrada`; um comando importa tudo (`docs/acervo.md`) | [16](docs/sdd/16-acervo-midia.md) · [24](docs/sdd/24-acervo-pronto-k50.md) | K47 · K65 | `acervo` lista itens com licença e medidas |
| K66 | Sons por IA no PC (Stable Audio Open Small, efeitos e ambientes de até 11 s) em processo separado | [24](docs/sdd/24-acervo-pronto-k50.md) · D29 | K65 · registro na Stability e termos no Hugging Face (Diego) · **ok para instalar** | Gera e importa com a licença certa, sem mexer no núcleo |

### Camada 7 — Fila gratuita de imagem e vídeo (D24)
✅ K34–K38 prontos em 17/11/2026 (verificados por agentes independentes). Testes reais dependem do Diego (veja
"Bloqueios atuais").


### Camada 11 — Custo e fidelidade do produto (spec 18, proposta)
| ID | Cartão | Spec | Depende de | Aceite |
|---|---|---|---|---|
| K62 | Imagem a partir de uma foto com licença, com um só pedido pago por comando | 18 | K61, foto com permissão, termos do modelo | Critérios da spec 18 |

## 🔁 Recorrentes
| ID | Cartão | Frequência |
|---|---|---|
| KR1 | Verificar modelos, preços e limites gratuitos dos provedores (última: 22/12/2026, `docs/sdd/revisao-modelos.md`; próxima em janeiro: Gemini dobra de preço em 01/01/2027) | Mensal |
| KR2 | Recalibrar juízes ao trocar um modelo ou a cada mês | Mensal |

---

## Ordem e paralelismo

```mermaid
graph LR
  subgraph C0[Camada 0 · Fundação]
    K01 & K02 & K03 & K04 & K05
  end
  K01 --> K06
  K00b --> K07 --> K09 --> K17
  K04 --> K09
  K07 --> K10 --> K27
  K11 --> K12
  K06 --> K12 --> K13 --> K31
  K12 --> K14
  K01 --> K15 --> K22
  K01 --> K16
  K01 --> K19
  K03 --> K20 --> K21 --> K22
  K18 --> K22 --> K23
  K02 --> K24 --> K25
  K24 --> K26
  K22 --> K28 --> K29
  K28 --> K30
  K22 --> K32
```

## Bloqueios atuais
| O que falta | Destrava |
|---|---|
| Teste real com `GEMINI_API_KEY` no PC (`.env`; os segredos da nuvem não servem ao Gemini) | K06, K12, K21 (ouvir trilhas) |
| Suas indicações de canais para as categorias C, D e F (`config/referencias.toml`) | K12–K14 nessas categorias (a A já pode seguir) |
| Chaves de produção (ElevenLabs; fal.ai ✅ em 21/11, DeepSeek e Tavily já prontas) | K16–K19 com provedores reais |
| Chaves grátis do Pexels e da Pixabay (`PEXELS_API_KEY`, `PIXABAY_API_KEY`) | K40: vídeo de banco nas cenas (e fotos melhores que as do Openverse) |
| Chave grátis da Cloudflare (`CLOUDFLARE_ACCOUNT_ID` e `CLOUDFLARE_API_TOKEN` no `.env`) | K36: imagem grátis com uso comercial (a Pollinations saiu por marca d'água) |
| Chave com visão (`ANTHROPIC_API_KEY` + `CLAUDE_MODEL`, ou OpenAI, ou o Gemini pago) | K38: nota do juiz nas imagens (sem ela, as imagens ficam "revisar") |
| Seus logins nos sites (Adobe Firefly primeiro) e leitura dos termos dos sites `a_conferir` | K37: teste real com a skill `midia-navegador` |
