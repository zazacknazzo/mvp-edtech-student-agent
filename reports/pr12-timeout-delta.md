# PR #12 — correção limitada do timeout após admissão

Ordem: [revisão do orquestrador](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/12#issuecomment-7564187151).
Head revisado `89dfe62ccd8c3e66d849227437c704d87907f43e`, base/main
`7410b4122a1247c468f02ed8380e0d656bf00e14`. Correção no mesmo PR/branch,
sem merge, novos gates ou alteração do escopo 05-B.

**Código testado limpo: `5f33b09f5d6fcbdc364e06ab561f90e1bcc1b78e`.**
O commit posterior acrescenta somente este relatório e a evidência do delta.
[Hashes/fontes e 219 arquivos anteriores integralmente preservados](../evidence/sprint03-integration-a/timeout-delta/verification.json).
Os schemas v0 e toda a evidência 05-A anterior permanecem inalterados.

## Correção

`admit()` já consumia o ID e a decisão, mas `check_deadline()` antes da publicação
saía com o registro ADMITTED e sem revisão. `turn()` agora captura esse TIMEOUT
e finaliza somente o bookkeeping seguro, em uma transição síncrona sem await:
verifica sessão/thread ainda válidas, descarta seleção anterior/pendências,
incrementa revision uma vez e marca o ID terminal TIMEOUT. Não publica o candidato
atrasado ou seus fatos/cards, não relaxa o prazo e não repete execução.

A admissão continua fora desse bloco; timeout antes dela não consome revisão,
ID ou decisão. A entrega HTTP continua fora de `turn()`; se o commit ocorreu antes
do prazo, um timeout posterior não incrementa novamente nem troca seu status
terminal por TIMEOUT. `alive()` impede que logout/expiração recriem o registro.
A alteração funcional de produto limita-se a 12 linhas em web_service.py.

[Contrato](../docs/sprint03/web-contract.md) e [handoff](../docs/sprint03/integration-local.md)
explicitam a exceção: após admissão, o transporte pode retornar **ErrorEnvelope
504**, sem thread/revision/fatos/cards. O consumidor reconcilia por GET ThreadView,
sem replay automático ou reabertura da confirmação consumida. Sem mudança de DTO,
schema, origin, proxy, launcher, runtime, provider ou dependências.

## Provas determinísticas por socket

Corrigida somente a expectativa contraditória do teste anterior: revision de 0
para 1, mantendo prova de ausência de seleção/card/candidato e busy liberado.
Cinco testes novos usam o servidor Uvicorn/TCP real com relógio controlado e a
mesma fixture acadêmica sintética, sem sleeps como oráculo:

| Borda | Revisão reconciliada / estado / dedup |
| --- | --- |
| Pré-admissão, confirmação aguardando | Mantém revision=1, decisão e IDs anteriores; o ID não admitido não é registrado; zero leitura acadêmica |
| Admitido, tentativa de trocar oferta com seleção anterior | 1→2; TIMEOUT terminal; seleção/pendências nulas; mesmo ID em revision=2 dá DUPLICATE_TURN sem nova leitura/incremento; follow-up não herda recorte antigo |
| Confirmação admitida/consumida | 2→3; TIMEOUT terminal; recorte e pendências descartados; mesmo ID dá DUPLICATE_TURN; novo ID com a decisão antiga dá STALE_DECISION, sem leitura ou incremento |
| Commit antes do prazo, timeout antes de response.start | 0→1 uma única vez; status SUCCESS do commit e seleção já validada preservados; transporte 504 sem fatos/cards; mesmo ID reconciliado não reexecuta |
| Revogação/expiração na borda de publicação | Não finaliza nem recria sessão/thread inválida; revisão do objeto descartado fica 0; GET retorna 401/404 |

A última prova injeta a transição local exata de revogação (`retire`) ou avança
o relógio de TTL durante a serialização. Os testes anteriores de DELETE logout
concorrente e cancelamento suprimido também foram preservados e reexecutados.
As repetições de ID são requisições explícitas do teste para comprovar a recusa;
não há retry automático do consumidor ou servidor.

## Execução e evidências

Mesma venv dedicada da 05-A, Python 3.14.7, Chrome 158.0.8127.108, Playwright
opcional 1.57.0; sem download de browser ou mudança de pacotes. No checkout limpo
`5f33b09`, executados uma vez para validação final do delta:

```bash
python -m pip check
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
python -m scripts.eval_router
python -m scripts.eval_presentation
python -m scripts.eval_web
python -m scripts.eval_integration --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
```

| Verificação | Resultado bruto |
| --- | --- |
| Suíte final | **218/218**, 213 anteriores (uma expectativa corrigida) + 5 novos, 11,880 s; [log](../evidence/sprint03-integration-a/timeout-delta/final-unittest.log) |
| Runtime experimental offline | **40/40**, sem falhas críticas/funcionais; [log](../evidence/sprint03-integration-a/timeout-delta/final-eval-offline.log) |
| Consumidor HTTP offline | **8/8**, zero modelo; [log](../evidence/sprint03-integration-a/timeout-delta/final-eval-typed.log) |
| Router/controles | **120 modos / 30 controles**, zero modelo nos controles; cinco divergências auxiliares anteriores mantidas; [log com diferenças](../evidence/sprint03-integration-a/timeout-delta/final-eval-router.log) |
| Apresentação | 3 schemas/8 exemplos/9 mocks; [log](../evidence/sprint03-integration-a/timeout-delta/final-eval-presentation.log) |
| Web | **9 schemas/9 mocks/9 exemplos TCP**; schemas iguais; [log](../evidence/sprint03-integration-a/timeout-delta/final-eval-web.log) |
| Chrome/proxy novamente | **20 requests**, 12 leituras acadêmicas sintéticas, zero modelo; [JSON novo](../evidence/sprint03-integration-a/timeout-delta/browser-proxy.json), [log](../evidence/sprint03-integration-a/timeout-delta/final-browser-proxy.log) |
| pip check | OK; [log](../evidence/sprint03-integration-a/timeout-delta/final-pip-check.log) |

A execução Chrome valida somente o delta no mesmo probe de consumidor da 05-A,
com upstream MockTransport, cookie/browser e duas conexões TCP loopback. Não é
frontend de Kaique ou backend/PG. Browser/contexto e ambos servidores/sockets
encerrados, nenhuma sessão/token sintético ativo; não foram criados DB/container
ou serviços persistentes. `remote_logout_failed` no eval_web permanece o código
sanitizado da fixture já revogada, conforme relatório anterior.

## Red/green e limites

- [Primeira execução de 11 testes](../evidence/sprint03-integration-a/timeout-delta/timeout-delta-red.log):
  quatro falhas; três da revisão incorreta e uma causada pela montagem do teste
  pós-commit (input passado no argumento revision). Corrigido o argumento do teste.
- [Red com o teste corrigido, antes da correção de produto](../evidence/sprint03-integration-a/timeout-delta/timeout-delta-red-corrected-test.log):
  **três falhas de revisão**, incluindo a expectativa 0→1 corrigida, troca de oferta
  e confirmação consumida. Pré-admissão e pós-commit já passavam.
- [Green focal de 12 testes](../evidence/sprint03-integration-a/timeout-delta/timeout-delta-green-final.log):
  todos passam, incluindo revogação/expiração; suíte final de 218 acima preservada.
  Logs mantêm as falhas e têm somente caminhos/whitespace sanitizados.

**05-B continua BLOCKED_UPSTREAM / BLOCKED_FRONTEND; confirmed_with_owners=false.**
Sem novas consultas/alterações/merge na origem, execução de backend/PostgreSQL/UI,
inferência live, gasto ou novo gate. Nenhuma alteração de critério de aceite.
Publicar no mesmo PR #12 e encerrar para revisão do delta; **merge não autorizado**.
