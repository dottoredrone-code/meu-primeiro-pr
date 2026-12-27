# Verificação independente — K65 e K67 (23/12/2026, sessão na nuvem)

Commits conferidos: 93b1db1 + ea09f65 (K65) e 3a9733a (K67). Suíte completa: 737 testes OK (3 pulados).
Nada bloqueia. Pontos para a sessão do PC corrigir (do mais importante ao menor):

**Situação em 26/12/2026 (PC):** resolvidos no K67 os pontos 1, 6, 8 e 10. Resolvidos no K68 (spec 25): 2, 3, 4, 5, 7 e 9.
O `License.pdf` do pacote foi conferido em 26/12 (spec 25). Nada em aberto.

## Médios
1. **Nome da pasta decide a família do som.** `acervo.py`, `importar_sons_soltos` (~790): as palavras das pastas
   entram em `tipo_do_som` e nas etiquetas, e `efeitos._familias` usa essas etiquetas. Ex.: no ZIP,
   `BOOM Library - Cinematic/door_open_01.wav` (1 s) virou efeito da família "impacto" e tocou nos cortes tensos.
   Corrigir: família e tipo pelo nome do arquivo; palavras da pasta só como etiqueta de busca.
2. **Busca com várias palavras falha.** `acervo.py`, `_grupos_de_palavras` (~302) + `all(...)` em `buscar` (~337):
   "chuva" acha, "som de chuva" não acha nada ("som" e "de" viram exigência). Corrigir: tirar palavras vazias
   (`carregar_termos()["vazias"]`) e "som", "sons", "efeito". Também `abastecer` (~628) manda a frase inteira sem
   traduzir para o Openverse.
3. **"Não redistribuir" da Sonniss é só texto.** `acervo.py`, `usar` (~455) copia o WAV original para fora de
   `dados/` e o crédito diz só "crédito opcional". Corrigir: `"redistribuir": False` em `LICENCAS["sonniss"]`; o
   `usar` recusa ou escreve "não redistribuir / não usar para treinar IA"; mostrar isso no `resumo()` e na busca
   para agentes.

## Baixos
4. Pasta do CapCut: `02_audio/efeitos.wav` e `sons.wav` têm os sons isolados. Com som da Sonniss, avisar no
   LEIA-ME para não compartilhar essas faixas (e lembrar que enviar ao CapCut web põe a faixa na nuvem dele).
5. `avaliar-video` e `benchmark` enviam o áudio do vídeo final ao Gemini; o plano grátis pode usar o que recebe.
   Documentar em `docs/acervo.md` ou avisar quando o vídeo tem som da Sonniss.
6. `tipo_do_som` (~707): `startswith("amb")` pega "ambush", "amber". Limitar a `AMB[A-Z]` no nome original.
7. ZIP: falta limite do total descompactado, do número de arquivos e da taxa de compressão (sugestão: 20 GB,
   20.000 arquivos, aviso acima de 100:1).
8. Reimportar o mesmo som de outro caminho, com tipo diferente, pode dar duas etiquetas `tipo-*`.
9. `trilha.trilhas_do_acervo` (~168) lê `fala`/`texto`; o roteiro usa `narracao`.
10. `_sons_de` (~736): membro com caminho absoluto aparece sem o nome do pacote na mensagem.

## Licença da Sonniss
Não deu para ler a licença oficial da nuvem (o site pede confirmação de pessoa). Fontes secundárias confirmam:
uso comercial, sem crédito obrigatório, proibido treinar IA; nenhuma fala claramente sobre faixas isoladas.
Conferir no `License.pdf` que vem dentro do ZIP do pacote, no PC, e registrar a data e o ano do pacote.

## O que está certo
Licenças NC/ND/SA e AGPL recusadas; Openverse só CC0/CC BY com autor; Jamendo fora; sons do FFmpeg com licença
própria; créditos CC BY chegam a `creditos.txt`, `post.txt` e LEIA-ME; ZIP sem extração por nome (sem travessia
de pasta), com membros corrompidos virando aviso; reimportação sem duplicar; rodízio de efeitos; trilha recusada
não volta; mensagens em pt-BR.
