# MVP_EDTECH — Student Agent

Recorte da frente de IA do Isaac, originado de
[FaellEmiliano/MVP-Projeto](https://github.com/FaellEmiliano/MVP-Projeto).
A [proveniência](docs/provenance.json) fixa os commits e o contrato Academic API v1.
Backend, parser SUAP, banco e frontend permanecem fora deste repositório.

## Sprint 03 — Gate 05-A, integração local para revisão

PR #11 integrado exclusivamente em `7410b4122a1247c468f02ed8380e0d656bf00e14`,
com head/base e checks 3.12/3.14 reconfirmados. [Handoff executável](docs/sprint03/integration-local.md),
proxy loopback que preserva Host/Origin, confirmação com operação/recorte no label
existente (DTO v0 preservado), revalidação de prazo na publicação/entrega/login/logout.
Prova de consumidor em Chrome via duas conexões TCP locais, upstream MockTransport;
não executa o frontend de Kaique ou backend/PostgreSQL. **05-B BLOCKED_UPSTREAM /
BLOCKED_FRONTEND**, confirmações solicitadas na #4/#7, `confirmed_with_owners=false`.
Novo PR aguarda revisão do orquestrador, sem merge automático ou aceite Gate 05.

## Sprint 03 — Gate 04 HTTP local para revisão

PR #10 aprovado no head `773b0656` e integrado exclusivamente em
`f87cd981bc62b100e8a04ccbc0a1964f1dde46d0`, com checks 3.12/3.14 reconfirmados.
Sete rotas FastAPI/Uvicorn, conta/contexto sintético controlado, sessão/cookie,
threads, confirmação/escolha e dashboard com runtime tipado zero modelo.
[Startup e consumo para Kaique](docs/sprint03/web-local.md), [relatório/evidências](reports/sprint03-gate04-http.md).
Testes incluem socket TCP real e processo separado, concorrência/logout por
barreiras, TTL/dedup e schemas completos. Apenas adaptador com upstream injetado;
sem backend real/PostgreSQL neste gate, UI, inferência live ou deploy externo.
**Aguardar revisão do orquestrador; sem merge ou início automático do Gate 05.**
`confirmed_with_owners=false` preservado.

As seções abaixo preservam snapshots dos gates anteriores.

## Sprint 03 / VS 02 — Gate 03 estruturado para revisão

PR #9 integrado em `c468f1e` após reconfirmação do head/base/checks autorizados.
[Apresentação estruturada e consumo Python](docs/sprint03/presentation.md):
DTOs discriminados e escolhas da mesma evidência, opt-in, sem novas leituras ou
inferência. [Relatório e evidências](reports/sprint03-gate03-presentation.md).
Servidor/UI/decisões web aguardam Gate 04 e revisão do orquestrador; sem merge
automático. `confirmed_with_owners=false` preservado.

## Sprint 03 / VS 02 — Gate 02 offline para revisão

[Gate 01: ADR, router, contrato web/mocks e plano de evals](docs/sprint03/README.md).
Arquitetura aprovada no PR #8, integrado em `d992b7e`.
[Baseline offline do router, testes e métricas](reports/sprint03-gate02-router.md):
153 testes, 120/120 modos corretos no corpus congelado de regressão e 30/30
controles sem modelo. Há cinco divergências auxiliares documentadas; não é
holdout cego. CLI acadêmica usa query_typed sem SDK, general desabilitado por
default. Servidor/UI e live aguardam gates posteriores. VS01 permanece congelada.

## Vertical Slice sintética

Gate 02 integrado após [aprovação offline](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/3#issuecomment-7537200562).
`Runtime.query_typed` executa as consultas pessoais existentes sem chamar LLM,
reutilizando gateway, seletores, projeção e renderer. O loop experimental e o
requisito Gemini permanecem para avaliação live posterior.

- [Contrato da via tipada, fixture de dois alunos e roteiro HTTP/PostgreSQL](docs/vertical-slice.md)
- [Reprodução independente com PostgreSQL 17 e HTTP real](reports/vertical-slice-independent-2026-12-09.md): `1 passed in 10.90s`, zero chamadas de modelo e teardown concluído.
- [Resultados históricos da preparação](reports/vertical-slice.md)
- `python -m scripts.eval_typed_offline`: consumidor HTTP com respostas fixas,
  sem sockets, importador ou PostgreSQL; não equivale à integração efetiva.

O PR #5 foi integrado em `4f2d35a` após reconfirmação de head/base/CI.
A reprodução independente usou os três commits fixados pela
[ordem final](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4#issuecomment-7554341711),
em banco novo autorizado exclusivamente para esta prova sintética local.
[VS técnica determinística aceita e congelada pelo orquestrador](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/6#issuecomment-7554894708).
A confirmação formal
dos responsáveis sobre contratos e futuras mudanças permanece separada;
`confirmed_with_owners=false`. Não há aceite P0/live nem conversa livre demonstrada.

## Candidata Gate 02

Implementação para revisão da [issue #2](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/2).
**Aceite live e P0 pendentes do orquestrador.** Nesta ordem foram usados apenas
modelos controlados e dados fictícios, sem chamadas reais de LLM ou novos créditos.

O consumidor declara intenção e recorte. O runtime exige consultas do turno,
resolve ambiguidades e renderiza fatos acadêmicos deterministicamente. O modelo
propõe operações; o runtime executa; o backend autoriza. Gemini continua padrão,
Groq permanece alternativa experimental, sem fallback automático.

- [Relatório, achados e critérios do Gate 02](reports/gate02.md)
- [Delta da revisão do PR #3](reports/pr3-review-delta.md)
- [Contrato do consumidor, frescor e orçamento](student_agent/README.md)
- [Passagem ao orquestrador](docs/HANDOFF.md)
- [Evidência offline](evidence/gate02/offline-eval.json)

## Verificação sem credenciais

Python >= 3.11; CI em Python 3.12 e 3.14. Na raiz:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r student_agent/requirements.txt
python -m pip check
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_offline
```

No Windows, ative com `.venv\Scripts\activate`. O harness grava por padrão em
`artifacts/gate02-offline.json`, ignorado pelo Git. Não lê chaves nem instancia
provedores. Seus 40 casos incluem as seis perguntas originais e regressões, com
critérios por caso, hashes, configuração, tools, latência e usage estipulado.
O harness fornece intenção, alvo e seletores antecipadamente; não mede compreensão
espontânea. `PASS_OFFLINE` não comprova comportamento de um modelo real.

## Execução futura com provedor

Chamadas reais dependem de elegibilidade contratual e autorização posterior na
issue #2. A CLI e demos live não foram executadas nesta ordem. Configuração local
é descrita em [student_agent/README.md](student_agent/README.md); nenhuma chave
precisa ser enviada em chats, issues ou PRs. Use somente dados fictícios.

## Histórico preservado

As evidências originais [v3](evidence/groq-validacao-sintetica.json) e
[v4](evidence/groq-revalidacao-v4.json) foram preservadas integralmente. V3 teve
seis turnos tecnicamente concluídos, mas foi reprovada por escolha ambígua e regra
inventada. V4 corrigiu casos focados por prompt; não constituiu aceite completo.
O [relatório histórico](reports/relatorio-groq.txt) permanece disponível.
Gemini teve indisponibilidade nas tentativas históricas. A reprodução sintética
com Academic API/PostgreSQL está registrada separadamente no relatório acima.

## Coordenação

Orquestrador: **@zazacknazzo**. Checkpoints na
[issue #1](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/1),
contrato da execução na issue #2 e revisão em PR. Não fazer merge sem aprovação.
[AGENTS.md](AGENTS.md) delimita escopo e invariantes. Nenhuma issue ou branch do
repositório original é modificada automaticamente por este recorte.
