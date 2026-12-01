# Spec 20 — Gasto seguro e cena animada por IA (K19a)

> **Aprovada pelo Diego e implementada em 01/12/2026.** Depende do K61 e do K63
> (prontos). As opções (`--cenas-ia`, `--refazer-cena`, `--so-plano`, `max_cenas_ia`) ficam para o K19b, com spec própria.

## Objetivo
Só o gancho (cena 1) usa IA de vídeo, **no máximo um pedido pago por pasta, para sempre**, e o teto vale para o vídeo
inteiro, somando todas as execuções.

## Hoje
- Cada cena tenta Kling, Wan e zoom até o teto; a repetição automática pode pagar duas vezes.
- `produzir` recomeça o teto a cada execução. O servidor guarda `gasto.json`, mas arquivo ilegível vira zero, e o teto do
  pedido substitui o do perfil em vez de valer o menor.
- Queda depois do pagamento, voz mais nova, arquivo vazio, roteiro novo e `benchmark --refazer` fazem pagar de novo.

## O que entra
### 1. Um registro por vídeo (`torralles_studio/gasto.py`, novo)
- `OrcamentoDoVideo(teto, pasta, trava)` substitui o `OrcamentoDoPedido` no mesmo `gasto.json`:
  `{"gasto_usd": total, "pedidos_ia": {"1": {"provedor", "valor"} ou "anterior"}}`. O arquivo novo sempre traz `pedidos_ia`; `"so_gratis": true`
  é opcional (seção 5).
- No objeto, como hoje: `gasto_usd` é só desta execução, `anterior` é o das passadas e `teto_usd = max(0, teto − anterior)`.
  `relatorio.custo_usd` e o `custo_usd` do servidor não mudam de sentido.
- Teto = o **menor** entre config, perfil e pedido.
- Pasta nova: depois de travar e **antes de qualquer etapa**, cria o arquivo com gasto 0 e `pedidos_ia` vazio; se não gravar,
  `ErroGasto`. Ilegível, negativo, `nan`, infinito ou sem número: `ErroGasto`, sem gastar e sem mexer no arquivo.
- `registrar` roda **antes** de cada chamada e recusa com `ErroGasto` se: a trava da pasta não é mais deste processo; o custo
  não é finito ou é negativo (qualquer provedor); já existe `pedidos_ia["1"]` e o pedido é de clipe de IA. Depois grava em
  provisório, `fsync` e troca; se não gravar, `ErroGasto`. O pedido de IA é gravado na mesma troca que o gasto.
- `ErroGasto(BaseException)`, como `PedidoCancelado`: nenhuma captura geral do caminho o engole. Só é tratado em três bordas:
  servidor (o pedido falha e o trabalhador continua), `produzir` e `benchmark` (mensagem clara, com a execução registrada).
- Acerto de cache não chama `registrar`.

### 2. Uma pasta, uma produção
- `produzir`, `benchmark` e servidor: travam a pasta, **depois** leem o `gasto.json` e instalam o orçamento. Ocupada:
  recusa sem gastar.
- O batimento roda numa linha de execução à parte e só renova a trava se ela ainda for deste dono (vale também no
  servidor). Cada execução usa um token próprio para a trava, separado do `self.dono` do banco.
- No servidor, `processar_proximo` passa a trava a `fabricar_peca` pelo mesmo mecanismo do `continuar` (`_aceita`). Chamada
  direta, sem trava: `fabricar_peca` trava e solta ela mesma.
- Em `produzir_video`, com um orçamento que não é `OrcamentoDoVideo`, `animar` usa só provedor grátis.

### 3. A cena 1 e as outras
- **Cena 1:** só o **primeiro** provedor da cadeia `animar` com custo > 0, com repetições = 0 nessa chamada. Pulado, com
  falha, sem teto ou com arquivo vazio: zoom, nunca o próximo pago. `KeyboardInterrupt`, `PedidoCancelado` e `ErroGasto` sobem.
- **Outras cenas:** só provedores que declaram `custo_usd = 0` (o `ken_burns` passa a declarar). Provedor de `animar` sem
  custo declarado não é usado. Sem nenhum grátis na cadeia, recusa no começo.
- **Vídeo de banco:** a cena 1 não procura enquanto não houver `pedidos_ia["1"]` e o primeiro pago estiver configurado.
- Vale para `produzir`, servidor e benchmark; a tarefa é resolvida pelo apelido (`video` → `animar`). O comando `video`
  avulso não muda.

