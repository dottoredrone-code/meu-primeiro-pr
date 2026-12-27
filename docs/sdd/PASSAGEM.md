# Passagem de bastão — Torralles Studio (atualizada em 26/12/2026)

Leia este arquivo antes de continuar. O trabalho vinha numa sessão na nuvem e continua numa sessão local no PC
do Diego (`C:\Users\Oem\meu-primeiro-pr`, branch **`claude/multi-model-integration-app-g1697x`**).
Leia também `CLAUDE.md`, `KANBAN.md`, `docs/sdd/decisoes.md` e o fim de `docs/sdd/aprendizados.md`.

## Como falar com o Diego
- Português do Brasil, simples e direto; ele acompanha pelo celular e pelo PC.
- Escolhas sempre em perguntas com opções clicáveis, com a recomendada marcada.

## Regras que não podem ser quebradas
- Nunca mostrar, copiar ou repetir chaves do `.env` (nem no chat, nem em commits). O `.env` é ignorado pelo Git.
- D9: o Studio é independente dos outros projetos (nada jurídico em código, testes ou specs).
- D2: nada AGPL ou "não comercial" no produto. D18: cada mídia guarda fonte e licença. D20: teto US$ 1,50 por vídeo.
- Protocolo: plano → implementação → **verificação por um agente diferente** → correção. Um cartão por commit
  (`tipo(Kxx): descrição`); `python -m unittest discover -s tests` antes de cada commit; push só nessa branch;
  PR só se o Diego pedir. Rodapé dos commits:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` e
  `Claude-Session: https://claude.ai/code/session_01NAT84JQjJ937ynY1rQbLgm`.

