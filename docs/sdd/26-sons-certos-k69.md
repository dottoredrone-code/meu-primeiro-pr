# 26 — Spec: volume dos agudos e escolha certa dos sons (K69)

**Status:** aprovada pelo Diego em 26/12/2026 ("Aprovo com as 3 regras"). **Origem:** defeitos vistos na importação real do Sonniss
(26/12/2026, [passagem](PASSAGEM.md)). **Depende de:** K49, K65, K67, K68. Custo US$ 0, nada para instalar.

## O que foi medido no acervo real (só leitura)
- **Volume:** 335 áudios medidos a 4 kHz (hoje) e a 22 kHz. **29 mudam de nível de energia**, todos para cima; o maior
  ganho foi de 31 dB. Nenhuma das 10 trilhas muda.
- **Recusados como "quase em silêncio":** dos 7, **3 voltam** (selva −22 dB, brilho de botão −25 dB, sinos de Natal
  −45 dB). Os outros 4 (escova, tesoura, cartas, fogueira em B-format) ficam entre −63 e −67 dB também a 22 kHz: a recusa
  está certa.
- **Escolha:** 30 pedidos testados. Além de fogueira, trem e passos, também erram: "água servindo" → polo aquático,
  "xícara na mesa" → porta-copos de carro, "chuva na janela" → granizo, "moto" → buzina, "carro passando" → ventilador do
  painel, "explosão" → fogos de artifício.

## O que entra

### 1. Volume dos sons agudos (`acervo.py`)
- `_energia_audio` mede a 22.050 Hz, em janelas de 10 ms. A escala (−40 dB → 0, −8 dB → 1) e o corte de −60 dB não mudam.
- `trilha.medir_ritmo` continua a 4 kHz: serve para o BPM, e a energia das trilhas não mudou no teste.
- `acervo atualizar --medir-de-novo` mede de novo todos os áudios do acervo:
  - troca só `energia` e `loop` nas medidas, e as etiquetas `energia-*` e `loop` (a de `loop` fica se estiver no nome);
  - **respeita correção feita à mão no painel** (K48): se a etiqueta não bate com a medida antiga, ela fica (hoje são 0);
  - arquivo que falhar ou ficar abaixo do corte continua como está e aparece no aviso; nada é apagado;
  - mostra quantos mudaram. Rodar duas vezes dá o mesmo resultado.
- Depois, reimportar `dados/sonniss`: o que já está no acervo não duplica, e entram os 3 recuperados.

### 2. Escolha dos sons (`sonoplastia.escolher_sons`)
a. **Título antes da pasta.** O núcleo do pedido precisa estar no título do arquivo. Palavra que só veio da pasta
   ("Trains, Trucks & Cars") desempata, mas não basta. Exceção: itens do `acervo abastecer`, cujas etiquetas são o próprio
   pedido.
b. **Primeira tradução antes da genérica:** em `fogueira = ["campfire", "fire"]`, campfire vence fire.
c. **`[estranhos]` em `config/sons.toml`** (monster, growl, creature, roar, magic, laser, whoosh, swoosh…): som com uma
   dessas palavras sai, a não ser que o pedido seja por ela.
d. **Som de ação com mais de 10 s** perde para um curto.
e. **Melhor sem som do que com o som errado:** sem candidato bom, o pedido vai para `faltando`.
f. **`acervo testar-sons "fogueira" "trem passando"`** mostra a escolha de cada pedido, a duração e o que faltou, sem
   produzir vídeo. Aceita `--json`.

### 3. Acréscimos aprovados (o protótipo mostrou que as regras a–e não bastam)
g. **`[so_acao]`** (passos, porta, xícara, papel, teclado, clique…): nunca usam um som de fundo. Sem isso, "passos na
   madeira" continua pegando a estação de metrô, porque "Footsteps" está no título dela.
h. **`[confusoes]`**, por palavra: água não é "polo", xícara não é "holder", chuva não é "hail", explosão não é
   "fireworks", vento não é "music box".
i. **Verbos traduzidos** (passando, abrindo, fechando, batendo, quebrando, virando, latindo, servindo…), lista `[verbos]`.
   Pedido com verbo só aceita som de fundo se o verbo também estiver no título. Sem isso, "água servindo" vira um lago.

## Resultado esperado no acervo de hoje
| Pedido | Hoje | Com o K69 |
|---|---|---|
| fogueira | whoosh com monstro | fogueira de verdade (Campfire) |
| trem passando | caminhão | trem elétrico passando |
| passos na madeira | estação de metrô | faltando |
| chuva na janela | granizo | chuva forte na janela |
| água servindo | polo aquático | faltando |
| xícara na mesa | porta-copos de carro | faltando |
| carro passando | ventilador do painel | carros passando |
| moto · explosão | buzina · fogos | faltando |
| multidão, sinos, geladeira, barco, ondas, relógio | certo | continua certo |

Tabela confirmada no acervo real com o código pronto, com mais de 40 pedidos.

### Achados durante a implementação
- **Defeito antigo:** `chaves()` dependia da ordem de um conjunto, que muda a cada execução. "sinos" às vezes achava a
  tradução de "sino" e às vezes não, com o mesmo acervo. Corrigido, com teste em várias sementes.
- No padrão UCS (`código_som_autor_coleção`), só o trecho do som conta como título: "…_City Rain" era um som de vento.
- Pedido que começa por verbo ("batendo na porta") precisa também da coisa ("porta") no título.
- "batida" conta como verbo ("batida na porta"), e o plural também vale.
- Empate: vence o som com mais traduções do pedido no título, antes da duração (só a duração trocava "avião" por rua).
- `--medir-de-novo` conserta item com duas etiquetas de energia e mantém o `loop` que veio da pasta.
- `[estranhos]` inclui robô e desenho animado: "motor" pegava um robô e "pássaros", uma flauta de cartoon.

**Efeito colateral:** mais pedidos ficam sem som. `acervo faltando` lista o que falta, e `acervo abastecer` pode buscar
grátis no Openverse (CC0 e CC BY).

## Fora deste cartão
Buscar os sons que faltarem, escolher por IA, e mudar os efeitos dos cortes ou as trilhas.

## Aceite
1. Testes de cada ponto (1, a–i) com nomes reais do acervo. Os testes de volume usam um tom agudo gerado pelo FFmpeg
   (6 kHz), que hoje é recusado; o silêncio de verdade continua recusado.
2. Um agente diferente confere o código e repete os 30 pedidos no acervo real, só leitura.
3. Suíte completa; só então commit `feat(K69): …` e push.
4. No PC, com cópia do banco antes: `acervo atualizar --medir-de-novo`, reimportação do Sonniss e `acervo testar-sons`.
