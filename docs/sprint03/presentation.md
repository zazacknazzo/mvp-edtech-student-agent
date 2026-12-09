# Gate 03 — apresentação acadêmica estruturada

Implementação da [ordem do orquestrador](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/9#issuecomment-7558821426).
O contrato web v0 aprovado continua proposto; este gate entrega sua camada de
**dados**, sem servidor ou autoridade de sessão/decisão.

## Consumo Python compatível

```python
runtime = Runtime(model, executor, source_coverage="unknown", presentation_bytes=64_000)
result = await runtime.query_typed(thread, context, intent=intent, include_presentation=True)
content = turn_content(result).model_dump(mode="json")
```

Importar `turn_content` de `student_agent.presentation`. Sem `include_presentation`,
os mesmos status/textos/comportamentos Python continuam; os campos adicionados
`TurnResult.presentation=None` e `choices=()` permanecem vazios. A opção também
existe em `respond` para consumidores experimentais: não habilita um provider.
Nessa modalidade, novos fatos acadêmicos não são acrescentados ao Thread. A via
tipada continua guardando somente seletores, sem transcript ou notas.

`TurnEvidence` reutiliza a projeção que alimenta o renderer. Não faz nova leitura,
resolução, cálculo de extremo ou interpretação do texto. DTOs de subjects e
assessments são discriminados por kind; o último conserva `score_extrema` da
tool. Intervalos e campos de resultado compartilham os validadores do contrato
acadêmico. Zero, estado pending/absent/excused, `results:[]`, escala, peso,
original/recuperação e empates conservam o contrato. Decimais são strings exatas;
retrieved_at conserva inclusive a representação original do timestamp.

`source_coverage` é configuração confiável do runtime, nunca argumento da tool,
modelo ou input web. Usar partial apenas quando a proveniência do cenário o
comprovar (exemplos VS01); sem isso usar unknown. Nenhuma alternativa complete é
aceita. Paginação completa não demonstra completude da fonte. source_updated_at
é sempre null. O texto recebe o aviso de fonte parcial quando essa configuração
for usada junto da apresentação estruturada.

## Escolhas e publicação

Ambiguidade ou referência alterada oferece somente `selection` com refs das
ofertas correntes já resolvidas e os mesmos códigos/nomes mostrados no texto.
Sem escopo, clarification não contém cards. Não se fabricam subdivisões a partir
de frases; não há card de subdivisão gerado neste gate. Coverage partial bloqueia
escolha definitiva e o cálculo existente retorna extremo indisponível. A leitura
seguinte continua revalidando candidatos e nunca amplia uma seleção desconhecida.

Labels e refs são dados não confiáveis. A UI deve usar texto, sem HTML/execução;
nenhum deles deve alimentar o modelo geral. Texto, DTO e cards são construídos
antes da última verificação do gateway; todos passam pelo mesmo gate final de
autorização e prazo. Erro, revogação ou budget retorna presentation null e choices
vazias. Cancelamento externo propaga CancelledError sem retornar TurnResult;
mesmo se o transporte o suprimir, o runtime bloqueia publicação por cancelamento
pendente ou prazo excedido. Nenhum payload fica armazenado no Thread.

`presentation_bytes=64_000` limita os bytes UTF-8 de
`json.dumps({presentation,choices}, ensure_ascii=False)`, incluindo delimitadores.
Igual ao limite é permitido; acima resulta PRESENTATION_BUDGET sem fatos/cards.
O orçamento de texto existente continua separado. Não equivale ao futuro limite
de request HTTP de 16 KiB ou a limites globais de sessão/memória.

## Mapeamento explícito para v0

`turn_content` entrega somente mode/status/message/presentation/choices/telemetry.
Não constrói contract_version, correlation_id, thread_id, revision ou decision.
A futura camada web acrescentará esses campos e revalidará antes de publicar.
`WEB_STATUS_HTTP` documenta o mapeamento HTTP futuro, sem abrir endpoints.

| Origem | Conteúdo v0 |
| --- | --- |
| SUCCESS/PARTIAL acadêmico | mode typed; apresentação da evidência corrente |
| CLARIFICATION_REQUIRED, inclusive INTENT_REQUIRED | mode clarification; sem apresentação; cards só após candidatos autorizados |
| UNSUPPORTED_TARGET/UNSUPPORTED_OPERATION | mode unsupported; sem fatos/cards |
| general e PROVIDER_NOT_AUTHORIZED | mode general (usar requested_mode="general" quando kind interno é error); sem fatos/cards |
| INVALID_INTENT | INVALID_INPUT, sem dados |
| AUTH_REQUIRED/ACCESS_DENIED/NOT_FOUND/INVALID_INPUT/RATE_LIMITED/INVALID_MODEL_RESPONSE/UNAVAILABLE/TIMEOUT | código conservado, sem dados |
| Qualquer outro status interno, inclusive budgets, CANCELLED, INCONSISTENT_DATA | UPSTREAM_FAILURE, sem dados, conforme fallback do contrato v0 |

O mapper não consome decisões nem confirma leitura. A pendência offline atual
continua de uso único e sem execução antes do aceite, coberta pelos testes
anteriores. Decisão web, ID, revision, TTL, vínculo à sessão, deduplicação, limites,
lock, logout e revalidação da opção antes da execução/publicação pertencem ao
Gate 04. Este conteúdo não permite replay de uma resposta como autorização.

## Schemas, exemplos e mocks

```bash
python -m scripts.eval_presentation
```

Gera em artifacts/sprint03-presentation três schemas derivados dos DTOs Pydantic,
oito exemplos e a matriz dos nove mocks examinados. Cópias revisáveis:
[schemas](../../evidence/sprint03-presentation/schemas.json),
[exemplos A/B e clarification](../../evidence/sprint03-presentation/examples.json),
[matriz](../../evidence/sprint03-presentation/mock_validation.json).
A validação executa os DTOs que geram esses schemas; validadores semânticos
Pydantic complementam as restrições representáveis em JSON Schema.

| Mock existente | Validado neste gate |
| --- | --- |
| dev-login | Sem campos desta camada; sessão/login adiados |
| create-thread | Sem campos desta camada; thread/revision/TTL adiados |
| dashboard-subjects | AcademicPresentation subjects |
| typed-assessments-a | AcademicPresentation assessments + TurnContent |
| confirm-personal-intent | ChoiceCard confirm_intent + TurnContent |
| choose-current-offering | ChoiceCard selection + TurnContent |
| third-party-denied | TurnContent |
| revoked-session | Erro pré-admissão/sessão adiado |
| general-not-authorized | TurnContent |

São duas apresentações, dois cards e cinco conteúdos de turno validados, com
round-trip dos campos aplicáveis. Não são nove envelopes HTTP completos nem
prova de autenticação, socket, concorrência ou decisão implementada. Os mocks
congelados não foram alterados. Integração de dashboard/session permanece futura.