### 4. Retomada sem pagar de novo
- Com `pedidos_ia["1"]`, a cena 1 nunca mais chama provedor pago, e `cena_01.mp4` legível **nunca é refeito** por voz ou
  imagem mais nova: a montagem já desacelera ou segura o último quadro. Se não há arquivo legível: zoom.
- **Roteiro novo:** antes de gravar o `roteiro.json`, move `cena_01.mp4` para `antigos/` com nome numerado e limpa a mídia
  antiga. Se não conseguir mover ou limpar, para. A cena 1 nova é zoom; para outro clipe pago, outra pasta.
- **`benchmark --refazer`** trava a pasta, não apaga `_studio` e faz roteiro novo. O vídeo e os números antigos vão para
  `_studio/anterior/`; a marca `refazendo.json` permite continuar depois de uma falha sem pagar tudo de novo.
- **Imagem:** se o juiz pede outra e a nova não sai, por qualquer motivo, a anterior volta (`finally`), para não pagar de novo.
- **Conferência de voz:** Whisper disponível e primeiro na ordem: esconde a chave do Gemini e não lança gasto. Senão, lança
  antes da chamada; se não couber, não confere.

### 5. Pastas anteriores ao K19a
Pasta com roteiro, mídia de cena ou `gasto.json` sem a chave `pedidos_ia`: marca `pedidos_ia["1"] = "anterior"`, gravado antes
da primeira chamada, e mantém o clipe que existir.
- Com `gasto.json` do servidor: o saldo é conhecido e continua valendo.
- Sem ele, o gasto passado é desconhecido: grava `"so_gratis": true` no `gasto.json`. **Enquanto essa marca existir**, em
  qualquer execução, `teto_usd = 0`. Para gastar, outra pasta.

## Não entra
Escolha das cenas (K19b), painel, novos modelos, imagem por referência (K62), voz do Gemini (K54) e reserva de dinheiro para o
clipe: a cena 1 já é animada antes das outras; se o teto não couber, ela vira zoom, com aviso.

## Limites
- O registro é estimativa, não fatura: a cobrança real está no painel do provedor.
- Apagar a pasta inteira ou copiar só parte dela perde o controle. O comando `video` avulso fica fora do registro.
- Um zoom usado depois de uma falha paga também não é refeito por voz nova.

## Arquivos
Novo: `torralles_studio/gasto.py`, `tests/test_gasto.py`. Mudam: `producao.py`, `funcoes.py`, `roteador.py` (repetições por
chamada), `servico.py`, `__main__.py`, `config/fallbacks.toml`, `tests/test_producao.py`, `tests/test_roteador.py`,
`tests/test_servidor.py`, `tests/test_benchmark.py`, `tests/test_whisper_local.py`, `tests/test_juiz_imagem.py`, `benchmark.py`
(texto de ajuda), `CLAUDE.md`, `KANBAN.md`.

## Aceite (provedores falsos, com a trava do K63)
- [ ] 3 cenas: só a 1 chama o pago, uma vez; o segundo pago da cadeia nunca é chamado.
- [ ] Falha temporária, falha de download, arquivo vazio e teto curto: no máximo 1 pedido, e o vídeo sai com zoom.
- [ ] Interromper logo após o lançamento e retomar: 1 pedido no total. Voz nova, imagem nova, roteiro novo e
      `benchmark --refazer`: 1 pedido no total.
- [ ] Gasto total ≤ teto somando 3 execuções; perfil de US$ 0,50 com pedido de 1,50 gasta até 0,50.
- [ ] `gasto.json` ilegível, `nan`, negativo ou sem escrita: nenhuma chamada paga em produção, juiz, voz e post; o trabalhador do
      servidor continua vivo e atende o próximo pedido.
- [ ] Trava tomada por outro processo: o próximo lançamento é recusado e o batimento não renova a trava alheia. Duas
      produções na mesma pasta: a segunda recusa. Etapa de mais de 180 s não perde a trava.
- [ ] Servidor: retomada não desconta duas vezes; formato antigo é lido e não paga outro clipe.
- [ ] Pasta antiga com mp4, com e sem `gasto.json`: zero clipes pagos e mp4 com o mesmo hash; sem `gasto.json`,
      a **segunda** execução continua sem nenhuma chamada paga.
- [ ] Vídeo novo interrompido antes do primeiro gasto: na retomada não é tratado como antigo.
- [ ] Nenhum clipe aceito é apagado (hash em `antigos/`). Imagem não some em Ctrl+C durante o juiz.
- [ ] Custo não declarado em `animar`, negativo ou `nan` em qualquer provedor: não é chamado. Sem grátis: recusa no começo.
- [ ] Comando `video` avulso igual. Suíte completa sem falha; verificação por outro agente, só leitura.
