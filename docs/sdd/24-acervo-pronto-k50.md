# 24 — Spec: acervo pronto para o K50 (K65, K66, K67)

**Status:** aprovada pelo Diego em 22/12/2026 ("Eu aprovo todos"), depois da revisão independente do K44, K48 e K49.
**Depende de:** K47 (acervo medido), K48 (busca para agentes), K49 (sonoplastia).

## Objetivo
Antes de o Diego baixar o resto dos sons (K50), fazer com que **tudo o que entra no acervo seja achado e usado**:
nos cortes, na sonoplastia, na trilha, no painel e pelos agentes. Também diminuir o que ele precisa baixar à mão,
com fontes que podem ser automatizadas sem quebrar licença nem termos de uso.

## K65 — correções, melhorias e fontes automáticas (custo US$ 0, nada instalado)

### Correções
1. **Efeitos dos cortes pelo tipo do som, e não pelo nome exato.** Hoje só 7 nomes fixos (`whoosh`, `pop`…) tocam.
   Passa a valer a família do som pelas palavras do nome: `whoosh-6316.mp3` é da família "whoosh". Cada clima tem
   uma ordem de famílias, e o Studio gira entre todos os sons da família para não repetir. Só entram sons de até 3 s.
2. **`importar-sons` vira atalho de `importar-acervo --tipo efeito`**, com medidas e licença anotada.
   **`acervo atualizar`** mede e etiqueta o que já estava na biblioteca antes do acervo (os 17 efeitos da skill
   media-use e as trilhas baixadas), sem baixar nada.
3. **Trilha baixada pelo Openverse entra no acervo** com `tipo-trilha`, clima, energia e medidas.
4. **Escolha da trilha do acervo pelas medidas**: clima, energia perto da esperada e duração. Trilha com indício de
   voz não entra. Entre as que servem, o tema decide qual (cada tema tem a sua, e a retomada fica com a mesma).
5. **Refazer a trilha nunca volta a uma já recusada**: entram todas as trilhas guardadas em `antigos/`.
6. **`buscar_midia` com `loop: false`** tira os loops, igual ao `acervo buscar`.

### Melhorias
- **`importar-acervo <pasta> --tipo auto`**: o tipo vem da subpasta (`trilhas/`, `efeitos/`, `sonoplastia/`,
  `ambiente/`, `imagens/`, `videos/`). Basta um comando para a pasta `dados/acervo-entrada/` inteira.
- **Busca em português**: `acervo buscar --palavra chuva` e `buscar_midia` também acham `rain.mp3` pela tabela
  `config/sons.toml`.
- **`acervo faltando`**: lista o que os roteiros pediram e o acervo não tinha (`sons_faltando` dos relatórios em
  `saidas/`), os climas sem trilha e quantos itens há de cada tipo.

### Fontes automáticas
- **Sons gerados pelo FFmpeg (`gerar-sons`)**: whoosh, pop, tique, impacto, riser, brilho, sino, e ambientes de
  chuva, vento e sala. É produção própria (licença `proprio`), feita no PC, grátis, e já entra no acervo.
- **Openverse sem o Jamendo (`acervo abastecer`)**: busca efeitos, sonoplastias e ambientes CC0 ou CC BY (com autor)
  no Openverse, só das fontes Freesound e Wikimedia, baixa por `rede.baixar()` e importa com a licença de cada arquivo.
  É limitado a poucos itens por termo e por vez.
  - **Jamendo fora**: a API do Jamendo só é grátis para uso não comercial. As trilhas do Openverse deixam de vir dele,
    o domínio sai da lista de downloads, e as trilhas do Jamendo que já estão na biblioteca não são mais escolhidas
    nem etiquetadas (ficam guardadas, nada é apagado).
  - **Freesound pelo Openverse conta como Openverse** (D22): o arquivo vem com licença CC0 ou CC BY, sem usar a API
    do Freesound.

