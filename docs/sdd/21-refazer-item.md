# Spec 21 — Refazer pelo painel só o item com alteração pedida (K44)

Status: **aprovada pelo Diego em 06/12/2026**. Etapa 2 da spec 15. Ajustada depois da revisão do verificador.

## Objetivo
No painel, quando você pede alteração em um item e escreve um comentário, um botão **Refazer agora** refaz só aquele
item, usando o comentário como correção. O Studio remonta o vídeo, não paga de novo o que já estava pronto e marca o
pedido como atendido.

## Itens e o que o comentário faz
| Item | O que é refeito | Como o comentário entra |
|---|---|---|
| `cena_NN` | imagem e movimento da cena | vira `correcao` da cena no `roteiro.json` (até 300 caracteres), um campo que o prompt da imagem já usa; a imagem é pedida de novo, sem reaproveitar do cache |
| `voz_NN` (novo) | narração da cena | **começando** com texto entre aspas, esse texto vira a nova fala; sem aspas no começo, troca para outra voz da cadeia (diferente da que gravou) |
| `trilha` (novo) | música de fundo | escolhe outra trilha do acervo pelo mesmo clima, sem repetir a recusada |
| `capa` | `capa.jpg` | **começando** com texto entre aspas, ele vira o novo título (`capa.json`); "cena N" fora das aspas usa a imagem dessa cena |
| `post` | `post.txt` | vai como instrução extra para o texto (ex.: "mais curto", "sem hashtag X") |

Aspas no meio do comentário (`a palavra "chá" saiu errada`) são observação, não texto novo.
O item `video` (o vídeo inteiro) continua só registrando o pedido. Refazer tudo é rodar o `produzir` de novo.

## Regras
- **Nada é apagado.** Os arquivos antigos do item vão para `antigos/AAAA-MM-DD_HHMMSS/` dentro da pasta, e
  `video_final.mp4` também. O clipe da cena 1 vai para `antigos/` pela regra do K19a.
- **Refazer nunca pede o clipe pago da cena 1** (nem com voz nova): a cena refeita usa movimento grátis.
- **Mesmas opções da produção original** (`opcoes.json`, gravado pelo `produzir`; em pasta antiga, deduzidas do
  `relatorio.json` e do `montagem.json`): refazer não liga trilha, post, juiz de imagem nem conferência da voz que
  estavam desligados, e mantém a música escolhida com `--trilha`.
- **Voz desconhecida:** em vídeo de antes do K44 não se sabe qual voz gravou a cena; trocar a voz sem fala nova é
  recusado (sairia igual). A mensagem pede a nova fala entre aspas.
- **Teto de custo:** vale o mesmo `gasto.json` (D20). O painel mostra uma estimativa antes de refazer; o que passar
  do teto é pulado. Pasta de antes do registro de gasto usa só o que é grátis.
- **Uma produção por pasta:** a pasta fica travada (`pasta_travada`). Um segundo refazer (painel ou linha de comando)
  com a pasta em uso é **recusado** com aviso, sem mexer em nada.
- O roteador e o registro de gasto são montados **antes** de mover qualquer arquivo. Se a produção parar no meio,
  os antigos ficam em `antigos/`, o pedido continua pendente e o próximo refazer continua (a trilha recusada é lida
  de `antigos/`).
- Pedido feito enquanto o refazer roda continua pendente (só os pedidos lidos no começo ficam atendidos).
- O trabalho roda em segundo plano no servidor. O painel mostra "refazendo…", depois "pronto" ou o erro, com a
  mensagem passada por `mascarar()`.
- Texto do navegador nunca vira caminho nem HTML.
- No fim: as revisões pendentes do item ficam `atendida = 1`, e o histórico ganha "refeito" com o custo.

## Limites (ficam para depois)
- **Pedidos da fila** (`saidas/pedidos/stu_…`, do Ops ou do Hermes) não são refeitos: o resultado entregue (arquivo,
  hash, custo) ficaria desatualizado. Mensagem: faça um pedido novo.
- A correção da cena não passa pela checagem de texto pedido do K35, e o juiz de imagem julga pelo `prompt_imagem`.
- A pasta `capcut/` é gerada de novo a cada montagem (comportamento de antes do K44).

## Partes
1. `torralles_studio/refazer.py` (novo): `preparar`, `opcoes_da_producao`, `refazer_pasta`, `atender`, `pendentes`.
2. `producao.py`: `ajustes` (cenas sem banco e sem cache, voz nova evitando a anterior, trilha a evitar, pedido do
   post, sem clipe pago), `vozes.json`, `opcoes.json`, `capa.json`.
3. `trilha.py` (`evitar`), `publicacao.py` (`pedido`), `funcoes.gerar_imagem` (`usar_cache`), `banco.py`
   (`marcar_atendidas`).
4. `painel.py` e `servidor.py`: `POST /painel/api/projetos/{id}/refazer` (mesmas proteções de host, origem e token),
   estado em `GET …/projetos/{id}`; `ITEM` aceita `voz_NN` e `trilha`.
5. `painel_web/`: decisão para voz e trilha, dica do que escrever, **Refazer agora** com a estimativa, estado.
6. Linha de comando: `python -m torralles_studio refazer saidas/<tema>` (`--item cena_02`, `--comentario "…"`).

## Aceite
- Testes sem rede (K63) em `tests/test_refazer.py` e `tests/test_gasto.py`.
- Teste no navegador do Claude com `saidas/beneficios-do-cha-verde`: alteração na cena 2 → Refazer agora → só a
  cena 2 muda e o vídeo é remontado. O `video_capcut.mp4` não é tocado.
- Verificação por outro agente antes do commit `feat(K44): …`.

## Custo esperado
Uma cena: imagem (FLUX no fal.ai, cerca de US$ 0,003, ou Cloudflare grátis) mais o juiz de imagem, se estava ligado.
Voz: grátis (Edge ou Kokoro) ou centavos (ElevenLabs/OpenAI). Trilha, capa e montagem: grátis. Post: menos de
US$ 0,01.
