# Spec 18 — Custo certo do Kling (K61) e imagem a partir de uma foto (K62)

> **K61 aprovado pelo Diego e implementado em 30/11/2026. K62 ainda é proposta.** O número 17 fica para o editor visual.
> Um cartão por vez: K61 primeiro (não depende da foto), depois K62.

## K61 — Custo certo do Kling
**Objetivo:** não pagar pelo áudio que a montagem descarta e nunca estimar menos do que o serviço cobra.

1. `FalVideo` lê `gerar_audio` do config. Com `gerar_audio = false`, envia `generate_audio: false`. Sem o campo no
   config, nada muda (Wan). É um campo só, sem mapa livre de parâmetros.
2. `fal_kling`: `gerar_audio = false` e custo de US$ 0,084/s. Durações continuam 5 e 10 s.
3. `Orcamento.estimar` usa a duração **cobrada** (`duracao_aceita`) quando o provedor tem `duracoes`: fala de 4,3 s
   conta 5 s; de 6 s, conta 10 s.
4. `perfis.py`: proíbe ao perfil mudar `gerar_audio`, `duracoes` e `enviar_duracao`.
5. `docs/sdd/revisao-modelos.md`: preço novo, fonte e data (KR1).

**Arquivos:** `provedores/video.py`, `seguranca.py`, `perfis.py`, `config/fallbacks.toml`, `tests/test_contratos.py`,
`tests/test_seguranca.py`, `tests/test_perfis.py`, `docs/sdd/revisao-modelos.md`, `KANBAN.md`.

**Aceite**
- [ ] Corpo do Kling com `generate_audio: false`; corpo do Wan sem campo novo.
- [ ] Estimativa: 4,3 s = US$ 0,42; 6 s = US$ 0,84; 12 s conta 10 s. Wan continua com o mínimo de 5 s.
- [ ] Perfil que tenta mudar um dos três campos é recusado.
- [ ] Testes completos e verificação por outro agente.
- [ ] No próximo clipe pago (só com ok): `ffprobe` sem faixa de áudio e cobrança conferida no painel do fal pelo Diego.

**Efeito colateral:** o config muda a chave do cache; um pedido igual, feito do zero, seria pago de novo. Clipes já
salvos na pasta do vídeo continuam valendo.

## K62 — Imagem a partir de uma foto
**Objetivo:** criar uma imagem que mostre o mesmo produto de uma foto com direito de uso. A semelhança **não é
garantida**: o Diego compara com a foto e aprova cada imagem.

Comando: `imagem-referencia <foto> "pedido" -o <saida.png> --licenca proprio|comprado --fonte "…" [--formato 9:16]
[--enviar]`

1. **Sem `--enviar`:** mostra foto, licença, provedor, custo e pedido. Sem rede e sem gasto.
2. **Um POST por comando:** roteador do próprio comando com `repeticoes = 0`, sem cache (`usar_cache=False` e
   `cache = false`) e teto igual ao custo de uma imagem, sem opção de aumentar. Exige `custo_usd` finito e de no mínimo 0,04.
   Se o POST der certo e o download falhar, **não refaz o POST**: grava a URL no registro e tenta só o download,
   até 2 vezes. Se ainda falhar, o estado é `pago_sem_arquivo` e `imagem-referencia --baixar <registro>` tenta só o
   download depois, sem POST e só em domínio permitido.
3. **Sem reserva:** a tarefa é `editar_imagem` (modalidade da spec 14) e o comando exige a cadeia exata
   `["fal_kontext"]`, mesmo com `--config`, e confere a classe, o modelo `fal-ai/flux-pro/kontext` e
   `licenca = "comercial"` **presente**, com `licenca_conferida` e `termos` preenchidos. O comando tem ramo próprio no `__main__.py`, antes do `else` final.
4. **Licença da foto (D18):** depois de normalizar, aceita só `proprio` e `comprado`. Fonte vazia é recusada.
5. **Licença do modelo (D24):** `fal_kontext` nasce com `familia = "black-forest-labs"`, `licenca = "a_conferir"` e
   `termos`. Enquanto estiver assim, o `--enviar` é bloqueado. Só muda depois de ler os termos, **antes do envio**.
6. **Foto:** JPEG ou PNG pela assinatura, até 10 MB; avisa abaixo de 1.000 pontos no menor lado. O FFmpeg aplica a
   rotação e grava um PNG novo, sem EXIF, XMP, IPTC nem textos; sem FFmpeg ou se falhar, recusa. Só o PNG limpo vai
   ao fal.ai; se ele passar de 10 MB, recusa antes do POST. O parâmetro do provedor se chama `imagem` e o MIME vem da assinatura.
