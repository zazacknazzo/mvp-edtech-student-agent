# Preparação da Vertical Slice — 09/12/2026

**Snapshot histórico da preparação.** A execução posterior, autorizada pela
ordem final, está no [relatório independente](vertical-slice-independent-2026-12-09.md):
PR #5 integrado, PostgreSQL 17/HTTP real, `1 passed in 10.90s`, zero modelo e
teardown concluído. Os bloqueios de ambiente descritos abaixo pertencem à etapa
anterior; confirmação formal dos responsáveis permanece separada.

Entrega para revisão da [ordem aprovada](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/3#issuecomment-7537200562).
Coordenação: [issue #4](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4).

## Resultado

Via `Runtime.query_typed` implementada: consultas pessoais existentes executam
sem `Model.generate`, com seleção atual, contexto/gateway, projeção e renderer
reutilizados. Testes com modelo que lança se invocado. Preparados duas exportações
v1, respostas esperadas autorais de dois alunos na mesma avaliação, eval do
consumidor HTTP sem sockets e [roteiro de integração](../docs/vertical-slice.md).

**Preparação offline validada; integração JSON → importador → PostgreSQL → API
real ainda não executada por este agente.** A entrega de Kleber foi localizada
no PR #33, head `991ad5ab7a8ea93264a16c66764017b433d0ad1b`, mas permanece
candidata com dependências fora da main. Confirmação conjunta e autorização da
base descartável são pendências expressas, registradas na issue #4.

## Merge autorizado

PR #3 integrado no merge [`eacb73a47542cbad2c9a0541f03e6592466c0939`](https://github.com/zazacknazzo/mvp-edtech-student-agent/commit/eacb73a47542cbad2c9a0541f03e6592466c0939).
Head `586f5d3d0bed6b79a185fe30791f795da8665890` e base
`843cfc44d1b86ee3bb884847fa2ba309d47f6e7a` reconfirmados, árvore limpa e
checks 3.12/3.14 verdes no [run 48202753641](https://github.com/zazacknazzo/mvp-edtech-student-agent/actions/runs/48202753641).
Sem mudança não revisada antes do merge. [Checkpoint na issue #2](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/2#issuecomment-7537691130).
Nova implementação em branch `feat/typed-student-vertical-slice`, a partir desse merge.

## Achados e tratamento

| Prioridade | Achado | Tratamento/evidência |
| --- | --- | --- |
| P0 da integração | Extração não identifica aluno; nomes e diário não autorizam associação | Fixture com nomes iguais/mesmo diário, matrículas autorizadas distintas; scope revisado do operador, nunca inferido; confirmação #4 |
| P0 da integração | Idempotência e isolamento de persistência exigem backend/PostgreSQL | Roteiro para dry-run, dois alunos, reimportação, rollback e negativas; não substituído por mock |
| P1 do consumidor | Consulta acadêmica tipada dependia de geração no loop experimental | Entrada pública `query_typed`; zero inferências, sem fallback |
| P1 do consumidor | Recorte antigo ou ambíguo pode publicar fato indevido | `TurnEvidence` compartilhado, releitura por turno, confirmação, filtros e recusa de mudança entre leituras |
| P1 do contrato | Cobertura completa de paginação não é cobertura completa SUAP | Proveniência parcial mantida no manifesto/relatório; API v1 não transporta essa informação |
| P1 da integração | Importador candidato recusa recuperação sem parent mapping e correção divergente | Não inventar mapeamento ou atualização; recuperação/mudança de nota verificadas no consumidor offline |

## Mudanças por finalidade

- `runtime.py`: entrada tipada com as duas tools, timeout/budget, revalidação antes
  da publicação, erros seguros e telemetria de zero inferência; guarda só seletores.
- `grounding.py`: centraliza a checagem da oferta/subdivisão entre leituras para
  compartilhar a mesma invariante nas vias tipada e experimental. Sem regra
  acadêmica ou privilégio novo.
- `test_typed_query.py`: 17 testes públicos com modelo proibido, incluindo cinco
  operações, intenção/alvo, ambiguidade, bimestre, mudança/falha de nota, parcialidade,
  zero/estados, falta de resultado, recuperação, escalas/empates, contexto, revogação,
  deadline, budget, dados maliciosos e conversa geral isolada.
- `test_typed_http_offline.py` e `eval_typed_offline.py`: duas sessões com respostas
  fixas e oito casos de consumidor; manifesto e hashes, zero modelo. Não implementam
  importação, SQL, autenticação ou autorização de backend.
- Fixtures: duas exportações no contrato v1 e duas projeções esperadas autorais,
  mesmas avaliações e resultados próprios distintos. IDs somente ilustrativos.
- CI: acrescenta o harness tipado à matriz 3.12/3.14; dependências de produção e
  adapters inalterados. Docs/README/handoff apontam contrato, roteiro e bloqueios.

## Verificação executada

| Verificação | Resultado local | Evidência |
| --- | --- | --- |
| Base integrada antes da mudança | 97/97 testes | [baseline](../evidence/vertical-slice/baseline-tests.txt) |
| TDD da entrada pública ausente | 17 testes, 25 erros esperados incluindo subcasos | [red](../evidence/vertical-slice/tdd-red.txt) |
| Testes da nova entrada | 17/17 | [green](../evidence/vertical-slice/tdd-green.txt) |
| Suíte completa | 116/116, Python 3.14.7 | [log](../evidence/vertical-slice/tests.txt) |
| Harness experimental preservado | 40/40, sem falhas críticas | [resumo](../evidence/vertical-slice/experimental-harness.txt) |
| Consumidor HTTP com MockTransport | 8/8, zero chamadas/tokens de modelo | [casos/respostas/hashes](../evidence/vertical-slice/typed-offline.json) |
| Exportações A/B no schema publicado | 2/2 | [validação](../evidence/vertical-slice/schema-validation.json) |
| Dependências e whitespace | pip check e diff check aprovados | [pip](../evidence/vertical-slice/pip-check.txt), [verificação](../evidence/vertical-slice/verification.json) |

O schema externo foi copiado semanticamente com formatação JSON para evidência,
fixado no SHA `1702095`; validação com `jsonschema 4.26.0` e checagem de formatos.
Não executa os validadores adicionais de `AcademicImport`, mapeamento ou banco.
`jsonschema` foi usado só na verificação local, sem nova dependência de produção.
CI e SHAs publicados serão registrados no PR e na issue #2, após a execução remota.

Durante a autoria dos testes, um caso inicialmente supunha escala incomparável
apenas pela existência de avaliação pendente com outro máximo; isso não torna
os resultados **avaliados** incomparáveis. O teste passou a fornecer dois resultados
avaliados em escalas distintas. A preparação do empate também alterava por engano
um resultado de outra oferta acima do máximo; foi corrigida para a avaliação de
Física. [Falha de autoria preservada](../evidence/vertical-slice/test-fixture-correction.txt).
Não se afrouxaram regras da projeção para fazer esses testes passarem.

## Limites e próximo gate

Todos os fatos publicados são fictícios. Nenhum SUAP real, dado privado,
credencial utilizável, provider live ou crédito foi acessado/consumido. A instalação
de dependências serviu apenas à suíte offline. O repositório original foi somente
lido; nenhuma branch, PR ou issue dele foi modificada/encerrada.

O mock verifica que o consumidor respeita respostas de sessões distintas e
recusa contextos/respostas revogadas; **não comprova que o servidor autoriza**.
Nenhuma evidência de idempotência real é declarada nesta entrega. Leituras não
atômicas, atualização desconhecida da fonte e lacuna de proveniência da API
permanecem explícitas. A via tipada não mede compreensão espontânea nem substitui
a demonstração conversacional, Gemini ou aceite P0/live. O loop experimental,
o cap pós-usage e a necessidade de autorização live posterior permanecem.

Próximo passo: revisar este PR, confirmar contrato e revisão com Kleber/Rafael
na issue #4 e autorizar a base descartável identificada. Então executar o roteiro
contra a implementação entregue, publicar evidências independentes e submeter
o resultado ao orquestrador. Nenhum merge do novo trabalho é antecipado.
