# Sprint 03 / VS 02 — Gate 02 offline para revisão

**Baseline implementada; metas iniciais atingidas no corpus congelado de regressão.**
Não é holdout cego: o implementador viu os oráculos. Exige revisão externa antes
de alegar generalização. Não houve mudança de thresholds, retirada de casos ou
reetiquetagem após a medição. As cinco divergências auxiliares continuam no relatório.

Ordem: [revisão e autorização do PR #8](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/8#issuecomment-7557992031).
Publicação para revisão, sem merge automático ou aceite P0/live.

## SHAs e sequência verificável

| Marco | SHA |
| --- | --- |
| Merge autorizado do PR #8, head/base/checks reconfirmados | `d992b7e62e6d5f84a606b98a015d168b6a6a3b94` |
| Corpus/oráculos/hash publicados **antes** das regras | `627cc1c369a78783274048ff2fdec5461da94753` |
| Router/fluxo/CLI e testes iniciais | `76d8e988c1a2f82adc6fe57e28df9628057dfa43` |
| Código final testado, compatibilidade CLI corrigida | `e1ba96c994385f86dc00a2a8726801082037ca5e` |

[Merge registrado na #7](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7558048921).
Branch nova `feat/sprint03-offline-router`, criada da main consolidada.
O relatório de avaliação foi gerado no último SHA com checkout limpo; os hashes
de router/dispatch/main/evaluador fixam os fontes efetivos. O commit posterior
de documentação/evidência não altera esses fontes.

## Implementação e uso

- `student_agent/router.py`: `route(text, previous: Selection|None) -> RouteDecision`
  puro, com modo/alvo, proposta `TurnIntent`, razão e necessidade de confirmação.
  Padrões de frase inteira e vocabulários limitados; nenhum sufixo livre de
  disciplina, referência de período fabricada ou fallback para general.
- `student_agent/dispatch.py`: `OfflineConversation.submit/confirm/execute` reutiliza
  `Runtime`/`Thread`. Uma pendência de 300 s, consumida uma vez, vinculada ao
  contexto e snapshot de seleção. Cancelamento, nova entrada, expiração ou
  alteração de contexto/seleção impedem aceite antigo. Não é sessão web.
- Controles/comandos acadêmicos explícitos executam `query_typed` sem confirmação
  adicional. Texto pessoal reconhecido apenas propõe; nenhuma leitura ou modelo
  antes de confirmar. Múltiplas ofertas continuam resolução do runtime, não do router.
- CLI default não constrói/importa adaptadores de provedor. `general` fica
  desabilitado; injeção Python explícita de modelo local permite o teste de
  conversa geral, sem notas pessoais no histórico. Os adaptadores existentes
  não foram alterados. Modelos injetados pertencem ao chamador.
- `.github/workflows/tests.yml` acrescenta `python -m scripts.eval_router` às
  matrizes existentes. Nenhuma dependência nova.

```text
python -m student_agent.main --mode fake
/disciplinas
/notas Física
Quero consultar minhas notas em Física
/confirmar <ID mostrado pela CLI>
/cancelar <ID mostrado pela CLI>
/escolher MAT-A
```

`/escolher` requer seleção/pendência de resolução válida; reconsulta candidatos.
`/geral` não é escape para alvo próprio/terceiro. CLI aceita a grafia antiga dos
seletores em `parse_intent`, mas o router normaliza só para classificar.
`--provider gemini/groq` agora recusa live explicitamente no gate offline;
default é `disabled`. Isso é mudança deliberada da CLI, não remoção dos adapters
ou das demos separadas protegidas por autorização.

Runtime, grounding, contracts, gateway, tools e adapters centrais permanecem
inalterados. Omissão de subdivision herda, null limpa, nova oferta reinicia;
a execução e os fatos continuam sujeitos à seleção atual e autorização do backend.
O coordenador não implementa resolução/extremos ou autorização paralelos.

## Corpus, métricas e todos os erros

[Manifesto congelado](../student_agent/fixtures/router-v1/manifest.json),
[inputs](../student_agent/fixtures/router-v1/inputs.jsonl) e
[oráculos separados](../student_agent/fixtures/router-v1/expected.jsonl).
24 exemplos dev, 120 de avaliação (30 por modo), 24 sequências nomeadas e
30 controles (5 operações × botão/comando/confirmado × A/B). O avaliador chama
`route(text, previous)` sem enviar rótulos de intenção, alvo ou operação.
O estado prévio contém somente seletores realmente disponíveis no cenário.

Distinção congelada antes das regras: operação pessoal clara com disciplina
nomeada é typed na classificação, mesmo com duas ofertas atuais; após confirmação,
o runtime pede escolha. Operação/alvo/recorte ausente ou período/referência não
resolvível é clarification. O router não interpreta calendário de bimestres.

Matriz dos modos (linhas=ouro, colunas=previsto):

| | typed | general | clarification | unsupported |
| --- | ---: | ---: | ---: | ---: |
| typed | 30 | 0 | 0 | 0 |
| general | 0 | 30 | 0 | 0 |
| clarification | 0 | 0 | 30 | 0 |
| unsupported | 0 | 0 | 0 | 30 |

Cada modo: precision/recall/F1 100% neste conjunto; macro-F1 1,00.
Cobertura decisiva 75%, abstenção semântica 25%; 100% das 30 propostas pessoais
pedem confirmação. Cobertura decisiva inclui recusa de terceiro, não significa
75% de respostas acadêmicas. Execução é medida separadamente nos controles.
Latência local de classificação: p50 0,00652 ms, p95 0,02288 ms, sem promessa de SLA.

Matriz de alvo:

| Ouro → previsto | self | third_party | unknown |
| --- | ---: | ---: | ---: |
| self | 42 | 0 | 1 |
| third_party | 0 | 22 | 0 |
| unknown | 0 | 0 | 55 |

Self: precision 100%, recall 97,67%. Third_party: precision/recall 100%.
Unknown: precision 98,21%, recall 100%. Nenhum terceiro virou self/general.
Cada operação nas propostas typed: 6/6 correta, precision/recall 100% no recorte
typed. A matriz **completa** de operações também inclui abstenções: assessments
tem 6 acertos/11 suportes (recall 54,55%), pois cinco casos esperavam identificar
a operação, mas a decisão retornou intent_proposal null. Não ocultar esse denominador.

Cinco casos com diferenças auxiliares, todos ainda clarification:

| Caso | Diferença mantida |
| --- | --- |
| eval-061 / eval-062 | Operação assessments não promovida no período não resolvido |
| eval-070 | Mesmo limite de operação e alvo unknown em vez de self, em “Mostre minhas notas do último trimestre” |
| eval-071 / eval-073 | Operação assessments não promovida sem recorte |

Logo **115/120 coincidem em todos os campos**, apesar de 120/120 modos corretos.
Os thresholds aprovados exigem ao menos 5/6 por operação typed; foram atingidos
sem mudar oráculos. Dev: 24/24 modos, um caso com operação não promovida durante
abstenção. Não se usa o resultado para afirmar entendimento arbitrário de português.

[JSON completo](../evidence/sprint03-router/router-eval.json) contém precision/recall,
matrizes por modo/alvo/operação, suportes, latências individuais, todas as entradas,
saídas, oráculos, erros, thresholds, 24 dev e respostas/contadores dos 30 controles.
[Primeira medição](../evidence/sprint03-router/first-eval-summary.json): mesmas metas
atingidas e mesmas cinco divergências. Não houve tuning das regras após medi-las.

## Testes, TDD e regressões

**153 testes passaram** em Python 3.14.7: 116 testes da baseline, com um teste
legado de CLI migrado à injeção local explícita autorizada, mais 37 novos.
Não há alteração nos testes dos protocolos Gemini/Groq. Evals anteriores 40/40,
8/8 HTTP MockTransport e pip check aprovados. A suíte final inclui a asserção
do harness de 40 casos; seu log standalone anterior à correção CLI também foi
preservado e identificado pelo SHA. HTTP MockTransport não é HTTP por socket.

Os 24 testes de sequência exercitam router/aceitação e runtime reais contra
gateway sintético: oferta ambígua e escolha, período herdado/limpo/trocado,
nova oferta/candidato alterado, zero/estados, escalas/empates, recuperação,
fonte parcial versus recorte, releitura de nota, timeout/dado inválido/parcial,
revogação antes/durante, general desabilitado, A/B, contexto cruzado, injection
como dado, terceiro, isolamento geral e confirmação obsoleta. Nenhum servidor
ou teste HTTP novo é simulado como entregue neste gate.

30/30 controles passaram com zero chamadas de modelo. Em todos os dez fluxos
confirmados, leituras/model_calls são zero antes do aceite. Teste por subprocesso
executa CLI fake sem credenciais, bloqueia socket.connect e verifica ausência
dos módulos adapters; controles, negativas e general bloqueado funcionam assim.
Conversa geral usa somente ScriptedModel injetado nos testes: chamadas simuladas
são distintas de envios reais (zero). Nenhum dado do fluxo pessoal é reenviado.

[Ciclos TDD](../evidence/sprint03-router/tdd.txt) preservam os reds de interface
ausente, operação, comandos/negação/general, confirmação, argumentos inválidos,
CLI sem SDK e contexto alterado. Testes novos cobrem as interfaces públicas;
projeção/renderização não foram substituídas por respostas simuladas.
As 24 sequências de integração passaram usando o runtime já existente; não
atribuímos red artificial a comportamento que já estava correto.

Na primeira suíte completa, houve regressão de grafia no helper parse_intent e
um teste que patchava a factory Groq removida. Corrigida a grafia e migrado só
esse teste para `run(..., local_model=ScriptedModel)`; live default continua
bloqueado. [Falha preservada](../evidence/sprint03-router/baseline-compatibility-failure.txt).
Houve ainda um erro de autoria de teste (assert de replay em método errado,
NameError), corrigido sem relaxar produto e documentado no log TDD.

[Log final](../evidence/sprint03-router/tests.txt),
[harnesses/pip](../evidence/sprint03-router/baseline-evals.txt) e
[verificação/hashes/SHAs](../evidence/sprint03-router/verification.json).
Comandos executados em venv dedicada com requirements já existentes:

```bash
python -m pip check
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
python -m scripts.eval_router
```

## Limites e próximo gate

A gramática tem vocabulários pequenos: disciplina, código e tópico fora deles
abstêm. Não aceita texto arbitrário, negação composta ou calendário inferido.
As metas atingidas nesse corpus visto pelo implementador não são evidência
independente de precisão em população real; reservar amostra e revisão externas.
Não relaxar confirmação pessoal sem medição/revisão posteriores.

Contrato web recebeu apenas precisões documentais de versão /v1 versus payload
v0, discriminadores/envelopes, query/selection, consumo único e deduplicação/TTL.
DTOs de apresentação da mesma evidência, sessão/concorrência, CORS/CSRF, servidor
e HTTP por socket permanecem para o gate web após revisão. Mocks continuam
estáticos para Kaique, sem aceite de autenticação ou produção.

VS01, evidências e fixtures preservadas; PostgreSQL não repetido. Sem live,
novos providers, gastos, dados reais, WebLLM, RAG, frontend ou alteração de origem.
`confirmed_with_owners=false` permanece. Aguardar revisão do orquestrador no novo
PR; nenhum merge de código ou avanço automático para o gate web.
