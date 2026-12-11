# 22 — Spec: sonoplastia e som de ambiente no `produzir` (K49)

**Status:** aprovada pelo Diego em 11/12/2026; implementada (K49). **Depende de:** K47 (acervo medido), spec 16.

## Objetivo
O roteiro já pede até 3 "sons" por cena, por exemplo "passos na madeira" ou "chuva na janela". Hoje esses sons são
ignorados. Com o K49, o `produzir` acha cada som no acervo local e põe no vídeo: **sonoplastia** (som curto de uma
ação) no tempo certo da cena, e **ambiente** (fundo contínuo) embaixo da cena inteira. Tudo é grátis, offline e com
licença conferida (D18, D22).

## Como funciona

### 1. Achar o som no acervo (`sonoplastia.py`, novo)
- Os sons do roteiro estão em português e os nomes dos arquivos da Pixabay, em geral, em inglês. Por isso a
  tradução fica em **`config/sons.toml`**, como dado e não como código. Exemplo:
  `passos = ["footsteps", "steps", "passos"]`, `chuva = ["rain", "chuva"]`, `xicara = ["cup", "mug", "xicara"]`.
  Começa com cerca de 60 termos comuns, e você pode acrescentar outros.
- Cada som do roteiro vira palavras, sem acento e sem palavras vazias ("na", "de"). Depois a busca é feita no acervo
  (`acervo.buscar`) nos tipos `sonoplastia` e `ambiente`. Vence o item com mais palavras em comum. Empate: a
  duração mais adequada.
- Nenhum item combina: o som é pulado, e o relatório lista **os sons que faltaram**. Essa lista ajuda a montar o
  acervo do K50.
- O mesmo arquivo de ação não se repete em cenas seguidas, se houver outra opção; o ambiente pode continuar o mesmo.
- Empate entre um som de ação e um de fundo: vence o de fundo só se o núcleo for um som de fundo da lista
  `[ambientes]` de `config/sons.toml` ("chuva", "cafeteria"…); nos outros casos vence o de ação.
- As etiquetas técnicas do acervo (`tipo-`, `clima-`, `energia-`, `orientacao-`, `loop`) não contam na busca.
- O 2º ambiente de uma cena é descartado (um por cena) e não entra em "faltando": ele existe no acervo.

### 2. No tempo certo (`montagem.py`)
- **Sonoplastia:** se o núcleo do som ("passos" em "passos na madeira") é **falado na cena**, o som toca nesse momento, usando o
  tempo real das palavras (K41). Se a palavra não for falada, o 1º som toca 0,3 s depois do corte, e os outros se
  espalham pela cena. O som é cortado no fim da cena, com saída suave de 0,2 s.
- **Ambiente:** cobre a cena inteira, em loop se for curto, com entrada e saída suaves de 0,3 s nos cortes.
- **Volumes**, configuráveis em `[montagem]`:
  - sonoplastia **12 LU abaixo da voz** (eliminatório: 10 LU);
  - ambiente **22 LU abaixo da voz** (eliminatório: 18 LU);
  - os dois abaixam um pouco quando a voz entra, como a trilha.
- Os sons vão para uma faixa própria, `sons.wav`, misturada junto com voz, trilha e efeitos antes do volume final
  (−14 LUFS).

### 3. No `produzir`, no relatório e no CapCut
- Liga sozinho quando há biblioteca. `--sem-sonoplastia` desliga. A opção fica em `opcoes.json`, para o `refazer`
  (K44) respeitar.
- O relatório ganha `sonoplastia` (cena, som pedido, arquivo, tipo, fonte e licença) e `sons_faltando`. Os sons
  entram no `creditos.txt`.
- Se a montagem falhar com os sons, tenta de novo sem eles. É a mesma regra que já vale para trilha e efeitos.
- O `exportar-capcut` passa a incluir `02_audio/sons.wav` já no lugar e no volume, como o `efeitos.wav`.
- O prompt do roteiro passa a explicar a diferença entre som de ação e som de fundo. O esquema do roteiro não muda.

## O que NÃO muda
- Nenhum serviço pago e nenhuma API nova: só o acervo local. Custo do K49: US$ 0.
- Os efeitos dos cortes (K21) continuam como estão.
- Nada é baixado sozinho. Os arquivos da Pixabay e do Freesound você baixa à mão (K50).

## Testes
- Testes automáticos com sons gerados pelo FFmpeg num acervo de teste. Eles conferem:
  - tradução e escolha do som;
  - som falado × som sem palavra;
  - ambiente em loop;
  - volumes dentro dos limites;
  - volta sem sons quando a montagem falha;
  - `--sem-sonoplastia`;
  - créditos;
  - CapCut.
- **Aceite real:** um vídeo de teste com trilha, efeitos de corte e um som de ação no tempo certo. Ele precisa de
  alguns sons no acervo, baixados por você à mão (por exemplo 3 sonoplastias e 1 ambiente da Pixabay) e importados
  com `importar-acervo --tipo sonoplastia` e `importar-acervo --tipo ambiente`.
