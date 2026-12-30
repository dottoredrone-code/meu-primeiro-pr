# Acervo de mídia: pôr, buscar, usar e creditar (K47, K48, K65)

O acervo guarda trilhas, efeitos, sons de ação, sons de fundo, imagens e vídeos com a licença conferida (D2, D18).
Tudo é local e grátis. As trilhas você baixa à mão (a Pixabay proíbe robôs). Efeitos, sons de ação e de fundo
também podem vir do próprio Studio (`gerar-sons`) ou do Openverse (`acervo abastecer`).

## Pôr no acervo
```
python -m torralles_studio importar-acervo <pasta> --tipo trilha --licenca pixabay --fonte Pixabay
```
Tipos: `trilha`, `efeito`, `sonoplastia` (som de ação), `ambiente` (som de fundo), `imagem`, `video` e `auto`.
Cada arquivo é medido (duração, energia, BPM, loop, orientação) e etiquetado pelo nome e pela pasta.
O `importar-sons` antigo agora é um atalho de `--tipo efeito`.

### Guia do K50: a pasta `dados/acervo-entrada`
```
dados/acervo-entrada/
  trilhas/calmo/  trilhas/alegre/  trilhas/epico/  trilhas/tenso/
  trilhas/inspirador/  trilhas/curioso/  trilhas/reflexivo/
  efeitos/        (sons curtos de corte: whoosh, pop, impacto…, até 3 s)
  sonoplastia/    (sons de ação: passos, porta, xícara…)
  ambiente/       (sons de fundo que dão loop: chuva, cidade, cafeteria…)
```
1. Salve cada arquivo da Pixabay na pasta certa, **com o nome original** (ele diz o que é o som, por exemplo
   `whoosh-6316.mp3`). O clima da trilha vem da pasta.
2. Rode **um comando só** para tudo:
   ```
   python -m torralles_studio importar-acervo dados/acervo-entrada --tipo auto --licenca pixabay --fonte Pixabay --link https://pixabay.com/service/license-summary/
   ```
   O tipo vem da subpasta. Um arquivo solto na raiz ou numa pasta de outro nome não entra e aparece no aviso.
   Importar de novo não duplica nada.
3. Veja o que ainda falta:
   ```
   python -m torralles_studio acervo faltando
   ```
   Mostra quantos itens há de cada tipo, os climas sem trilha e os sons que os roteiros pediram e não havia.

### Sem baixar à mão
- **`gerar-sons`**: faz 13 sons com o FFmpeg no seu PC: whoosh, pop, tique, impacto, riser, brilho, sino, relógio,
  coração, chuva, vento e "sala" (silêncio de ambiente). São produção própria (licença `proprio`) e já entram no
  acervo. A qualidade é simples; prefira os da Pixabay quando houver.
- **`acervo abastecer --tipo ambiente --palavra chuva --palavra vento`**: busca no Openverse sons CC0 ou CC BY (com
  autor) das fontes Freesound e Wikimedia, até 5 por palavra (padrão 2) e 30 por vez. Cada um guarda a licença, o
  autor e o link. O Jamendo fica de fora (D29). Serve para `efeito`, `sonoplastia` e `ambiente`; trilhas, só à mão.
- **`acervo atualizar`**: mede e etiqueta o que entrou antes do acervo (sons do `importar-sons` antigo e trilhas
  baixadas pelo `produzir`). Não baixa nada. As trilhas do Jamendo ficam guardadas, mas sem uso (D29).
  Com **`--medir-de-novo`**, mede outra vez a energia e o loop de todos os áudios (K69). A energia que você corrigiu no
  painel fica como está.

### Pacote Sonniss GDC (K67)
Licença lida em 22/12/2026: uso comercial (inclusive vídeos monetizados), sem crédito obrigatório. **Proíbe**
redistribuir os sons como sons (soltos, em pacote ou biblioteca), vendê-los avulsos e usá-los para treinar IA. Por
isso os arquivos ficam só em `dados/` (fora do Git) e o `acervo usar` só copia para projetos seus.
1. **Baixe à mão** (os Termos do site proíbem baixar o catálogo por scripts): os 5 ZIPs de
   `https://gdc.sonniss.com/` (cerca de 7,5 GB no total), salvos em `dados/sonniss/`.
