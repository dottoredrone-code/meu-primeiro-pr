# 23 — Spec: busca no acervo para os agentes (K48)

**Status:** aprovada pelo Diego em 22/12/2026; implementada (K48). **Depende de:** K47 (acervo medido), spec 16 §3.

## Objetivo
Os agentes de animação (Remotion, HyperFrames), o Hermes e o Ops passam a achar e **usar** mídia do acervo local com
a licença certa. Hoje já existe `acervo buscar --json`. Faltam três coisas: copiar o arquivo com o crédito, buscar
pelo MCP e filtrar e corrigir no painel. Tudo é grátis e offline.

## O que entra

### 1. `acervo usar` (linha de comando)
```
python -m torralles_studio acervo usar <hash> --para motion/remotion/public/sons
```
- Aceita o hash inteiro ou os 12 primeiros caracteres. Se mais de um item combinar, recusa e lista os itens.
- Copia o arquivo para a pasta (cria a pasta se faltar) com um nome legível, como `chuva-na-janela.mp3`.
  - Nunca sobrescreve: se já houver um arquivo com o mesmo nome e conteúdo diferente, vira `chuva-na-janela_2.mp3`.
  - Se o mesmo arquivo já estiver lá, não copia de novo.
- Acrescenta uma linha em `<pasta>/creditos.txt`, com título, autor, licença, fonte, link e se o crédito é
  obrigatório. A mesma linha nunca se repete.
- Recusa os casos inseguros:
  - um item sem licença aceita;
  - uma pasta de destino dentro do próprio acervo (`dados/`);
  - uma pasta de destino que seja um arquivo.
- `--json` devolve o caminho copiado e a linha de crédito, para os agentes.

### 2. MCP e HTTP
- Ferramenta MCP nova **`buscar_midia`**, no `servidor.py`. Usa os mesmos filtros do `acervo buscar` (tipo, clima,
  energia, duração, orientação, palavras, loop e limite até 50) e devolve a mesma lista de `acervo buscar --json`.
- Rota HTTP **`GET /v1/midia?tipo=trilha&clima=calmo…`**, com a mesma proteção das outras rotas: só local, ou com
  o token.
- Só leitura: o MCP e o HTTP não copiam nem mudam nada. Para copiar, o agente usa o `acervo usar`.

### 3. Painel, aba Biblioteca
- Filtros novos: tipo do acervo (trilha, efeito, sonoplastia, ambiente, imagem, vídeo), clima, energia e duração.
  A busca por texto continua.
- Cada cartão mostra clima, energia, duração e BPM.
- **Corrigir clima e energia:** um seletor em cada cartão troca a etiqueta `clima-…` ou `energia-…` desse item.
  As medidas do arquivo não mudam.
- A correção usa uma rota POST com as mesmas proteções do painel (origem, cookie e token). Os valores aceitos vêm
  de uma lista fechada.

### 4. Documentação
- `docs/acervo.md`, novo: como buscar, usar e creditar. Traz um exemplo com o projeto Remotion de teste.

## O que NÃO muda
- Nada é baixado nem gerado por IA. Só o que já está no acervo.
- O MCP não ganha ferramentas para copiar arquivos.

## Testes
- Testes automáticos:
  - `usar`: cópia, nome legível, não sobrescrever, não duplicar o crédito, hash curto ambíguo, pasta proibida e
    `--json`.
  - MCP: `buscar_midia` aparece em `tools/list`, filtros e erro de filtro inválido.
  - HTTP `/v1/midia`: resposta e proteção.
  - Painel: filtros e correção de clima e energia, com valor inválido recusado e proteção de origem.
- **Aceite real** (spec 16): um agente monta o teste do Remotion com uma trilha e um efeito do acervo, e o
  `creditos.txt` sai certo. Depende de haver sons no acervo (K50): você baixa alguns à mão, e eu monto o teste.
