# 25 — Spec: acertos de licença, busca e limites do acervo (K68)

**Status:** aprovada pelo Diego em 26/12/2026 ("Aprovo o cartão"). **Origem:** pontos em aberto da
[verificação do K65 e do K67](verificacao-K65-K67.md). **Depende de:** K65, K67. Custo US$ 0, nada para instalar.

## O que entra

### 1. Aviso da licença do Sonniss
A licença proíbe redistribuir os sons como sons e usá-los para treinar IA. O Studio passa a dizer isso onde o som sai
do acervo:
- `LICENCAS["sonniss"]["restricao"]` guarda o texto. Licença nova com restrição só precisa desse campo.
- `acervo buscar`, `--json`, MCP `buscar_midia` e `GET /v1/midia` trazem `restricao` (vazio nas outras licenças).
- `acervo usar` mostra o aviso, anota a restrição em `creditos.txt` e põe o arquivo no `.gitignore` da pasta de
  destino. Sem isso, um som copiado para `motion/remotion/public/` iria para o GitHub.
- A pasta do CapCut traz o aviso no `LEIA-ME.txt` e em `linha_do_tempo.json` (`avisos`) quando algum som do vídeo tem
  restrição: as faixas soltas de `02_audio/` não devem ser compartilhadas. Vale também para a
  música do acervo passada em `--trilha`.

### 2. Gemini
`docs/acervo.md` explica quais comandos enviam o vídeo, com o áudio, para o Gemini. Nada muda no código.

### 3. Busca com frases
- "som de chuva" acha o mesmo que "chuva": as palavras como "som", "de" e "efeito" não contam. As outras vazias de
  `config/sons.toml` ("forte", "leve") só desempatam: "vento forte" traz os ventos, com o forte primeiro. Se só
  houver palavras vazias ("som ambiente"), elas valem. "sem" continua valendo.
- `acervo abastecer` traduz a frase palavra por palavra ("chuva na janela" → "rain window"), sem repetir a busca.

### 4. Limites dos pacotes ZIP
Por importação: 20 GB descompactados e 20.000 sons. Passou disso, para com um aviso e fica com o que já entrou. Membro
com mais de 10 MB e compressão acima de 100:1 é recusado (ZIP malicioso).

### 5. Trilha pelo tema
Sem título nem tema no roteiro, a escolha usa a narração das duas primeiras cenas (`narracao`; antes lia um campo que
não existe).

## Licença conferida no pacote
O Diego baixou os 5 ZIPs do GDC 2026 em 26/12/2026 (347 WAV). O `License - GDC Game Audio.pdf` é igual nos cinco:
uso comercial em projetos ilimitados, sem crédito; proíbe vender os sons como vieram, dizer que são de sua autoria e
usá-los para treinar IA. O Studio trata "não vender como vieram" como não redistribuir, que é mais cauteloso.

## Aceite
Testes para cada ponto; verificação por outro agente; suíte completa.
