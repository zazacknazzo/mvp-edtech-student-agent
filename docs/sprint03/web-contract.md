# Student Agent HTTP v0 — contrato proposto para Kaique

Status: **não implementado**, sujeito à revisão na #7. Rotas abaixo pertencem à
futura camada Student Agent, não à [Academic API v1](../academic-api-v1.md).
[Mocks estáticos](web-mocks.json) têm dados fictícios e não autenticam ninguém.
Não há servidor, login ou dashboard novos neste PR.

## Precisões para o gate web posterior

A [revisão do Gate 01](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/8#issuecomment-7557992031)
aprovou este contrato como proposta para Kaique. O Gate 02 implementa só o fluxo
offline; os DTOs abaixo ainda não existem em servidor.

| Versão/discriminador | Significado proposto |
| --- | --- |
| `/student-agent/v1` | Namespace HTTP proposto; não anuncia API estável ou implantada |
| `contract_version="student-agent-web-v0"` | Revisão preliminar do schema de payload; o consumidor exige igualdade exata e rejeita versão desconhecida, sem parse heurístico |
| `input.kind` | União exclusiva `typed` / `text` / `confirm`; proibir campos de outra variante |
| `TurnResponse.mode` | `typed` / `general` / `clarification` / `unsupported`, distinto de kind interno do runtime |
| `presentation.kind` | `subjects` / `assessments`; presentation null quando não houver evidência válida |

Antes de anunciar estabilidade, o gate web deve alinhar versão de namespace e
schema com Kaique e registrar a revisão concreta. v1 na URL não promove v0 do
payload a contrato estável automaticamente. Não há migração de API agora.

Erros **pré-admissão** têm exatamente `contract_version`, `correlation_id`,
`status`, `message`; sem thread/revision/decision/presentation. Após admissão de
turno, inclusive falha segura, usa-se exatamente `TurnResponse` da tabela abaixo,
com revision incrementada, presentation null e choices vazias no erro. Os enums
HTTP/status serão validados nos DTOs futuros, não serializados de exceções.
`STALE_DECISION`, `DUPLICATE_TURN`, `THREAD_BUSY` e `STALE_REVISION` anteriores à
admissão não consomem revisão. Não confundir esses envelopes com a API Python
`TurnResult`, que permanece inalterada no Gate 02.

Na futura entrada web typed de nova consulta, `query` e `selection` são
mutuamente exclusivos; seguir seleção por ref com query ausente. A confirmação
envia apenas decision_id/opção permitida, nunca ambos os seletores livres.
`TurnIntent` interno continua permitindo query+selection para resolução já
contextualizada; a reconstrução confiável de uma pendência pode conservar a query
e acrescentar uma escolha validada. Isso preserva os consumidores Python atuais.

Decisão é consumida uma vez antes de execução/cancelamento, vinculada a contexto,
thread e estado/revisão; nova entrada ou alteração de seleção invalida a anterior.
Limite offline atual: uma pendência por `OfflineConversation`, TTL de 300 s,
sem sessão HTTP ou armazenamento de deduplicação. Para o futuro servidor:
até 256 client_turn_ids por thread, TTL máximo 30 min limitado à sessão/thread;
sem evicção de registro ainda válido para abrir espaço. Ao atingir o limite,
recusar admissão com 429 DEDUPLICATION_LIMIT sem execução. Guardar somente id,
hash do envelope e status de admissão, nunca resposta acadêmica para replay.
Id repetido, com payload igual ou diferente, retorna 409 DUPLICATE_TURN.
Expiração/logout remove o registro junto da thread; não restabelece um ID em
outra sessão como autorização. Corridas, contratos e limites exigem testes no
gate web; os mocks estáticos não são prova de implementação desses controles.

## Sessão local e rotas mínimas

Base proposta `/student-agent/v1`, mesmo origin da UI por proxy local; bind
exclusivo em loopback. JSON UTF-8, `Cache-Control: no-store`. CORS desabilitado;
não adicionar `*`. Framework/servidor será confirmado no PR web posterior;
nenhuma dependência é acrescentada neste gate.

| Método/rota proposta | Request | Response |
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
SameSite=Strict, Path=/student-agent/v1, validade máxima proposta 30 min limitada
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

`TurnResult` atual não oferece payload/cards. Na implementação futura, acrescentar
campos opcionais à saída do runtime e exportação estruturada em `TurnEvidence`,
gerados da **mesma evidência usada por render()**, antes da verificação final.
Consumir as mesmas projeções, sem reimplementar resolução/extremos, parsear
`message` ou fazer outra leitura para “completar” o DTO. Tests existentes do
runtime devem continuar passando. Essa mudança precisa do próximo gate.

`DashboardView={contract_version,correlation_id,thread_id,status,presentations:[],choices:[]}`:
usa `query_typed` em `Thread` transitório do mesmo contexto, sem modificar seleção,
revisão ou histórico do chat. Lista ofertas; só lê avaliações após selection
explícita. Cada presentation usa a evidência de sua consulta; não promete snapshot
atômico entre consultas. Revalida a sessão antes de entregar o conjunto. Sem
paginação completa, não oferece escolha definitiva/extremos; mostra PARTIAL.

## Concorrência, revogação e erros

Registro local em memória, sem ORM/SQL no agente, sem persistência de transcript.
Máximo proposto: 4 threads/sessão, TTL 30 min, último estado/5 turns conforme
budget do runtime; expires_at não ultrapassa a sessão. Reinício invalida tudo.
`Thread` pertence ao nonce de sessão/contexto; logout/troca de contexto invalida
threads, seleção, decisões e buffers. ID de thread alheio/desconhecido → mesmo 404.

Uma operação mutável em voo por thread, incluindo pending decision. Lock por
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
| 403 | ACCESS_DENIED ou ORIGIN_DENIED; sem detalhe de identidade |
| 404 | NOT_FOUND; thread alheio e desconhecido indistinguíveis; seleção desconhecida não amplia leitura |
| 409 | THREAD_BUSY, STALE_REVISION, DUPLICATE_TURN, STALE_DECISION, SESSION_CONTEXT_REQUIRED, THREAD_LIMIT |
| 413 / 422 | PAYLOAD_TOO_LARGE (proposta 16 KiB) / INVALID_INPUT, sem eco do valor |
| 429 | RATE_LIMITED; sem retry automático ou troca de conta/provedor |
| 502 | INVALID_MODEL_RESPONSE / UPSTREAM_FAILURE, sem resposta bruta |
| 503 / 504 | PROVIDER_NOT_AUTHORIZED ou UNAVAILABLE / TIMEOUT, sem fatos em cache |

Após admissão, falhas usam TurnResponse com presentation null e choices vazias.
Antes de existir thread admitida, erro usa `{contract_version,correlation_id,status,message}`,
sem thread/identidade. Budgets do runtime permanecem; transporte proposto 50 s,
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
O contrato final deverá ter validação DTO compartilhada/JSON Schema derivado de
Pydantic e testes bidirecionais dos mesmos mocks, antes de integrar a UI.
