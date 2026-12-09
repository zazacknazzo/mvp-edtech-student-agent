# Gate 02 — relatório para revisão do orquestrador

Ordem: [issue #2](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/2).
Base auditada: `843cfc44d1b86ee3bb884847fa2ba309d47f6e7a`.
Branch: `fix/student-agent-grounding-gate`. Escopo: frente do Isaac.
**Candidata determinística; aceite live e P0 pendentes. Sem merge.**

## 1. Diagnóstico inicial

A base tinha 45 testes verdes e boas barreiras de contrato, contexto, allowlist,
protocolo manual e falha segura. O runtime, porém, aceitava qualquer texto STOP
não vazio como SUCCESS. Isso não provava frescor, escolha correta de oferta ou
ausência de regras inventadas. As evidências v3/v4 confirmavam essa diferença
entre conclusão técnica e aceite factual.

Foram lidos AGENTS, README, CONTEXT, HANDOFF, contrato v1/proveniência e a ordem
#2; os contratos/limites de origem foram reconferidos nas issues pertinentes
[#22](https://github.com/FaellEmiliano/MVP-Projeto/issues/22),
[#24](https://github.com/FaellEmiliano/MVP-Projeto/issues/24),
[#25](https://github.com/FaellEmiliano/MVP-Projeto/issues/25),
[#26](https://github.com/FaellEmiliano/MVP-Projeto/issues/26) e
[#27](https://github.com/FaellEmiliano/MVP-Projeto/issues/27).
Não há diretório de ADRs neste recorte independente. O contrato externo fixado
continua em `44b0931850d053211aa75904b12fbc6f7a386917`.

Git foi conferido antes das mudanças: main limpo na base auditada; branch própria
criada a partir dela. O repositório original não foi modificado nesta execução.

## 2. Achados e severidades

| Achado na base | Severidade | Tratamento e limite |
|---|---|---|
| Texto pessoal sem consulta atual era SUCCESS; follow-up podia usar nota antiga | P0 | Intenção tipada, evidência por turno, consultas atuais e renderização determinística; sem evidência, GROUNDING_REQUIRED |
| Oferta ambígua podia ser presumida e recuperação receber regra inventada | P0 | Resolução atual/seleção explícita no runtime; interrompe antes de avaliações; fatos/regras não vêm da prosa da LLM |
| Groq descartava completion sem breakdown; sem cap cumulativo e 429 genérico | P1 | Completion preservado, UNKNOWN explícito, totais acumulados, cap configurável e RATE_LIMITED sem retry |
| Dados podiam ser enviados ao provedor após revogação entre tools/rodadas | P1 | Verify imediatamente antes de cada envio e antes da publicação; teste de revogação bloqueia o segundo envio |
| Listagem começava com INVALID_ARGUMENT nos registros históricos | P1 | Vazio reproduzido; null/omissão válidos, vazio/whitespace/tipo/extra inválidos; schema alinhado sem afrouxar Pydantic. Causa histórica não é demonstrável sem os argumentos antigos |
| Após refresh inválido no mesmo turno, evidência anterior ainda podia ser publicada | P1, encontrado no segundo ciclo | Invalidação antes da nova tentativa, testada com nota antiga deliberada |
| Follow-up isolado precisava orientar o modelo sem reenviar fatos anteriores | P1 funcional, encontrado no terceiro ciclo | Operação/seletores atuais no input; teste exige ausência de nota/identidade anterior |
| Tool cancelada não deixava evento de término | P2 | Evento sanitizado em finally, com CANCELLED/TIMEOUT e contagem lógica |

Essas correções não declaram P0 aprovado. O modo geral é uma fronteira explícita
do consumidor, e a sessão HTTP não oferece atomicidade entre verify/envio/páginas.

## 3. Arquivos e justificativas

| Arquivos | Alteração |
|---|---|
| `contracts.py`, `grounding.py` | TurnIntent estrito, seletores sem fatos, resolução de candidatos, evidência atual e renderer acadêmico |
| `runtime.py` | Valida intenção/recorte, controla resolução/execução, descarta prosa acadêmica, isola históricos, revalida cada envio e limita tokens/chamadas/deadline |
| `gemini.py`, `groq.py` | Mantêm Model/loop manual; 429 seguro; completion/breakdown corretos; schema JSON compatível compartilhado |
| `tools.py` | Somente declarações/normalização de JSON Schema: query nullable e limites, propriedades extras proibidas. Sem mudança no cálculo/projeção/extremos |
| `main.py`, `.env.example` | Comandos explícitos e TURN_TOKEN_LIMIT; sem roteador de palavras-chave |
| `tests/test_grounding_gate.py` | Regressões pelo contrato público com LLM deliberadamente incorreta e fonte mutável |
| `tests/test_gemini.py`, `tests/test_groq.py` | SDK/transporte controlado, 429, usage e schema; IDs/assinaturas preservados |
| `tests/test_agent.py`, `tests/test_regressions.py` | Adaptação explícita dos cenários antigos ao contrato de intenção/frescor |
| `tests/test_offline_eval.py` | Oráculo rejeita falso SUCCESS; harness sem socket/HTTP; opt-in live e contrato da CLI |
| `scripts/eval_offline.py`, CI | Harness adversarial reproduzível e execução offline nas duas versões de Python |
| `scripts/demo_gemini.py`, `scripts/demo_groq.py` | Anotação das seis intenções e bloqueio de execução sem opt-in futuro; não executados live |
| READMEs, HANDOFF, este relatório, `evidence/gate02/` | Contrato, riscos, reprodução, logs sanitizados e evidências desta candidata |

Não se alteraram gateway, DTOs externos, fixture original, backend ou requisitos
de dependências. As duas tools e a abstração Model foram mantidas; não há SQL,
RAG, OCR, frontend, roteamento sofisticado ou fallback de provedor.

## 4. Testes e evidência determinística

- Baseline: 45/45 antes das mudanças.
- Primeiro red: 15 regressões novas, 14 falhas na base; a revalidação final já
  bloqueava um dos cenários de revogação. [Log](../evidence/gate02/tdd-initial-red.txt).
- Segundo red: 26 regressões, duas falhas novas (refresh inválido/cancelamento).
  [Log](../evidence/gate02/tdd-refresh-red.txt).
- Terceiro red: uma falha reproduzida de seletor ausente no follow-up.
  [Log](../evidence/gate02/tdd-selectors-red.txt).
- Final local: **83/83 testes**, Python 3.14.7. [Log](../evidence/gate02/unittest.txt).
  `pip check`: **No broken requirements found**. [Ambiente](../evidence/gate02/verification.json).
- 45 nomes/cenários existentes preservados; 38 testes adicionados. Comparação
  AST com a base não encontrou teste removido. `git diff --check` passou.
- CI: matriz Python 3.12/3.14 inclui suíte, pip check e harness. Os checks do PR
  identificam os resultados e o SHA efetivamente executado; o comentário final
  na issue #2 liga o PR e essas execuções.

Alterações justificadas nas expectativas antigas: fakes passaram a declarar usage
controlado e os consumidores a declarar intenção; follow-up usa quatro leituras
em dois turnos, em vez de três, por resolver novamente a oferta; chamadas inválidas
sem evidência terminam GROUNDING_REQUIRED, substituindo o falso SUCCESS; a checagem
final de deadline considera a revalidação adicional; assinaturas gerais continuam
entre turnos gerais, e assinaturas/call IDs acadêmicos são preservados no loop
atual sem reenviar fatos acadêmicos antigos. Não se retiraram testes de identidade,
paginação, estados, vigência, Decimal, timeout, protocolo ou sanitização.

O [harness offline](../scripts/eval_offline.py) tem **25 casos aprovados offline**:
as seis perguntas originais na mesma sessão e cenários regressivos de frescor,
falha, ambiguidade nova, recuperação, empates, escalas, parcialidade, injeção,
revogação, isolamento, schema, tokens/usage e 429. Sua
[saída publicada](../evidence/gate02/offline-eval.json) inclui critérios por caso,
scripts adversariais, versões/configuração, hash de código e fixture, variantes,
tools, contadores, usage, latência, status técnico e aceite independente.
O oráculo tem teste negativo: nota inventada com status SUCCESS reprova.

Para reproduzir sem credenciais/rede:

```bash
python -m pip install -r student_agent/requirements.txt
python -m pip check
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline --output artifacts/gate02-offline.json
```

O hash dos fontes determina o código avaliado. A evidência informa seu commit de
implementação; o commit posterior adiciona os resultados. Relógio, latência e
UUIDs não são comparáveis bit a bit. Usage do harness é estipulado, não consumo
medido de um provedor. O relógio retrieved_at da fixture também é fixo.

## 5. Execução real

**Nenhuma chamada real nova a Gemini/Groq**, nenhum crédito usado nesta ordem e
nenhum dado acadêmico real. Não se leram credenciais para os testes/harness.
Aceite live fica `PENDING_NOT_EXECUTED`, P0 `PENDING_ORCHESTRATOR`.
Transporte HTTP controlado do SDK não equivale a endpoint live.

Os arquivos originais v3/v4 e as demais evidências históricas foram preservados
byte a byte; hashes comparados com `843cfc4` constam da verificação. V3 continua
reprovada; v4 continua parcial. Não se reapresentam mocks como revalidação real.

## 6. Bloqueios e limites

- Intenção/escolha são fornecidas por aplicação confiável. A CLI agora exige
  comando; uma pergunta pessoal classificada incorretamente como general não
  tem validação factual pessoal. General não é fallback para NLU desconhecida.
- Fatos acadêmicos são respostas determinísticas, com menor flexibilidade de
  linguagem. A LLM ainda precisa propor as consultas; pode falhar/abster-se.
- Revalidação não elimina janela de corrida entre identidade/envio/leitura, nem
  cria snapshot entre páginas. Consumidor HTTP precisa de sessão exclusiva.
- Novo lookup não prova atualização da origem; partial implica abstenção ou
  aviso. Não se conhece regra oficial de média/aprovação/substituição.
- Cap de tokens é verificado após usage e antes da continuação/publicação.
  Uma requisição já enviada pode ultrapassar o cap; não é teto financeiro duro.
  Custo permanece UNKNOWN; é preciso política de pré-reserva, preço versionado
  e teto da conta/provedor antes de live. Não se inventaram preços.
- Modelos/SDK/config herdados não tiveram elegibilidade/disponibilidade live
  confirmada nesta ordem. Groq segue experimental; Gemini é o requisito original.
- A causa do INVALID_ARGUMENT histórico continua desconhecida; vazio é uma
  reprodução controlada, não uma atribuição retrospectiva.
- Evidência offline não mede qualidade pedagógica, latência/tokens de inferência,
  aceitação do schema pelo serviço, nem robustez universal de LLM real.

## 7. Critérios atendidos e pendentes

| Critério da ordem | Evidência / situação |
|---|---|
| Branch própria, leitura de contratos, diagnóstico e TDD | Atendido; logs e checkpoints na issue #1 |
| Grounding, escolha, frescor e regras verificáveis | Cobertos por estado/renderer e regressões; sujeitos à fronteira de intenção descrita |
| 45 testes preservados e novos verdes | 83/83 local; matriz 3.12/3.14 verificada pelos checks do PR |
| Tokens, completion, UNKNOWN, 429, limites e segurança de eventos | Cobertos por testes de runtime e dos dois adapters |
| Harness reproduzível com as seis perguntas e regressões | 25/25 offline; nenhum aceite live implícito |
| Evidências v3/v4 preservadas e ausência de segredos/dados reais | Hashes e varredura em verification.json; sem novas credenciais |
| PR, evidências e relatório publicados | Links/SHA no comentário de conclusão da issue #2 |
| Merge, aceite P0 e próximo escopo | Pendentes de aprovação do orquestrador; não executados |

## 8. Recomendação

Revisar o PR, em especial o contrato de intenção explícita, o renderer e a semântica
do orçamento. Após decisão do orquestrador, confirmar elegibilidade do provedor e
autorizar um orçamento para eval live com a mesma fixture/critérios. Somente depois
desse gate, coordenar com Kleber a integração sintética. Não avançar por inferência
a produção, PostgreSQL real ou encerramento de issues de origem.
