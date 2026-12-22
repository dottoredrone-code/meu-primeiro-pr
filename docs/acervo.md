# Acervo de mídia: buscar, usar e creditar (K47, K48)

O acervo guarda trilhas, efeitos, sons de ação, sons de fundo, imagens e vídeos com a licença conferida (D2, D18).
Tudo é local e grátis. Nada é baixado sozinho: os arquivos você baixa à mão e importa.

## Pôr no acervo
```
python -m torralles_studio importar-acervo <pasta> --tipo trilha --licenca pixabay --fonte Pixabay
```
Tipos: `trilha`, `efeito`, `sonoplastia` (som de ação), `ambiente` (som de fundo), `imagem` e `video`. Cada arquivo
é medido (duração, energia, BPM, loop, orientação) e etiquetado pelo nome e pela pasta.

## Buscar
```
python -m torralles_studio acervo buscar --tipo trilha --clima calmo --duracao 30 --json
```
Filtros:
- `--tipo`, `--clima`, `--energia` (`baixa`, `media`, `alta`), `--duracao` (segundos), `--orientacao`;
- `--palavra`, que pode repetir;
- `--loop` e `--limite`.

Com `--json`, cada item vem com `hash`, `arquivo`, `medidas`, `licenca`, `fonte`, `autor` e `link`.

## Usar num projeto (Remotion, HyperFrames, CapCut…)
```
python -m torralles_studio acervo usar <hash> --para motion/remotion/public/sons
```
- **Hash:** aceita o hash inteiro ou os 12 primeiros caracteres.
- **Nome:** o arquivo é copiado com um nome legível (`chuva-na-janela.mp3`). Nunca sobrescreve outro arquivo: se o
  nome já existir com outro conteúdo, vira `chuva-na-janela_2.mp3`.
- **Crédito:** a pasta ganha uma linha em `creditos.txt`, com título, autor, licença, fonte, link e se o crédito é
  obrigatório. A mesma linha nunca se repete. Leve essa linha para a descrição do vídeo quando ela disser
  "crédito obrigatório" (CC BY).
- **Recusas:** item sem licença aceita e pasta de destino dentro de `dados/`.
- **Agentes:** `--json` devolve o caminho copiado e a linha de crédito.

## Para o Hermes e o Ops
- **MCP:** a ferramenta `buscar_midia` usa os mesmos filtros (`tipo`, `clima`, `energia`, `duracao`, `orientacao`,
  `palavras`, `loop` e `limite`, até 50) e devolve a mesma lista do `--json`.
- **HTTP:** `GET /v1/midia?tipo=trilha&clima=calmo&duracao=30`. `palavra` pode repetir. A rota tem a mesma proteção
  das outras: só local, ou com o token.

As duas só leem o acervo. Para copiar um item com o crédito, use o `acervo usar`.

## No painel
A aba **Biblioteca** filtra por tipo do acervo, clima, energia e duração, e mostra as medidas de cada item. Em
"Corrigir clima ou energia" você troca a etiqueta de um item. As medidas do arquivo não mudam.
