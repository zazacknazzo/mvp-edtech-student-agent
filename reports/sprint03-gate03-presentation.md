# Sprint 03 / VS 02 — Gate 03: apresentação estruturada

Entrega para revisão do orquestrador, **sem merge automático ou início do Gate 04**.
[Ordem executada](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/9#issuecomment-7558821426).
Somente dados fictícios/offline; `confirmed_with_owners=false` preservado.

## Integração autorizada e SHAs

- PR #9: head `5c2506806fdc2871e8f43a0634faf47247e6bbe6`, base
  `d992b7e62e6d5f84a606b98a015d168b6a6a3b94`; quatro checks reconfirmados success
  em Python 3.12/3.14, sem alteração não revisada.
- Merge exclusivo: `c468f1ebdcd504458810d0171496472c5123fda8`, registrado na
  [issue #7](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7558941822).
  [Checkpoint verificável](../evidence/sprint03-presentation/merge-checkpoint.json).
- Branch nova `feat/sprint03-structured-presentation` da main desse merge.
- Código e testes: `e961d12dec8672b2bfb4e80ecfd7d8308d31ea7d`. Relatório/evidências
  entram em commit seguinte; hashes dos sete arquivos executáveis conferem com
  esse commit em [verification.json](../evidence/sprint03-presentation/verification.json).
  O harness registra source_dirty=true pela documentação/evidência ainda não
  commitada; isso não é apresentado como teste de árvore limpa.

## Implementação e limites

```text
query_typed / respond (include_presentation=True)
  TurnEvidence: evidência corrente que já alimenta o renderer
    projeção validada → DTO subjects ou assessments
    candidatos resolvidos → ChoiceCard selection
  orçamento estruturado → verificação final do gateway → prazo/cancelamento
  TurnResult → turn_content (somente campos de dados v0)
```

API atual compatível por default: opt-in acrescenta apresentação/cards, sem
alterar os consumidores existentes. DTOs reutilizam contratos, projeções e
score_extrema existentes; zero reconsultas para fabricar DTO, sem duplicar
resolução/cálculo nem parsear texto. Bases ResultData/EnrollmentInterval
compartilham os validadores existentes sem alterar os campos públicos anteriores.

Limite estruturado explícito de 64.000 bytes UTF-8, incluindo apresentação/cards;
fronteira exata e overflow testados separadamente do texto. Evidência/payload e
texto são produzidos antes do mesmo gate final. Falha/budget/revogação não publica
fatos ou cards; cancelamento não retorna resultado acadêmico. Paginação parcial
não oferece escolha definitiva ou extremo disponível. Fonte partial só por
configuração confiável; default unknown, source_updated_at null. Novos fatos não
persistem no Thread na via estruturada; general não recebe dados acadêmicos.

[Consumo, mapeamento de todos os status/modos e limites web](../docs/sprint03/presentation.md).
Cards são dados, sem decision ID/revision/TTL. Escolha é sempre revalidada contra
candidatos correntes na consulta seguinte; nenhuma subdivisão é inventada.
A pendência offline e os testes de uso único/sem execução antes do aceite
permanecem. Não há nova sessão ou transporte.

## Testes e resultados

Python local **3.14.7**, dependências existentes; pip check OK.

```bash
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
python -m scripts.eval_router
python -m scripts.eval_presentation
python -m pip check
```

| Verificação | Resultado |
| --- | --- |
| unittest | **181/181**: 153 anteriores preservados + 28 novos |
| novos testes de apresentação | 28/28: 17 testes do contrato typed também com opt-in + 11 cenários novos |
| harness experimental determinístico | **40/40**, zero críticos/funcionais |
| HTTP MockTransport, sem socket | **8/8**, model_calls=0 |
| router congelado | **120/120 modos**, 119/120 alvos, **115/120** igualdade integral |
| controles | **30/30**, zero chamadas de modelo |
| corpus/hash/gramática | Inalterados; cinco divergências auxiliares conservadas |
| gerador de schemas/exemplos | 3 schemas, 8 exemplos, 9 mocks examinados na camada aplicável |

Os testes adicionais cobrem igualdade de projeções A/B, isolamento e valores
literais, subjects/assessments, zero/ausente/dispensado/pending/sem resultado,
escala/empates/recuperação, filtros omitido/null/troca, ambiguidades e candidato
removido, duas leituras parcialmente paginadas, erro sem dados, falha final de
auth e deadline, cancelamento suprimido, budget de payload e cards, texto não
confiável, ausência de dados no modelo geral e não persistência de fatos.

[Suíte completa](../evidence/sprint03-presentation/tests.txt),
[testes estruturados](../evidence/sprint03-presentation/structured-tests.txt),
[40 casos](../evidence/sprint03-presentation/offline-harness.txt),
[8 casos](../evidence/sprint03-presentation/typed-harness.txt),
[router com resultados integrais](../evidence/sprint03-presentation/router-eval.json).
CI do novo PR executa também eval_presentation em 3.12/3.14; resultado remoto e
head final serão registrados no PR após sua publicação.

Não há ganho novo de classificação: permanecem os erros eval-061/062/070/071/073
em clarification, sem promoção de operação; assessments tem 6/11 no universo
completo e 6/6 em typed. Não houve edição dos oráculos, regras ou corpus para
melhorar métricas. Corpus visto pelo implementador: regressão conhecida, sem
prova de generalização, precisão populacional ou NLP amplo. Perguntas fora da
gramática, como “Quanto tirei em Física?”, continuam limitação conhecida.

## TDD e falhas mantidas

Quatro ciclos registrados: (1) query_typed não aceitava saída estruturada;
(2) não retornava opções correntes; (3) faltavam configuração de tamanho/fonte e
saída experimental; (4) faltava mapeamento/schema v0. Logs tdd-01..04 red/green
estão em [evidence/sprint03-presentation](../evidence/sprint03-presentation).

A primeira conversão de timestamp mudou +00:00 para Z, quebrando igualdade de
projeção; corrigida preservando o timestamp original (log timestamp-failure).
Dois erros posteriores estavam nas expectativas do teste: original de recuperação
era assessment:1, e a remoção de um resultado deslocava os índices usados no
cenário de empate. Expectativa corrigida e fixture restaurada entre cenários;
logs fixture-expectation-failure e fixture-index-failure preservados. Não se
alteraram fixtures, contrato ou oráculos para esconder falha.

## Material para Kaique e pendências

[Oito exemplos JSON](../evidence/sprint03-presentation/examples.json) contêm
subjects, assessments e minimum de A/B, choice com ofertas atuais e clarification
sem escopo. [Schemas derivados](../evidence/sprint03-presentation/schemas.json)
e [matriz dos mocks](../evidence/sprint03-presentation/mock_validation.json).

Dos nove mocks: duas apresentações, dois cards e cinco conteúdos de turno foram
validados/round-trip pelos DTOs que geram os schemas. Login, criação de thread e
erro pré-admissão de sessão não têm campos desta camada; todos os envelopes,
decisões/sessões/revisões/TTL e efeitos HTTP continuam **adiados ao Gate 04**.
Nenhuma alegação de nove envelopes completos validados ou servidor implementado.

Sem servidor HTTP, frontend, dados reais, novas dependências, inferência live,
gasto, alteração de provider, RAG/WebLLM, origem/PR33 ou PostgreSQL repetido.
Sockets e concorrência de sessão exigem gate posterior. A última verificação do
gateway não promete atomicidade distribuída após a resposta. Não há aceite de
produção, P0 ou live. Aguardar revisão do orquestrador deste novo PR.