7. **Formatos:** 9:16, 16:9 e 1:1, validados antes. Pede `output_format = "png"`; resultado que não for PNG é recusado
   com aviso, mantendo o registro.
8. **Registro** `<saida>.json`, gravado **antes** do POST como `pendente` com o custo, e atualizado para `ok`, `pago_sem_arquivo` ou
   `falhou` (a falha mantém o custo, porque pode ter sido cobrada). Guarda hash da foto original e da limpa, licença,
   fonte, provedor, modelo, pedido e data. Se a imagem **ou** o registro já existir, recusa antes do envio.
9. **Fora da biblioteca:** a imagem não entra no acervo nem em outro vídeo. O uso é manual, na pasta do vídeo.
10. **Checagem do pedido (K35):** usa o molde `editar`, que já existe, com `neutro` de modalidade
    `editar_imagem` e `instrucao` = pedido. Se a checagem reprovar ou houver `cortados`, recusa antes do POST. O modo sem
    `--enviar` mostra o texto final.

**Não entra:** juiz automático (hoje ele não compara com a foto), `produzir`, painel, montagem e escolha da cena (K19).

**Arquivos:** `provedores/imagem.py`, `provedores/__init__.py`, `provedores/base.py` (se a assinatura mudar),
`cotas.py` (se faltar a modalidade), `perfis.py`, `funcoes.py`, `__main__.py`, `config/fallbacks.toml`,
`config/prompts_midia.toml`, `tests/test_imagem_referencia.py` (novo), `tests/test_contratos.py`, `CLAUDE.md`, `KANBAN.md`.
Sem dependência nova. Download só por `rede.baixar()`.

**Aceite (testes sem rede)**
- [ ] Sem `--enviar`: nenhuma chamada, nenhum arquivo de saída.
- [ ] Licença ausente, `cc0`, `cc-by`, `gerado_ia`, `uso_pessoal` ou fonte vazia: recusa.
- [ ] `a_conferir` bloqueia; cadeia diferente é recusada; custo ausente, abaixo de 0,04, `nan` ou `inf` é recusado.
- [ ] Config com classe ou modelo trocado, ou sem `licenca`, é recusado. Pedido longo ou proibido: recusa sem POST.
- [ ] `--baixar` recupera a imagem sem POST; PNG limpo acima de 10 MB é recusado.
- [ ] Erro temporário no POST: um só POST. Falha no download: um só POST e URL no registro.
- [ ] Registro `pendente` existe antes do POST e mantém o custo na falha.
- [ ] Outra foto no mesmo caminho gera pedido novo (sem cache).
- [ ] Foto com local, XMP, texto de PNG e rotação: PNG enviado sem metadados e em pé. Sem FFmpeg: recusa.
- [ ] Arquivo com assinatura falsa, acima de 10 MB, formato fora da lista ou saída existente: recusa antes do POST.
- [ ] Testes completos e verificação por outro agente.
- [ ] Teste real só com a foto e o ok do Diego: 2 imagens, e no máximo 1 nova execução de cada, com outro nome.

## Gasto da luminária (D20)
| Parcela | Máximo |
|---|---|
| Já gasto: 0,8182 no `relatorio.json`, mais 0,05 porque o Kling cobra 5 s (estimativa pediu ~4,13 s) | US$ 0,87 |
| Imagens: 4 execuções × 0,04 | US$ 0,16 |
| Kling: 1 clipe de 5 s, decisão separada | US$ 0,42 |
| **Total** | **US$ 1,45** de 1,50 |

**Antes do próximo gasto, o Diego confere no painel do fal o que já foi cobrado.** Se o clipe antigo tiver custado 0,14/s,
o total iria a US$ 1,52: nesse caso cai uma execução de imagem (US$ 0,04).

O Kling será chamado com `repeticoes = 0`, só `fal_kling` na cadeia e teto de US$ 0,42 (config à parte, como foi
feito na remontagem). Sem isso, uma repetição ou a queda para o Wan passaria do previsto. O orçamento é por execução:
antes de cada gasto, o Claude soma os registros de **todas** as pastas do vídeo (v1 e v2) e mostra o total. O comando
`video` não grava custo: antes de chamar o Kling, o Claude anota US$ 0,42 como `pendente` em `gastos.json` na pasta do
vídeo e mantém o valor mesmo se falhar. Estimativa não é fatura: o valor real está no painel.

## Fontes (30/11/2026)
https://fal.ai/models/fal-ai/flux-pro/kontext · https://fal.ai/models/fal-ai/kling-video/v3/standard/image-to-video ·
https://fal.ai/models/fal-ai/kling-video/v3/standard/image-to-video/api · https://fal.ai/legal/terms-of-service
Os formatos, `output_format` e limites do Kontext serão conferidos na página da API no começo do K62.
