# Spec 19 — Testes nunca usam internet nem chaves reais (K63)

> **Aprovado pelo Diego e implementado em 30/11/2026.**

## Por quê
Na conferência do K61, um teste com a simulação errada usou a conexão real e a chave do `.env` (até 4 pedidos ao Kling;
cobrança não conferida). Um teste nunca pode gastar.

## O que entra
1. **Trava no produto**, com `TORRALLES_SEM_REDE=1`:
   - `carregar_env(caminho=None)`: `None` é o `.env` da `RAIZ`, resolvido na chamada, e é ignorado. Caminho explícito que
     aponte para o `.env` real também é recusado; outro caminho continua valendo.
   - `rede.requisitar()` e `rede.baixar()` recusam destino fora de `127.0.0.1`, `localhost` e `::1`, com erro próprio e
     não temporário (não repete).
   - `edge_tts` recusa; o Whisper usa `local_files_only=True`; `ff.rodar` recusa argumento com endereço de rede
     (`http`, `https`, `rtmp`, `tcp`, `udp`).
2. **Ligada nos testes** em `tests/__init__.py`: liga a variável, apaga do processo as variáveis terminadas em `_KEY`,
   `_TOKEN` ou `_SECRET`, força `HF_HUB_OFFLINE=1` e bloqueia no `socket` as conexões externas (`connect`, `connect_ex`) e
   a consulta de nomes. Libera loopback, `None` e `""`, e não toca em `gethostbyaddr` de loopback (o servidor local usa).
3. **Vale em todo jeito de rodar:** todo `test_*.py` começa com `from tests import PROTEGIDO`, antes de qualquer import do Studio. Um
   teste lê os arquivos e confere isso. Rodar fora da raiz falha ao importar, nunca roda sem trava.
4. **Testes reais:** a trava liga sempre. Só as classes reais (`TORRALLES_TESTE_REAL` e `TESTES_WHISPER`, que já existem) a
   suspendem no `setUpClass`, onde a chave é lida, e a restauram com `addClassCleanup`.
5. **Testes que simulam `baixar`** suspendem só a variável, com `patch.dict`; o bloqueio do `socket` continua. Os de
   recusa conferem a mensagem, para não passarem pelo motivo errado.
6. **Regra para agentes** no `CLAUDE.md`: conferir código só com `TORRALLES_SEM_REDE=1` e sem recompilar módulos fora dos
   testes.

## Limite
Nos processos filhos vale a recusa em `rede.py`, na voz, no Whisper e no FFmpeg, não o bloqueio do `socket`. O
`kokoro_tts.py` só usa arquivos locais. No asyncio do Windows a barreira é a consulta de nomes e a recusa do `edge_tts`.
A trava não impede quem a desligar de propósito, nem vê endereço escrito dentro de um arquivo que o FFmpeg abre.

## Arquivos
`torralles_studio/rede.py`, `config.py`, `percepcao.py`, `ff.py`, `provedores/voz.py`; `tests/__init__.py` e
`tests/test_protecao.py` (novos); todos os `tests/test_*.py` (só a linha `from tests import PROTEGIDO`, mais os ajustes do item 4 em
`test_juiz_video.py` e `test_whisper_local.py` e do item 5 em `test_seguranca.py`); `docs/teste-real.md`, `CLAUDE.md`,
`KANBAN.md`.

## Aceite
- [ ] Em processos filhos, com chave falsa e um endereço que não é de ninguém no lugar da rede externa: `discover`, `discover -p`
      e por módulo rodam com a trava, sem chave e sem conexão. Fora da raiz, falha ao importar.
- [ ] POST, GET e download externos recusados sem abrir conexão; o servidor local continua funcionando.
- [ ] O `.env` falso de uma raiz simulada não entra no processo nem nos filhos.
- [ ] Repetir o erro do K61 (módulo recompilado, sem simulação): nenhuma conexão sai. O teste usa chave falsa e bloqueio
      duplo, para ser seguro mesmo se a trava falhar.
- [ ] Sem a variável, o comportamento do produto é o atual.
- [ ] Nenhum teste a menos que antes; suíte completa sem falha; verificação por outro agente, só leitura.
