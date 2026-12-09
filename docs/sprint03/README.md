# Sprint 03 / VS 02 — Gate 01 para revisão

Atualização: arquitetura aprovada e PR #8 integrado em `d992b7e`.
[Gate 02 offline implementado para revisão](../../reports/sprint03-gate02-router.md).
As seções abaixo preservam a especificação aprovada; servidor/DTOs web ainda
não foram implementados.

**Somente especificação proposta; nenhuma feature implementada ou inferência
live executada.** A numeração Sprint 03 (VS 02) segue a
[ordem de início](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7555661688).
O horizonte de 5–7 dias é indicativo, condicionado aos gates e dependências.

1. [ADR curta](../adr/0001-intent-router-and-web.md): intenção, inferência e autorização separadas.
2. [Router](router.md): baseline conservadora, alvo, confirmação e integração ao código atual.
3. [Contrato HTTP e mock compartilhável](web-contract.md): DTOs e estados para Kaique; [payloads fictícios](web-mocks.json).
4. [Plano de evals e implementação incremental](evals-and-delivery.md): corpus sem rótulos na chamada, thresholds, HTTP real e responsabilidades.

## Base consolidada e evidência preservada

PR #6: head `6bb052d4fc100a4c0de0545bcc691c67f32131a0`, base
`4f2d35a1b1e12da9e50023a73c9b7c13b4961fab`, quatro checks verdes reconfirmados;
merge autorizado **`6902829b92906ef6b0e1d79a2c0e398da82cedf1`**.
[Registro na #4](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4#issuecomment-7555740219).
Branch nova `docs/sprint03-gate01-spec`, a partir dessa main consolidada.

VS01 técnica sintética foi
[aceita e congelada](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/6#issuecomment-7554894708).
Baseline preservada: 116 testes, 40/40 evals com intenção fornecida e 8/8 HTTP
MockTransport; [prova PostgreSQL/HTTP](../../reports/vertical-slice-independent-2026-12-09.md)
`1 passed in 10.90s`. São evidências anteriores, não medições do futuro router.
Não repetimos PostgreSQL neste gate documental. `confirmed_with_owners=false`
permanece; alinhamento formal na #4 continua separado do aceite técnico.

## Decisões solicitadas ao orquestrador

- Aprovar baseline pequena de regras com confirmação das propostas pessoais,
  sem prometer interpretação de texto arbitrário.
- Aprovar os DTOs e a exposição estruturada da evidência do mesmo turno; o
  `TurnResult` atual só tem texto/events/kind e precisará evoluir após revisão.
- Aprovar plano de corpus/thresholds e sequência TDD offline → web → UI sintética.
- Manter inferência live bloqueada até elegibilidade, orçamento e autorização
  explícitos; resolver o requisito Gemini sem troca silenciosa de provedor.

Nenhum merge desta especificação está autorizado nesta entrega. Não alteramos
origem, Notion, infraestrutura de terceiros ou contratos formais da equipe.