## Onde paramos (27/12/2026) — leia esta parte primeiro
O Diego pediu para centralizar o Studio em um chat só. Rodapé atual dos commits:
`Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

**Feito e verificado por agente:** K65, K67, K68 e K69. Suíte: 786 testes sem falha. O pacote Sonniss GDC 2026 está no
acervo: 298 dos 347 sons (45 longos sem uso e 4 gravados baixos demais ficaram de fora). O acervo está só no PC (`dados/`):
10 trilhas, 52 efeitos, 179 sonoplastias e 97 ambientes, todos medidos a 22 kHz. Cópias do banco em `dados/`:
`torralles-antes-sonniss-*.db` e `torralles-antes-k69-*.db`.

**Sons (K69, spec 26):** sem som bom, a cena fica sem som. Faltam no acervo, por exemplo: passos, xícara, água servindo,
batida na porta, teclado, moto e explosão. `acervo testar-sons "<pedido>"` mostra a escolha; os ajustes ficam em
`config/sons.toml`. Recusas conhecidas de sons que serviriam: "sino batendo", "barco passando" e "motor diesel".

**K32 aprovado (27/12):** chá verde com a voz Kokoro Dora em `saidas/beneficios-do-cha-verde-emporio/`, custo zero,
com `capa.jpg` e `post.txt`. Sem registro de que o chá verde já foi postado: o Diego não lembra e vai conferir no perfil.

**Defeito achado, sem cartão ainda:** a voz do Gemini (`gemini-3.8-flash-tts`) lê a instrução de tom em voz alta, porque o Studio
a manda junto do texto. A documentação do Google pede o tom em campo separado (`speech_metadata.style`). A cadeia `voz`
continua com o Gemini antes do Kokoro: até corrigir, a conferência deve recusar a fala, mas ela já terá sido cobrada.
No vídeo acima a cadeia foi trocada só para o Kokoro, com `--config`.

**Pendente, nesta ordem:** corrigir a voz do Gemini (cartão a aprovar) → régua medida → benchmark (K31) → teste real com o
Ops e o Hermes.
- **Com o Diego:** trilhas para os climas curioso e reflexivo (K50); ok para instalar o Stable Audio, 4 a 5 GB (K66).
- **ZIPs do Sonniss** (`dados/sonniss/`, 7 GB): já podem sair do disco C: (o acervo guarda a cópia dos sons).

**Só na pasta do PC, nunca commitar:** a remoção de `calculadora.py`, o `.claude/launch.json` e a "Camada 10" do `KANBAN.md`
(pesquisa sem aprovação). O `KANBAN.md` vai para o commit sem essa parte.

## Onde paramos (17/11/2026)
- **Feito e verificado:** K21 (trilha e efeitos nos cortes), K22/K32 (pico, fotos que combinam com a cena), K34
  (cotas grátis que duram), K35 (prompt por serviço com checagem antes da cota), K36 (Cloudflare FLUX grátis com
  uso comercial; Pollinations fora por marca d'água), K37 (sites grátis pelo navegador do Claude, skill
  `midia-navegador`), K38 (juiz de visão nas imagens), capa e `post.txt`, e a auditoria geral de 17/11.
- **Vídeo do chá verde:** a cena 2 é uma foto fora do tema (de antes da correção K32) e as imagens da Pollinations
  têm a marca dela. Refazer as imagens depois que a chave da Cloudflare estiver no `.env`.
- **Depende do Diego:** chave grátis da Cloudflare; chave com visão para o juiz de imagem; pagar o saldo do Gemini;
  logins nos sites (Adobe Firefly primeiro); conferir os termos da Pollinations e dos sites `a_conferir`; ouvir e
  aprovar o vídeo (K32); decidir a licença do edge-tts (painel de ferramentas, item 5).
- **Painel de ferramentas (13/11):** sem decisões ainda (faster-whisper, legenda no tempo real, vídeo de banco,
  HyperFrames, edge-tts, Kokoro, OpenCLIP). Implementar só o que o Diego aprovar.

## Antes (28/10/2026)
- **K32 (primeiro vídeo real)** rodou no PC em 21/10 com `produzir`. Diego: "não ficou tão ruim, faltam
  animações e efeitos". Já feito depois: legenda palavra por palavra, título animado, transição pelo clima,
  movimento grátis com aceleração suave e efeitos por clima, foto gratuita licenciada quando a IA de imagem falha.
- **Chaves no `.env` do PC:** Gemini, Claude, DeepSeek (recarregado), Tavily. Sem OpenAI e sem fal.ai.
  Gemini não gera imagem (falta faturamento); Pollinations cobra (402) → imagens vêm de fotos gratuitas (Openverse).
- **Voz:** edge-tts (`pip install edge-tts`). A Piper de teste fala "lh" como "l" (não usar como voz principal).
- **Placa de vídeo:** Intel HD Graphics 4600 → IA de vídeo local inviável; Diego escolheu movimento grátis sem IA.

## Próximos passos (atualizado em 24/10/2026, à noite)
Feito na nuvem desde a última passagem (tudo verificado por agente independente e na branch):
- **K21 trilha** pelo clima do roteiro (Openverse/Jamendo, licença comercial, BPM pelo FFmpeg, crédito) — entra sozinha no `produzir`.
- **K23 CapCut**: `produzir ... --capcut` ou `exportar-capcut saidas\<tema>`.
- **K28 servidor** para o Ops e o Hermes: `servidor` (HTTP local) e `mcp` (docs/servidor.md).
- **K18 voz**: voz do Gemini antes do Edge, conferência da narração por transcrição, comando `testar-voz`.
- **KR1** preços revisados (24/10). **K12** `analisar-referencia`, **K13** `perfil-referencia`, **K14**
  `nota-referencia` + `calibrar`, **K31** `benchmark` (28/10).

No PC, nesta ordem:
1. `git pull origin claude/multi-model-integration-app-g1697x`
   - **Cérebro:** com o ok do Diego, cole `docs/cerebro/2026-10-28-studio.md` na seção do Torralles Studio do
     `Cerebro_Centralizado\CEREBRO_MESTRE.md` (editar só lá) e rode o script de sincronização do Cérebro.
2. `python -m unittest discover -s tests` (deve passar; avisar se algo falhar no Windows)
3. `python -m torralles_studio testar-voz` → ouvir `saidas\teste-voz\gemini_voz.mp3` ("olha", "vermelho"). Se der 404,
   corrigir o nome do modelo TTS em `config/fallbacks.toml` (`[provedores.gemini_voz]`).
4. Refazer o chá verde sem gastar com imagens: apagar `saidas\beneficios-do-cha-verde\voz_*.mp3`, `cena_*.mp4` e
   `video_final.mp4` (manter `cena_*.png`, `roteiro.json`, `fotos.json`) e rodar
   `python -m torralles_studio produzir "benefícios do chá verde" -d 30 --pesquisa --capcut`. Conferir: trilha baixou
   do Jamendo? voz nova? pasta `capcut` abre no CapCut? Mostrar ao Diego para a aprovação do **K32**.
5. Régua medida (docs/teste-real.md 2c e 2d): `analisar-referencia` em 3–5 Shorts por canal da categoria A,
   `perfil-referencia -c A --salvar` (commitar o `config/perfis_referencia.toml`), notas do Diego com
   `nota-referencia` e `calibrar -c A`.
6. Benchmark (docs/teste-real.md 2e): `benchmark produzir`; Diego gera os 3 briefings no CapCut, InVideo, Canva,
   Flow…; `benchmark dados` para cada um; `benchmark avaliar --doc` (commitar a 04b).
7. Opcional: `python -m torralles_studio servidor` e um `POST /v1/pecas` de teste (docs/servidor.md).
8. Depois: K29 (botão "Produzir no Studio" no repositório do Torralles Ops, com autorização do Diego) e K30 (Hermes
   usando o MCP do Studio).

---

## Histórico (passagem anterior, 15–16/10/2026)

Leia este arquivo antes de continuar. O trabalho até aqui foi feito numa sessão na nuvem e continua numa sessão local no PC do Diego.

## Onde está tudo
- Repositório: `dottoredrone-code/meu-primeiro-pr`, branch **`claude/multi-model-integration-app-g1697x`**
- Specs (SDD): `docs/sdd/00` a `07` + `decisoes.md` (D1–D16)
- Protótipo: pacote `torralles_studio/` (antes `estudio_ia`) (roteador de fallback, provedores, CLI, testes: `python -m unittest discover -s tests`)

## Estado
- Fase do protocolo: **planejamento** (nada novo deve ser construído antes do plano aprovado).
- Specs prontas para revisão: qualidade (01, 03), comunidade (02), benchmark (04), dados/segurança/memória (05), Hermes (06), Torralles Ops + Cérebro (07).
- **Propostas aguardando aprovação do Diego:** D13 (integração híbrida via MCP com Hermes/Ops), D14 (Studio começa no briefing da peça criativa, interface JSON), D15 (escala 0–100 + eliminatório "fatos travados"), D16 (aprendizados vão para o Cérebro).
- Correção pendente no código (cartão futuro): 7 modelos desatualizados no `config/fallbacks.toml` (ver 00-descoberta) e download sem lista de domínios (D8).

## Atualização 16/10/2026 (2)
- D13–D16, D18 aprovadas; D17 ajustada; D19–D20 novas. Pesquisa de qualidade na spec 12.
- **Kanban montado em `KANBAN.md`** (raiz). Próximo: Camada 0 (K01–K05), sem chaves.

## Atualização 16/10/2026
- Estudo do Ops **concluído** pela sessão local (só leitura) e incorporado ao `07` (seção "Confirmação pelo código").
- Proposta de contrato Ops → Studio em `08-contrato-ops-studio.md`.
- Falta: decisão do Diego sobre D13–D16 e as questões do `08`; depois, montar o Kanban.

## Próximo passo (original, já cumprido nos itens 1–3)
1. Estudar o Torralles Ops **com autorização direta do Diego nesta conversa**: `dashboard\` (Next 16, React 19, SQLite), `dashboard\src\lib\torralles-ops\` (diretor, 6 chefes, qualidade, prompt-formato, parser-ficha, hermes-client, repo, db), `dashboard\docs\superpowers\`, worktrees `torralles-ops-fase2-marketing` e `torralles-ops-redesign-visual`, e as partes do `CEREBRO_MESTRE.md` sobre Ops, Hermes e qualidade.
2. Atualizar `docs/sdd/07-estudo-torralles-ops-cerebro.md` com o que for confirmado ou corrigido (o estudo atual veio de trechos do Cérebro até 24/08/2026). Já se sabe: a worktree `torralles-ops-criacao-produto` não existe mais; `PADRAO_QUALIDADE_CRIATIVO.md` não foi encontrado.
3. Registrar o formato real do briefing de peça criativa e propor o **contrato JSON** Ops → Studio.
4. Com D13–D16 decididos, montar o **Kanban** (spec → plano → tarefa → implementação → verificação por agente diferente → correção).

## Regras
- **D9:** Torralles é a marca de todos os projetos; o Studio é independente. Não usar exemplos de outros projetos (nada jurídico) nas specs do Studio.
- Sem chaves, senhas ou dados pessoais em arquivos do repositório.
- Seguir o protocolo de execução (skill `protocolo-execucao-ia`) e registrar aprendizados no Cérebro ao fim da fase.
