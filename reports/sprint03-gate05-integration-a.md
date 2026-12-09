# Gate 05-A — consumidor/proxy sintético entregue para revisão

Atualização limitada do PR #12: [correção do bookkeeping de timeout após admissão](pr12-timeout-delta.md).
O relatório e a evidência abaixo preservam o snapshot 05-A anterior a esse delta.

Cumprida a parte executável da [ordem do orquestrador](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/11#issuecomment-7560769467).
**05-A pronta para revisão; 05-B BLOCKED_UPSTREAM / BLOCKED_FRONTEND.** Não há
aceite de Gate 05 nem execução do backend/PG ou frontend de Kaique nesta entrega.

## Base e rastreabilidade

PR #11 reconfirmado OPEN/mergeable, head `03889ee3b9c50ae22ea590b3f061943137ed5f69`,
base `f87cd981bc62b100e8a04ccbc0a1964f1dde46d0`, quatro checks concluídos com
success em Python 3.12/3.14 (push/PR, run de PR 48367355261). Merge exclusivo,
com expected_head_sha, resultou em **`7410b4122a1247c468f02ed8380e0d656bf00e14`**;
[registro na #7](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7563608210).
Nova branch `feat/sprint03-integration-handoff` criada dessa main consolidada.

**Código testado: `338da19c581192da852718e93aaa6470f29e0506`, árvore limpa durante
os testes.** Os commits posteriores publicam somente este relatório/evidências.
[Hashes dos 54 arquivos Python/requirements e preservação de 111 arquivos](../evidence/sprint03-integration-a/verification.json).
Nenhum arquivo da origem foi alterado ou mergeado. Corpus, DTOs, mocks e provas
anteriores permanecem iguais à base. As nove raízes de schema geradas são
integralmente iguais às publicadas no Gate 04; contract_version v0 preservada.

## Handoff concreto

[Comandos, contas, contrato, proxy, erros e teardown](../docs/sprint03/integration-local.md).

```text
Chrome fetch same-origin (probe, sem UI de produto)
  → proxy loopback (Host/Origin/Cookie preservados, sem retries/CORS)
  → Student Agent HTTP loopback, origin externo configurado
  → DevAuth / Academic API sintéticos via MockTransport
```

Launcher agora aceita `--origin` externo literal loopback, distinto do bind
`--host/--port`. Exemplo manual: agente em 127.0.0.1:8765, origin externo
http://127.0.0.1:5173; proxy em 127.0.0.1:5173 encaminha somente o namespace do
agente. Nenhum destino arbitrário recebido de request ou backend externo.
O proxy não serve UI/assets. Kaique pode substituí-lo pelo proxy do próprio
frontend preservando a mesma authority (exemplo de configuração no handoff).

O consumidor deve validar JSON/versão, controlar revision/decision/choices,
mostrar labels como texto, preservar omissão/null, usar no-store e limpar dados
na troca de sessão. Tratamento explícito de 401/403/404/409/429/503 e demais erros;
sem replay ou tentativa oculta. A amostra de browser descarta seu estado antes
da troca, mas **não comprova** implementação desses requisitos no frontend real.

O cartão pessoal usa o label já existente do accept para mostrar operação,
consulta/oferta efetiva e período. `TurnEvidence` calcula os seletores com as
mesmas regras do runtime, sem nova leitura acadêmica ou lookup de nomes/refs.
Omissão herda quando aplicável; null limpa explicitamente; nova oferta/consulta
limpa herança; oferta ausente fica indeterminada. Nenhuma extensão de DTO foi
implementada, portanto não foi necessário modificar contrato antes de alinhamento.
[Comunicação para Kaique/Kleber](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7563652865).
A UI renderiza o label integralmente, sem extrair parâmetros de prosa. Qualquer
extensão futura de DTO exige alinhamento prévio com Kaique e revisão de versão.
Confirmação continua de uso único e rejeita alteração de recorte no aceite.

Prazo absoluto revalidado depois da execução limitada, serialização e antes da
publicação síncrona do turno; também no wire, login/logout e response.start.
Login tardio é retirado do registro e tem revogação remota agendada. Logout
invalida localmente antes de I/O e respeita o prazo comum. Timeout não entrega
cookie de login, dados ou cards. Revisão já publicada antes do prazo pode exigir
reconciliação se a entrega falhar depois; não há garantia distribuída de entrega
ou retirada de bytes já enviados.

## Comandos e resultados brutos

Python local 3.14.7, venv dedicada; Chrome **158.0.8127.108**, controlado por
Playwright **1.57.0** opcional. O script usa o executável instalado explicitamente,
sem download de browser. [Versões/pacotes](../evidence/sprint03-integration-a/environment.json).

```bash
python -m pip install -r student_agent/requirements-browser.txt
python -m pip check
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
python -m scripts.eval_router
python -m scripts.eval_presentation
python -m scripts.eval_web
python -m scripts.eval_integration --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
```

| Verificação | Resultado / evidência |
| --- | --- |
| Suíte | **213/213**, 203 anteriores + 10 novos, 10,542 s; [log](../evidence/sprint03-integration-a/final-unittest.log) |
| Runtime offline experimental | **40/40**, zero falhas críticas/funcionais; [log](../evidence/sprint03-integration-a/final-eval-offline.log) |
| Consumidor HTTP offline anterior | **8/8**, zero modelo; [log](../evidence/sprint03-integration-a/final-eval-typed.log) |
| Router congelado | **120/120 modos**, 119/120 alvos, 115/120 campos completos; cinco divergências auxiliares preservadas, zero críticas; [JSON completo](../evidence/sprint03-integration-a/router-eval.json) |
| Controles | **30/30**, model_calls=0; mesmo corpus, sem alegar holdout/generalização |
| Apresentação anterior | **3 schemas/8 exemplos/9 mocks**; [log](../evidence/sprint03-integration-a/final-eval-presentation.log) |
| Web | **9 schemas/9 mocks/9 exemplos TCP**, schemas iguais a Gate 04; [log](../evidence/sprint03-integration-a/final-eval-web.log), [envelopes novos](../evidence/sprint03-integration-a/web-examples.json) |
| Browser → proxy → agente | **20 requisições**, zero modelo, HttpOnly, A/B/choice/logout; [resultado bruto](../evidence/sprint03-integration-a/browser-proxy.json), [log](../evidence/sprint03-integration-a/final-browser-proxy.log) |
| Dependências | pip check OK; [log](../evidence/sprint03-integration-a/final-pip-check.log) |

Os sete testes de IntegrationEdges cobrem cartão por HTTP e sem leitura prévia,
follow-up, omissão/null, mudança de recorte, oferta indeterminada, recusa de alterar
recorte/uso único e prazo controlado na publicação, serialização de dashboard/login,
resultado tardio de login, response.start e logout. O relógio é controlado nas
bordas exatas; nenhum sleep decide sucesso. Três testes de proxy cobrem autoridade,
isolamento de cookies/sessões, status e concorrência turn/dashboard por Events,
sem leitura/revisão extra ou retry. Os testes anteriores de processos/socket,
revogação/cancelamento suprimido, limites e TTL continuam na suíte de 213.

## Matriz: o que realmente rodou

| Fluxo | 05-A executado | 05-B requerido, não executado |
| --- | --- | --- |
| Login/dev-auth | Cookie real de browser; dev-auth sintético injetado | dev-auth HTTP do backend fixado |
| A/B | Browser confere A zero e B 9.50; resultados isolados, refs compartilhadas da fixture | Importação/seed, A 0/8.50, B 9.50/2.25 e mínimos 0/2.25 no backend/PG |
| Typed/text/confirm | Browser e testes TCP; label efetivo; zero leitura antes de confirmar | Novo caminho HTTP entre os serviços reais |
| Choice | Browser em synthetic-ambiguous (ano separado de A/B) | Fixture separada apropriada, sem exigir ambiguidade inexistente em A/B |
| Dashboard/concorrência | Browser dashboard, proxy 409 THREAD_BUSY sem leitura/replay extra | Consumidor/UI real com backend |
| Falhas/revogação | 401/403/404/409/429/503 via proxy, logout/isolation; demais falhas nas regressões | Falhas/revogação no backend real e UI |
| Cobertura | DTO/corpus/projeção anterior preservados | Verificar fonte parcial versus paginação real no novo fluxo |
| Frontend | Probe fetch, sem componentes de produto | Frontend real de Kaique em SHA/comando fornecido |
| Persistência | Nenhuma | PostgreSQL novo exclusivo, migrations/importador VS01 pinados |

## Falhas observadas e correções

- [Red inicial](../evidence/sprint03-integration-a/gate05-red.log): cinco testes,
  seis falhas. Label ainda genérico; turno publicava card após o prazo simulado;
  dashboard/login e response.start retornavam 200 e logout 204 após o prazo,
  em vez de 504. Hipóteses confirmadas: faltavam checagens após serialização,
  antes da entrega e limitação comum do logout. Corrigido sem reescrever runtime.
  [Primeiro green dos cinco testes](../evidence/sprint03-integration-a/gate05-green.log);
  final de 213 inclui as duas regressões complementares de escopo/login tardio.
- Durante a correção, uma expectativa nova tentou `payload.subdivision_ref`, que
  não existe, gerando KeyError. Corrigida para `assessments[].subdivision.ref`;
  defeito do teste, não alteração do contrato ou fixture. Esse erro intermediário
  fica registrado aqui; os logs red inicial/green/final têm estados distintos.
- [Red do proxy novo](../evidence/sprint03-integration-a/proxy-cookie-red.log):
  consumidor sem cookie recebia 200 em vez de 401 porque AsyncClient mesclava seu
  cookie jar. O proxy agora constrói Request independente e usa client.send,
  encaminhando somente cookies daquela requisição. Regressão na suíte final.
- `remote_logout_failed` no eval_web ocorre ao tentar revogar token da fixture já
  revogado no cenário de falha, como no gate anterior. Não impede invalidação
  local; logs não incluem conteúdo sensível. Nenhuma falha foi reclassificada
  como execução bem-sucedida de backend/UI.

## Teardown, dependências e limite de entrega

Browser/contexto fechados, ambos servidores e sockets efêmeros encerrados;
probe do proxy confirma porta fechada e nenhuma sessão/token sintético ativo.
O processo separado anterior também passa teardown. Não criamos DB, volume,
container, conta externa ou serviço persistente; nenhuma infraestrutura existente
foi reutilizada/resetada. Logs publicados substituem caminhos locais por marcadores e removem whitespace final.

Origem reconferida por leitura em 09/12/2026: main
`2982e2efd5c7a0b2f49760e45fd60e116aa21e53`; PR #33 OPEN, head
`991ad5ab7a8ea93264a16c66764017b433d0ad1b`, base
`170209546cb571104f15ca8b0c3acac6a4b4852c`. Kleber deve confirmar SHA/API/ambiente;
Rafael deve confirmar mapeamento/proveniência sintética. [Solicitação explícita
na #4](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4#issuecomment-7563628534).
Última conferência das #4/#7 ainda sem resposta desses responsáveis. Frontend de
Kaique sem URL/SHA/comando disponível no checkpoint; solicitação publicada na #7.
**confirmed_with_owners=false; 05-B BLOCKED_UPSTREAM / BLOCKED_FRONTEND.**

VS01 permanece prova histórica separada, congelada; não foi reexecutada para
simular o novo fluxo. Não implementamos opção de transporte real antes das
condições de 05-B. Sem dados reais, chaves/chamadas de LLM, gasto, alteração de
provider, origem/PR33, produção, P0/live, RAG/WebLLM ou Gate 06.

**Parar para revisão neste PR. Não mergear automaticamente nem declarar Gate 05 aceito.**
