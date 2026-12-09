# Sprint 03 — Gate 04 HTTP local, para revisão

Ordem executada: [revisão e implementação do orquestrador](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/10#issuecomment-7559877660).
Escopo da prova: **teste HTTP do adaptador com upstream controlado por injeção**,
sem integração PostgreSQL, backend real ou autenticação de produção.

## Base, ordem e fontes

Reconfirmados PR #10 aberto, head aprovado `773b0656b9e5a722a863bc9da6156ce8f4e42b31`,
base `c468f1ebdcd504458810d0171496472c5123fda8`, mergeable e quatro checks
concluídos com sucesso (push/PR, Python 3.12/3.14). Integrado exclusivamente esse
PR no merge `f87cd981bc62b100e8a04ccbc0a1964f1dde46d0`.
[Registro na #7](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7560052638).
Branch nova `feat/sprint03-local-http` saiu desse merge.

Candidata executável inicial `b1e15b204e3b375a8e90467086e5ab7b35805f7c`;
a revisão `3ec60e21ba702b7a9b89ecae80b1bfa4663d59ee` preserva
source_coverage unknown em fixtures sem proveniência parcial declarada.
Candidata final testada `afa6c05581c17096906bf9bc72bdf540965b238a` também
aplica a admissão exclusiva ao dashboard, sem alterar sua revisão/seleção.
A entrega posterior acrescenta apenas este relatório e evidências; hashes do
código executado estão em [verification.json](../evidence/sprint03-http/verification.json).
Router registra source_dirty=true por evidências novas não rastreadas durante a
execução; SHA e hashes de fontes estão fixados, sem ocultar esse estado.

Contrato upstream inspecionado em `FaellEmiliano/MVP-Projeto@991ad5ab7a8ea93264a16c66764017b433d0ad1b`,
`backend/app/dev_access_api.py` / `dev_access.py`, sem iniciar esse backend.
Login não retorna expires_at e me não retorna ano: prazo local de no máximo
30 min desde emissão, menor que 8 h configuradas no upstream fixado, mais
revalidação de me. Ano/identidades vêm da configuração sintética confiável.
Contexts paginado não examinado falha fechado, sem inventar grants/campos.

## Implementação e consumo

```text
HTTP loopback → boundary de bytes/Host/Origin/CSRF → DTO discriminado
  → DevAuth controlado → sessão/cookie e registro em memória
  → admissão atômica por thread + revision + ID/hash/status/TTL
  → OfflineConversation → Runtime.query_typed(include_presentation=True)
  → Thread candidato → verificação final + budgets → publicação local
```

Sete rotas no namespace `/student-agent/v1`, payload `student-agent-web-v0`.
FastAPI 0.166.0 e Uvicorn 0.56.0 são as únicas novas dependências diretas no
requirements web separado; SDKs e core requirements preservados.
[Resolução de dependências](../evidence/sprint03-http/dependencies.txt),
[metadata/transitivas](../evidence/sprint03-http/package-metadata.json), pip check OK.

[Startup/integração para Kaique](../docs/sprint03/web-local.md),
[contrato atualizado](../docs/sprint03/web-contract.md),
[9 schemas raiz completos](../evidence/sprint03-http/schemas.json),
[9 exemplos reais sintéticos por socket](../evidence/sprint03-http/examples.json),
[9 mocks completos validados](../evidence/sprint03-http/mock-validation.json).
Messages/IDs/horários dos mocks são ilustrativos; não são snapshots do renderer.
Requests e envelopes/round-trip/extras são validados; efeitos locais têm testes
por socket separados. Dados de apresentação anteriores: 3 schemas/8 exemplos
preservados e novamente gerados/validados.

Factory exige development explícito; launcher single worker exige --development,
só bind literal loopback. Default usa httpx.MockTransport para upstream sintético;
sem opção de origem real, provider ou conexão SQL. Cookie opaco HttpOnly,
SameSite Strict, Path/Max-Age definidos; exceção Secure apenas HTTP loopback.
Docs/OpenAPI de runtime desabilitados, CORS fechado. Erros de aplicação JSON/no-store,
sem eco de input. Corpo 16 KiB antes de parsing, inclusive chunked; transporte
50 s (recepção até 5 s), runtime 45 s, apresentação 64.000/envelope 128.000 bytes.

64 sessões globais incluindo logins em curso, 4 threads/sessão, 256 pendências
globais/uma por thread; TTL sessão/thread até 30 min, pendência até 5 min.
Até 256 IDs por thread/TTL até 30 min, sem evicção nem replay de notas.
DEDUPLICATION_LIMIT é 429 pré-admissão, sem TurnContent. Limpeza explícita por
lookup e timer de 30 s; logout local invalida antes da chamada remota.

Pendências pessoais e escolhas do runtime são distintas, ligadas a contexto,
thread, revisão, seletores, ID e alternativas. Query+selection só se reconstrói
no servidor. Nova opção é revalidada; opção não oferecida é rejeitada; cancelar
não lê fatos/modelo. Omissão/null permanece distinto. Não se inventa card de
período. Dashboard usa Thread transitório e não altera revisão/seleção.

Transições de admissão/publicação/revogação são síncronas no mesmo event loop;
nenhum lock global durante I/O. Cada candidato possui Thread descartável.
Cancelamento suprimido não pode publicar ou alterar seletores após timeout/logout.
Após revogação, entrega ErrorEnvelope sem dados/cards/thread antigo. Não há
promessa de atomicidade distribuída ou retirada de respostas já entregues.
Logout remoto registra só sucesso/falha seguro, sem token/payload; uma tentativa
sobre token já revogado também pode registrar remote_logout_failed.

## Verificação executada

Python local 3.14.7, na candidata final acima:

```bash
python -m pip install -r student_agent/requirements-web.txt
python -m pip check
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
python -m scripts.eval_router
python -m scripts.eval_presentation
python -m scripts.eval_web
```

| Verificação | Resultado / evidência |
| --- | --- |
| Baseline antes da alteração | 181/181 |
| Suíte final | **203/203**, 181 anteriores + 22 novos; [log](../evidence/sprint03-http/final-unittest.log) |
| Socket TCP loopback | 15 métodos de teste, Uvicorn/porta efêmera, sem TestClient |
| Processo separado | 2 métodos; spawn, readiness/stop por pipe, uma escuta 127.0.0.1, exit 0, porta fechada, teardown; [log](../evidence/sprint03-http/09-process.log) |
| Runtime experimental offline | **40/40**, zero falhas críticas/funcionais; [log](../evidence/sprint03-http/final-eval-offline.log) |
| Consumidor HTTP MockTransport anterior | **8/8**, zero modelo; [log](../evidence/sprint03-http/final-eval-typed.log) |
| Router congelado | **120/120 modos**, 119/120 alvos, 115/120 campos completos; cinco divergências auxiliares anteriores, zero críticas; [JSON](../evidence/sprint03-http/router-eval.json) |
| Controles | **30/30**, zero modelo; mesmo corpus, sem alegar holdout/generalização |
| Web schemas/mocks/exemplos | **9/9/9**, envelopes completos; [log](../evidence/sprint03-http/final-eval-web.log) |
| Apresentação anterior | 3 schemas, 8 exemplos, 9 mocks DATA_ONLY preservados |
| pip check | [No broken requirements found](../evidence/sprint03-http/final-pip-check.log) |

Asserções de socket cobrem A/B/ambiguidade, login/sessão, grants inválidos, isolamento,
todas operações typed e comando explícito, text/confirm/choice, omissão/null,
dashboard, extras/CSRF/Origin/Host/CORS/413/422/401/403/404/409/429/502/503/504,
TTL/expiração/limites/dedup sem reexecução, opção obsoleta, cancelamento sem leitura,
budgets e deadline de login/corpo/turno. Barreira de I/O prova conflito sem execução
e progresso de outra thread; barreiras de logout bloqueiam notas/cards/dashboard,
inclusive com cancelamento suprimido. Logs de processo não contêm senha, bearer,
cookie ou dados acadêmicos verificados. Sem sleeps como oráculo de corrida.

CI da candidata anterior `3ec60e2`: [run 48366220012](https://github.com/zazacknazzo/mvp-edtech-student-agent/actions/runs/48366220012),
**Python 3.12/3.14 concluídos com sucesso**, incluindo todos os comandos acima.
Candidata final `afa6c05`: [CI 48367120777](https://github.com/zazacknazzo/mvp-edtech-student-agent/actions/runs/48367120777)
**concluído com sucesso em Python 3.12/3.14**. O head publicado acrescenta
somente evidências/documentação e tem seus próprios checks no PR #11.

## Falhas preservadas e correções

- TDD dispatch: execute/submit/confirm rejeitavam include_presentation, três erros;
  propagação opt-in corrigida, CLI padrão preservada. Logs 01 red/green.
- TDD contratos/auth/socket: módulos ainda ausentes nos primeiros testes; logs
  02/03/04 red/green. Nove envelopes e login real sintético passaram depois.
- Teste inicial A/B tinha expectativa manual incorreta de score B=6; a fixture
  congelada contém 9.50. Corrigida a expectativa, sem alterar fixture/corpus;
  `05-flow-red.log` preserva a falha. Não atribuir essa falha à implementação.
- Deadline inicial não abrangia login antes da admissão; o teste com prazo
  reduzido falhou. Deadline agora acompanha toda a requisição por contexto,
  incluindo login/body/verificação/candidato. Logs 08 red/green preservados.
- TDD final de dashboard concorrente reproduziu SUCCESS indevido durante turno
  em voo. Dashboard agora usa a mesma admissão, retorna THREAD_BUSY sem leitura
  adicional e não consome revisão. Logs 10 red/green.
- Revisão local ajustou cobertura unknown por default e budget do envelope antes
  do commit de estado; testes finais incluem essas propriedades.
- Logs de fases anteriores têm contagens menores e são históricos; logs final-*
  são da candidata final. Caminhos da máquina foram sanitizados, sem remover falhas.

## Limites e próximo passo

Nada executado contra backend de terceiros, origem/PR33, dados reais ou PostgreSQL
neste gate. Zero modelo/inferência live/gasto; general segue 503 bloqueado por
padrão. Sem UI, RAG/WebLLM, deploy externo, P0/live ou mudança em
confirmed_with_owners. Fixtures, corpus, router, mocks anteriores, provenance e
core requirements preservados (verificação automatizada em verification.json).

**Aguardar revisão do orquestrador no novo PR. Não integrar o PR nem iniciar
Gate 05 automaticamente.** A prova posterior com backend consolidado/PostgreSQL
real descartável depende de nova ordem; esta entrega não a substitui.