### Documentação
`docs/acervo.md` ganha o guia do K50 (pastas, um comando, nomes, licença). Também atualizar `docs/montagem.md`,
`docs/teste-real.md`, o README, o KANBAN e a decisão D29.

### Aceite
- Um `whoosh-6316.mp3` importado toca nos cortes.
- Os 17 efeitos antigos aparecem no `acervo buscar` depois do `acervo atualizar`.
- `importar-acervo dados/acervo-entrada --tipo auto` importa cada subpasta com o tipo certo.
- Duas trilhas do mesmo clima são escolhidas por temas diferentes.
- O refazer não volta à trilha recusada.
- `gerar-sons` cria e importa os sons.
- `acervo abastecer` (testado com provedor falso) só aceita CC0 ou CC BY com autor, sem Jamendo.
- A suíte inteira passa sem rede.

## K66 — sons por IA no PC (Stable Audio Open Small)
- **Modelo:** efeitos e ambientes de até 11 s, 44,1 kHz, estéreo, prompt em inglês. Pesos de cerca de 1,7 GB.
- **Licença:** Stability AI Community License. Permite uso comercial para receita anual abaixo de US$ 1 milhão,
  e o áudio gerado é do usuário. Exige:
  - **registro do Diego na Stability** para uso comercial;
  - **aceitar os termos no Hugging Face**, porque o repositório é fechado;
  - não usar os sons para treinar outro modelo.
  - Ao distribuir um produto que use o modelo (vender o Studio), também é preciso mostrar "Powered by Stability AI".
- **Como roda:** em **processo separado**, como o Kokoro (`ferramentas/`), com PyTorch e `stable-audio-tools` num
  ambiente próprio. Nada no núcleo.
- **Antes de instalar:** dizer ao Diego o que será instalado, o tamanho e onde, e esperar o ok.

## K67 — pacote Sonniss GDC
- **Licença lida em 22/12/2026** (versão 2.0, em vigor desde 27/08/2026, para downloads feitos a partir dessa data):
  - **permite** uso comercial ilimitado, vídeos monetizados no YouTube e no TikTok e sincronia com vídeo, sem crédito
    obrigatório;
  - **proíbe** redistribuir os sons como sons, editados ou não (inclusive como pacote ou biblioteca), vendê-los
    avulsos, dizer-se autor das gravações e usá-los para treinar IA.
- **Consequência:** os arquivos ficam só no acervo local (`dados/`, fora do Git) e nunca vão para outro repositório
  como sons soltos. O `acervo usar` copia para projetos do próprio Diego, o que a licença permite (uso na própria
  equipe).
- **Pacote 2026:** 5 ZIPs, mais de 7,47 GB e mais de 347 arquivos WAV, em `gdc.sonniss.com`, com download direto e
  sem login.
- **Download:** o Diego aprovou em 22/12. Os Termos de Serviço do site (versão 2.0, 06/09/2026) proíbem pegar o
  catálogo "por meios automatizados, incluindo scripts", então **o Diego baixa os 5 ZIPs à mão** (mesma regra da
  Pixabay), em `dados/sonniss/`.
- **Importação (`importar-acervo <pasta ou ZIP> --tipo som --licenca sonniss`):** lê os ZIPs sem descompactar no
  disco (cada som passa por um arquivo temporário), recusa caminho inseguro dentro do ZIP e membro maior que 500 MB,
  e decide o tipo pelo nome do arquivo e pela duração (`acervo.tipo_do_som`); a pasta, quase sempre o nome da
  editora ("BOOM Library"), só tira música e confirma som de fundo, e só acima de 10 s. Palavras de fundo revistas com o pacote real em 26/12
  ("walla", sinos, fogueira, trens…). ZIP ou membro ilegível vira
  aviso e não para a importação. Licença nova **`sonniss`**: comercial, sem
  crédito obrigatório.
- **Aceite:** um ZIP com whoosh, ambiente de cidade, porta e música vira efeito, ambiente e sonoplastia, e a música
  fica de fora; importar de novo não duplica; a licença fica anotada em `licencas/`.