2. Importe direto dos ZIPs, sem descompactar:
   ```
   python -m torralles_studio importar-acervo dados/sonniss --tipo som --licenca sonniss --fonte "Sonniss GDC 2026" --link https://sonniss.com/gdc-bundle-license/
   ```
   `--tipo som` decide cada arquivo pelo nome e pela duração: até 3 s com nome de efeito (whoosh, impacto…) vira
   efeito; som de fundo pelo nome (ambience, city, rain…) com 8 s ou mais vira ambiente; até 10 s vira
   sonoplastia. O nome da pasta (quase sempre a editora) não faz de um som um efeito. Som que já estava no acervo
   mantém o tipo, o clima e a energia que tinha. Som longo só entra com nome
   de som de fundo (chuva, multidão, sinos, fogueira, trem, relógio…), até 15 minutos. Sangue e monstros nunca viram
   efeito de corte. O resto (música, sons longos sem nome de fundo) fica de fora e aparece no aviso; com mais de 5 avisos, a lista completa vai para
   `importacao-avisos.txt`, na pasta da biblioteca. `--clima` não vale aqui: o clima vem do nome. Leva alguns
   minutos: cada som é medido pelo FFmpeg. Importar de novo não duplica nada.
3. Depois de importar, os ZIPs podem ir para o arquivo morto, se quiser liberar espaço (o acervo guarda a cópia).

Limites de uma importação por ZIP (K68): 20 GB descompactados e 20.000 sons. Passou disso, ela para com um aviso e
fica com o que já entrou: importe os outros ZIPs separados.

### Sons com restrição e o Gemini (K68)
- **Onde o aviso aparece:** na busca (`restricao` no `--json`, no MCP e no HTTP), no `acervo usar` e no `LEIA-ME.txt`
  da pasta do CapCut. O vídeo pronto pode ser publicado; os sons soltos, não.
- **O que envia o som do vídeo ao Gemini:** `avaliar-video`, `benchmark avaliar`, `analisar-referencia` com arquivo
  do PC e `assistir` quando o Whisper local falta, falha ou não é o primeiro em `TRANSCRICAO_ORDEM` (com
  `--sem-transcricao`, o `assistir` não envia nada). No plano grátis, o Google pode usar o que recebe para melhorar os produtos dele. Como a licença do Sonniss proíbe
  treinar IA, prefira o plano pago do Gemini para avaliar vídeos com esses sons, ou avalie antes de pôr os sons
  (`produzir --sem-efeitos --sem-sonoplastia`).

## Buscar
```
python -m torralles_studio acervo buscar --tipo trilha --clima calmo --duracao 30 --json
```
Filtros:
- `--tipo`, `--clima`, `--energia` (`baixa`, `media`, `alta`), `--duracao` (segundos), `--orientacao`;
- `--palavra`, que pode repetir; em português também acha o nome em inglês (`chuva` acha `rain.mp3`, pela
  tabela `config/sons.toml`);
- `--loop` e `--limite`. No MCP, `loop: false` tira os loops.

Com `--json`, cada item vem com `hash`, `arquivo`, `medidas`, `licenca`, `restricao`, `fonte`, `autor` e `link`.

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
- **Sons com restrição (Sonniss):** o arquivo copiado entra no `.gitignore` da pasta, para não ir ao GitHub, e o
  `creditos.txt` anota o que a licença proíbe.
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

## Onde cada som é usado
- **Trilha:** o `produzir` escolhe pelo clima, a energia e a duração. Entre as trilhas que servem, cada tema fica
  com uma (temas diferentes não repetem a mesma música, e a retomada mantém a sua). Trilha com indício de voz não
  entra, e o "Refazer" do painel nunca volta a uma trilha já recusada.
- **Efeitos dos cortes:** pela família do som no nome (whoosh, impacto, pop, brilho, sino, glitch) e pelo clima da
  cena que entra, girando entre os sons da família.
- **Sonoplastia e ambiente:** pelos sons que o roteiro pede (K49). O som pedido precisa estar no nome do arquivo; se só
  houver um som duvidoso, a cena fica sem ele e o pedido aparece no `acervo faltando` (K69). Para ver a escolha sem
  produzir o vídeo:
  ```
  python -m torralles_studio acervo testar-sons "fogueira" "trem passando" "passos na madeira"
  ```
  Escolheu errado? Ajuste `config/sons.toml`: `[termos]` traduz, `[estranhos]` e `[confusoes]` barram, `[so_acao]`
  nunca usa som de fundo e `[verbos]` são as ações.
