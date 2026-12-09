# Student Agent HTTP v0 — adaptador local para Kaique

Status: **Gate 04 implementado para revisão do orquestrador**. Sete rotas
locais, factory FastAPI e launcher Uvicorn single worker; somente fixtures e
contas sintéticas controladas. Nenhuma conexão à origem real, UI, PostgreSQL ou
autenticação de produção neste gate. [Startup/consumo](web-local.md),
[schemas completos](../../evidence/sprint03-http/schemas.json),
[exemplos por socket](../../evidence/sprint03-http/examples.json) e
[relatório](../../reports/sprint03-gate04-http.md).

## Precisões do Gate 04

A [revisão do Gate 01](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/8#issuecomment-7557992031)
aprovou a proposta para Kaique. A [ordem do Gate 04](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/10#issuecomment-7559877660)
autorizou esta implementação local. DTOs: `student_agent/web_contracts.py`.

| Versão/discriminador | Significado |
| --- | --- |
| `/student-agent/v1` | Namespace HTTP local; não anuncia API estável ou implantada |
| `contract_version="student-agent-web-v0"` | Revisão preliminar do schema de payload; o consumidor exige igualdade exata e rejeita versão desconhecida, sem parse heurístico |
| `input.kind` | União exclusiva `typed` / `text` / `confirm`; proibir campos de outra variante |
| `TurnResponse.mode` | `typed` / `general` / `clarification` / `unsupported`, distinto de kind interno do runtime |
| `presentation.kind` | `subjects` / `assessments`; presentation null quando não houver evidência válida |

Antes de anunciar estabilidade, o gate web deve alinhar versão de namespace e
schema com Kaique e registrar a revisão concreta. v1 na URL não promove v0 do
payload a contrato estável automaticamente. Não há migração de API agora.

Erros **pré-admissão** têm exatamente `contract_version`, `correlation_id`,
`status`, `message`; sem thread/revision/decision/presentation. Após admissão de
turno, inclusive falha segura, usa-se `TurnResponse` da tabela abaixo, salvo as
exceções de transporte/revogação descritas a seguir,
com revision incrementada, presentation null e choices vazias no erro. Enums
HTTP/status são validados nos DTOs, sem serializar detalhes de exceções.
Revogação/expiração durante execução descarta o turno e devolve ErrorEnvelope
401/403; thread expirada/removida devolve 404. A geração revogada não publica
IDs/cards/fatos. TurnResponse de falha admitida aplica-se enquanto o contexto
local continua válido.
Se o prazo absoluto vencer após admissão e antes do commit, finaliza-se somente
o bookkeeping seguro: dedup terminal `TIMEOUT`, revision incrementada uma vez,
seleção anterior e pendências descartadas, sem publicar o candidato tardio.
O transporte pode devolver **ErrorEnvelope 504 após admissão**, sem thread/revision,
fatos ou cards. O consumidor deve consultar GET ThreadView para reconciliar a
revisão; nunca repetir automaticamente o POST ou reabrir confirmação consumida.
Timeout pré-admissão não consome revisão/ID/decisão. Se já houve commit antes do
prazo e só a entrega falhou, não há novo incremento nem substituição do status
terminal anterior por TIMEOUT. Logout/expiração não recriam thread ou sessão.
`STALE_DECISION`, `DUPLICATE_TURN`, `THREAD_BUSY` e `STALE_REVISION` anteriores à
admissão não consomem revisão. Não confundir esses envelopes com a API Python
`TurnResult`, que permanece inalterada no Gate 02.

Na entrada web typed de nova consulta, `query` e `selection` são
mutuamente exclusivos; seguir seleção por ref com query ausente. A confirmação
envia apenas decision_id/opção permitida, nunca ambos os seletores livres.
`TurnIntent` interno continua permitindo query+selection para resolução já
contextualizada; a reconstrução confiável de uma pendência pode conservar a query
e acrescentar uma escolha validada. Isso preserva os consumidores Python atuais.

Decisão é consumida uma vez antes de execução/cancelamento, vinculada a contexto,
thread e estado/revisão; nova entrada ou alteração de seleção invalida a anterior.
O fluxo offline mantém seu padrão; o adaptador tem uma pendência por thread,
TTL de até 300 s e limite global de 256 pendências. Deduplicação:
até 256 client_turn_ids por thread, TTL máximo 30 min limitado à sessão/thread;
sem evicção de registro ainda válido para abrir espaço. Ao atingir o limite,
recusar admissão com 429 DEDUPLICATION_LIMIT sem execução. Guardar somente id,
hash do envelope e status de admissão, nunca resposta acadêmica para replay.
Id repetido, com payload igual ou diferente, retorna 409 DUPLICATE_TURN.
Expiração/logout remove o registro junto da thread; não restabelece um ID em
outra sessão como autorização. Corridas e limites têm testes de socket com barreiras determinísticas.
Os mocks continuam exemplos estáticos, sem provar efeitos de autenticação.

## Sessão local e rotas mínimas

Base local `/student-agent/v1`, mesmo origin da UI por proxy local; bind
exclusivo em loopback. JSON UTF-8, `Cache-Control: no-store`. CORS desabilitado;
não adicionar `*`. FastAPI 0.166.0 e Uvicorn 0.56.0 estão fixados em
`student_agent/requirements-web.txt`; requirements de SDKs não mudam.

| Método/rota | Request | Response |
| --- | --- | --- |
| POST /dev/session | `DevLogin` | 200 `SessionView`; cookie opaco, sem bearer no body |
| GET /session | Nenhum | 200 `SessionView`; 401 se sessão inválida |
| DELETE /session | Nenhum | 204; invalida sessão/threads e revoga sessão backend |
| POST /threads | `{}` | 201 `ThreadView` |
| GET /threads/{thread_id} | Nenhum | 200 `ThreadView` para reconciliar revisão, sem histórico/fatos |
| GET /threads/{thread_id}/dashboard | `selection?: SectionRef`, `subdivision_ref?: SubdivisionRef` na query | 200 `DashboardView`; lista própria e, após seleção, avaliações |
| POST /threads/{thread_id}/turns | `TurnRequest` | `TurnResponse`; HTTP conforme tabela de erros |

Todos os campos/params extras são proibidos (422 sem eco), inclusive `school_id`,
`student_id`, `grant_id`, `role`, `owner`, `academic_term_ref`, `provider`, SQL e
tokens. `thread_id` e refs são seletores, nunca autorização. Dashboard rejeita
subdivision sem selection; ausência de subdivision aqui significa ano inteiro
porque a leitura é independente do estado do chat, não follow-up.

`DevLogin={username:string[1..120],password:string[1..256]}` somente com
modo development habilitado pelo operador e fixtures sintéticas. Servidor chama
as rotas **existentes do backend** `/dev-auth/login`, `/dev-auth/contexts`,
`/dev-auth/context`, `/dev-auth/me`; token permanece em memória server-side.
Usar o único grant student compatível com o cenário configurado pelo operador;
zero/múltiplos elegíveis → 409 SESSION_CONTEXT_REQUIRED, revogar a sessão recém
criada, sem aceitar grant ou identidade escolhidos pelo navegador. O modo local
inicial não implementa seleção arbitrária de contextos. Papel/identidade são
conferidos por `/dev-auth/me`, ano por configuração confiável do cenário.

Criar `AccessContext(owner=<nonce server-side da sessão/contexto>,
academic_term_ref=<ano configurado>)`; guardar a identidade confirmada e token
somente no `HttpAcademicGateway`/registro server-side. Cookie aleatório HttpOnly,
SameSite=Strict, Path=/student-agent/v1, validade máxima 30 min limitada
pela sessão backend; Secure em HTTPS, exceção explícita só HTTP loopback de dev.
Não usar localStorage/sessionStorage para credenciais. Senha somente no request
de login, descartada após troca; corpo e headers sensíveis sem logging.

Mutações exigem Content-Type JSON (quando houver body), Origin exatamente
configurado e `X-Student-Agent-Request: 1`; requisições de navegador sem Origin
válido são recusadas. Essa proteção CSRF local e cookie não definem autenticação
de produção. Kaique usa proxy same-origin ou mock local, sem abrir CORS amplo.
Tokens/senhas nunca vão para prompts, URLs, erros ou logs. Logs mínimos: correlation,
status/mode, regra, duração, contadores; sem texto livre, dados acadêmicos ou sessão.

## DTOs de entrada

`TurnRequest` (todos obrigatórios):

| Campo | Tipo/regra |
| --- | --- |
| client_turn_id | UUID escolhido pelo cliente só para deduplicação; não concede acesso |
| expected_revision | inteiro >=0, revisão vista por último |
| input | União exclusiva TypedInput / TextInput / ConfirmInput |

- `TypedInput={kind:"typed",intent:TurnIntent}`. Reusar o DTO existente;
  `operation=general` é proibido nesta variante. UI explicita consulta própria;
  self/unknown/third_party continuam validados pelo runtime. Refs devem ter
  vindo de opções atuais. `selection` não é ID de aluno.
- `TextInput={kind:"text",text:string[1..3000]}`. Nenhum rótulo de intenção,
  alvo, tools ou provedor no request. Inclui comandos explícitos e texto livre.
- `ConfirmInput={kind:"confirm",decision_id:opaque,accept:boolean,
  operation?:<operação acadêmica>,selection?:SectionRef,subdivision_ref?:SubdivisionRef|null}`. Sem intent arbitrário;
  servidor retoma somente sua proposta pendente. Opções pertencem ao cartão
  atual; operation só é aceita se um cartão de operação a oferecer. `accept=false`
  cancela sem leitura de fatos ou modelo.

Exemplo estruturado e continuação (subdivision omitida herda na mesma oferta):

```json
{"client_turn_id":"00000000-0000-4000-8000-000000000001","expected_revision":0,"input":{"kind":"typed","intent":{"operation":"assessments","target":"self","selection":"section:10","subdivision_ref":"subdivision:40"}}}
```

```json
{"client_turn_id":"00000000-0000-4000-8000-000000000002","expected_revision":1,"input":{"kind":"typed","intent":{"operation":"minimum","target":"self"}}}
```

`subdivision_ref:null` explícito no segundo intent limpa o filtro; o middleware
não deve preencher campos ausentes. Para texto que menciona bimestre ainda não
resolvido, a proposta guarda a expressão pendente, não uma ref fabricada.

Confirmação de cartão de oferta na revisão devolvida (exemplo independente):

```json
{"client_turn_id":"00000000-0000-4000-8000-000000000003","expected_revision":1,"input":{"kind":"confirm","decision_id":"decision-mock-choice","accept":true,"selection":"section:1"}}
```

## DTOs de saída e apresentação

`SessionView={authenticated:true,synthetic:true,display_label:string,
expires_at:ISO8601,capabilities:{typed:true,general:false|true}}`.
`general=true` apenas após autorização server-side futura, nunca por request.
`ThreadView={thread_id:opaque,revision:int>=0,expires_at:ISO8601}`.

`TurnResponse` tem sempre estes campos; campos adicionais são proibidos:

| Campo | Tipo/conteúdo |
| --- | --- |
| contract_version | literal `student-agent-web-v0` |
| correlation_id | UUID server-side, sem segredo |
| thread_id / revision | Identificador opaco vinculado à sessão e revisão resultante |
| mode | typed / general / clarification / unsupported; modo efetivamente devolvido |
| status | SUCCESS, PARTIAL, CLARIFICATION_REQUIRED ou código seguro da tabela abaixo |
| message | texto de apresentação; nunca usado pela UI como protocolo |
| decision | null ou `{id,proposed_mode,target,operation,reason,expires_at}`; alvo/operação propostos não autorizam |
| choices | array de `ChoiceCard`, vazio se não houver escolha |
| presentation | null ou `AcademicPresentation` derivada da evidência válida do mesmo turno |
| telemetry | `{model_calls:int,tool_requests:int}`; sem events internos, prompts ou usage bruto |

`ChoiceCard={field:"confirm_intent"|"selection"|"subdivision_ref"|"operation",
options:[{value:string|null,label:string}]}`. `confirm_intent` usa valores
`"accept"`/`"cancel"`; subdivision null é ano inteiro. `operation` só enumera
operações existentes e gera nova proposta, nunca faz um pedido misto automaticamente.
Labels são texto não confiável a renderizar como texto, sem HTML/execução.
Card expira em no máximo 5 min, limitado à sessão, ligado a thread/revision e
consumido uma vez. Confirmação usa revision atual e id exato; opção fora da lista
→ 422, expirada/obsoleta → 409. Revalidar opções contra a fonte antes de executar.

`AcademicPresentation={kind:"subjects"|"assessments",payload:object,
source_coverage:"partial"|"unknown",source_updated_at:null}`.
`payload` reutiliza **a projeção já validada** de `ToolExecutor.execute`:

- subjects: `status`, `coverage`, `retrieved_at`, `academic_term_ref`, `subjects`
  com Section e intervalos de matrícula já projetados.
- assessments: os mesmos metadados, `section`, `assessments` com resultados e
  intervalos, `score_extrema` já calculado por `tools.score_extrema`.
- Decimais permanecem strings; datas, estados, original/recuperação e vínculos
  mantêm o contrato existente. `score_extrema` indisponível não vira zero.
  Resultado ausente é `results:[]`, distinto de pending/absent/excused e nota zero.

`payload.coverage` é cobertura de paginação. `source_coverage` vem somente da
configuração confiável/proveniência do cenário; `partial` na fixture VS01,
`unknown` sem tal evidência. Nunca declarar fonte complete com base na API.
`retrieved_at` não é atualização da fonte. UI mostra essa limitação junto às notas.

`TurnResult` oferece payload/cards opt-in desde o Gate 03. O Gate 04 propaga
`include_presentation=True` por execute/submit/confirm, inclusive comandos.
A apresentação é gerada da **mesma evidência usada por render()**, antes da verificação final.
Consumir as mesmas projeções, sem reimplementar resolução/extremos, parsear
`message` ou fazer outra leitura para “completar” o DTO. Testes existentes do
runtime permanecem passando; o padrão da CLI/Python continua sem apresentação.

`DashboardView={contract_version,correlation_id,thread_id,status,presentations:[],choices:[]}`:
usa `query_typed` em `Thread` transitório do mesmo contexto, sem modificar seleção,
revisão ou histórico do chat. Lista ofertas; só lê avaliações após selection
explícita. Cada presentation usa a evidência de sua consulta; não promete snapshot
atômico entre consultas. Revalida a sessão antes de entregar o conjunto. Sem
paginação completa, não oferece escolha definitiva/extremos; mostra PARTIAL.

## Concorrência, revogação e erros

Registro local em memória, sem ORM/SQL no agente, sem persistência de transcript.
Máximo: 64 sessões globais (inclusive logins em criação), 4 threads/sessão,
TTL 30 min. O adaptador guarda somente seletores/pendências e IDs/hash/status
de admissão, sem transcript acadêmico ou respostas para replay; expires_at não ultrapassa a sessão. Reinício invalida tudo.
`Thread` pertence ao nonce de sessão/contexto; logout/troca de contexto invalida
threads, seleção, decisões e buffers. ID de thread alheio/desconhecido → mesmo 404.

Uma operação em voo por thread, incluindo dashboard e resolução de decisão.
Dashboard conflita com turno em voo sem consumir revisão. Controle por
thread, expected_revision e registro de client_turn_id: concorrente/revisão
obsoleta → 409, sem execução; duplicata → 409 DUPLICATE_TURN, sem replay de notas,
sem nova inferência. Não enfileirar ou retry silencioso. Quando um turno é admitido,
incrementar revision ao encerrar, inclusive abstenção/falha segura; erros de
envelope, autenticação e conflitos anteriores à admissão não incrementam.
Cliente reconcilia revisão por GET ThreadView e confirma nova tentativa explícita.

Server verifica sessão/contexto no início e antes de publicar, além de todas as
verificações existentes do gateway/runtime. Logout primeiro marca geração
revogada sob lock do registro e cancela operações; publicação consulta a mesma
geração sob esse lock. Mesmo cancelamento suprimido não pode publicar se revogada.
Antes de publicar apresentação, revalidar gateway; falha remove dados e cards.
Revogação externa do backend após a última verificação ainda tem janela entre
requisições: não prometer atomicidade distribuída nem retirada de dado já entregue.
DELETE sempre invalida o acesso local; se revogação backend falhar, registrar só
código seguro e descartar token; não declarar prova de logout remoto bem-sucedido.

| HTTP | status seguro / comportamento |
| --- | --- |
| 200 | SUCCESS/PARTIAL/CLARIFICATION_REQUIRED/UNSUPPORTED_TARGET/UNSUPPORTED_OPERATION; modos sem execução com presentation null |
| 401 | AUTH_REQUIRED; limpar threads/seletores/cards, nenhuma nota antiga |
| 403 | ACCESS_DENIED, ORIGIN_DENIED ou HOST_DENIED; sem detalhe de identidade |
| 404 | NOT_FOUND; thread alheio e desconhecido indistinguíveis; seleção desconhecida não amplia leitura |
| 409 | THREAD_BUSY, STALE_REVISION, DUPLICATE_TURN, STALE_DECISION, SESSION_CONTEXT_REQUIRED, THREAD_LIMIT |
| 413 / 422 | PAYLOAD_TOO_LARGE (proposta 16 KiB) / INVALID_INPUT, sem eco do valor |
| 429 | RATE_LIMITED, SESSION_LIMIT ou DEDUPLICATION_LIMIT; sem retry automático ou troca de conta/provedor |
| 502 | INVALID_MODEL_RESPONSE / UPSTREAM_FAILURE, sem resposta bruta |
| 503 / 504 | PROVIDER_NOT_AUTHORIZED ou UNAVAILABLE / TIMEOUT, sem fatos em cache |

Após admissão, falhas usam TurnResponse com presentation null e choices vazias,
salvo ErrorEnvelope de timeout de transporte ou revogação/expiração descritos acima.
Antes de existir thread admitida, erro usa `{contract_version,correlation_id,status,message}`,
sem thread/identidade. Budgets do runtime permanecem; transporte 50 s,
runtime 45 s, sem retries ocultos. Casos ainda não mapeados → UPSTREAM_FAILURE,
sem expor exceção. `general` indisponível pode ser classificado corretamente e
responder 503 PROVIDER_NOT_AUTHORIZED sem modelo, não SUCCESS simulado.

## Uso dos mocks

Kaique pode mapear as entradas/saídas de [web-mocks.json](web-mocks.json) no seu
mock de login/dashboard/chat. Cenários independentes: login sintético, notas A,
confirmação de intenção, escolha de oferta, revogação e general bloqueado.
Fixtures de domínio: `student_agent/fixtures/vertical-slice/journey-a.json` e
`journey-b.json`; ambiguidade: `journey-two-subdivisions.json`. IDs são ilustrativos
e não copiados para o backend real. Mocks não são servidor ou evidência de auth.
Os nove mocks agora validam requests e envelopes completos pelos DTOs geradores
de JSON Schema, com round-trip e rejeição de extras. São cenários independentes;
textos, IDs e horários não são snapshots exatos do servidor. [Diferenças e uso](web-local.md).


## Limites concretos e divergências verificadas

Corpo limitado a 16.384 bytes antes do parsing, inclusive chunked; recepção do
corpo tem deadline de até 5 s, limitada ao prazo de transporte de 50 s desde a
entrada. Runtime 45 s; apresentação 64.000 bytes; envelope 128.000 bytes. Limites
podem ser reduzidos por configuração confiável, nunca ampliados por request.
Erros HTTP de aplicação usam JSON/no-store (DELETE bem-sucedido é 204 sem body).
O launcher só aceita literal 127.0.0.1/::1, sem proxy headers, workers/reload ou
opções de provider/backend. Factory exige `development=True`; docs/OpenAPI de
runtime não ficam expostos. Schemas são arquivos para integração.

Limpeza explícita na entrada das consultas ao registro e a cada 30 s no lifespan.
TTL de thread/sessão é absoluto; consulta não o renova. Expiração, logout e troca
de login invalidam as threads. Pendência/ID expiram no menor prazo aplicável.
Cancelamento aceito usa CLARIFICATION_REQUIRED, sem leitura/modelo e sem novo card;
CANCELLED é sinal interno offline, não enum adicional do contrato HTTP.

No upstream fixado, login retorna somente access_token/token_type, me retorna
role/school_id/student_id/teacher_id, contexts é paginado e context recebe grant_id.
Não há expires_at ou ano em me. O prazo upstream configurado no código é 8 h;
este adaptador usa no máximo 30 min locais desde emissão e revalida me antes de
cada operação e publicação. Ano e pares unidade/aluno vêm de configuração de
fixtures server-side. Não inventa campos upstream. Paginação de contexts não
examinada falha fechada com SESSION_CONTEXT_REQUIRED, sem escolher um grant de
um subconjunto. O código do contrato foi inspecionado; nenhum backend foi iniciado.
Prova com backend consolidado/PostgreSQL descartável permanece no Gate 05.

Publicação e revogação locais partilham transições síncronas no mesmo event loop,
sem lock global durante I/O. Candidatos executam em Thread descartável e não
podem alterar seletores publicados após timeout/logout. Isso não garante
atomicidade distribuída, nem remove dados já entregues antes de uma revogação.
Logout invalida localmente primeiro; sucesso/falha remota têm códigos de log
separados, sem token/identidade/payload. Falha remota não desfaz logout local.

## Precisão Gate 05-A, sem mudança de DTO

Os campos, schemas e contract_version v0 permanecem iguais. O label do accept
em `choices[field=confirm_intent].options` mostra operação e recorte efetivo
produzidos pelo servidor, sem consulta acadêmica prévia. Renderizar esse label
inteiro como texto; nunca extrair parâmetros dele ou de message. O servidor
reutiliza TurnEvidence para herança/limpeza/indeterminação, mantendo confirmação
de uso único sem permitir atualização de recorte no aceite.

O prazo absoluto é revalidado na publicação e antes da entrega HTTP, incluindo
serialização, login e logout. Timeout tardio não entrega cookie/cards/dados;
reconciliar revision antes de nova ação explícita. [Handoff, comandos e limites
de 05-A versus 05-B](integration-local.md). Nenhuma integração de frontend/backend
real é declarada por esse ajuste. Extensão futura de DTO requer alinhamento com
Kaique e revisão de versão antes da implementação.
