# Vertical Slice determinística — reprodução independente em 09/12/2026

**Resultado técnico: PASS.** Uma execução independente do roteiro de Rafael
concluiu com `1 passed in 10.90s` (12.066 s incluindo inicialização do pytest),
PostgreSQL 17.11 descartável, API HTTP real em loopback e `model_calls=0`.
Início 11:34:41 e fim 11:34:53, America/Sao_Paulo; timestamps UTC nos JSONs.
O PR #5 foi integrado conforme autorizado. Recomendo aceite da VS técnica
determinística e congelamento desta fase, aguardando revisão final da evidência
pelo orquestrador na [issue #4](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4).

## Ordem, commits e merge

Executada a [ordem final](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4#issuecomment-7554341711).
HEAD/base do PR #5 reconfirmados antes do merge, sem alterações intermediárias:
head `1a578d87863e1ceec56125efd7c0c9422d538cca`, base
`eacb73a47542cbad2c9a0541f03e6592466c0939`, quatro check runs concluídos com sucesso.
O endpoint legado de statuses não tinha statuses; a evidência de CI são os
checks GitHub Actions das matrizes 3.12/3.14, incluindo o
[run 48314520858](https://github.com/zazacknazzo/mvp-edtech-student-agent/actions/runs/48314520858).
Merge com precondição do head esperado, método merge, resultou em
[`4f2d35a1b1e12da9e50023a73c9b7c13b4961fab`](https://github.com/zazacknazzo/mvp-edtech-student-agent/commit/4f2d35a1b1e12da9e50023a73c9b7c13b4961fab).
[Snapshot dos checks/merge](../evidence/vertical-slice/2026-12-09-independent/merge-and-checks.json).

| Checkout limpo, detached | SHA efetivamente executado |
| --- | --- |
| Roteiro/parser: FaellEmiliano/MVP-Projeto | `2982e2efd5c7a0b2f49760e45fd60e116aa21e53` |
| Backend candidato PR #33, runtime/backend | `991ad5ab7a8ea93264a16c66764017b433d0ad1b` |
| Student Agent candidato, runtime/agent | `1a578d87863e1ceec56125efd7c0c9422d538cca` |

Os três checkouts estavam limpos antes e depois da execução. Os pins publicados
foram mantidos; main não substituiu a candidata. A árvore **inteira** do merge
do agente e da candidata é a mesma: `5ae9e304aab79fcf5d7efadf151be8ad19b5bf47`.
Nenhuma alteração remota no repositório original, backend ou parser.

## Ambiente e comando efetivamente usados

macOS 27.0.1 arm64, Python 3.14.7, venv exclusiva. Docker client 29.8.1,
engine Linux arm64 29.5.2 via contexto local Colima. Inicialmente o engine estava
parado; `colima start` o disponibilizou. Ao fim, `colima stop` concluiu, restaurando
esse estado. Não havia container em execução no preflight; os 13 containers
preexistentes foram preservados. Nenhum deles forneceu banco para a prova.

`TEST_POSTGRES_ADMIN_URL` estava ausente. O processo pytest recebeu somente
PATH, HOME, TMPDIR, LANG e as variáveis locais DOCKER_CONTEXT, PYTHONPATH e
VS_OBSERVER_OUTPUT. DATABASE_URL, chaves de modelo, tokens e configurações de
provedores não foram herdados. A fixture criou seu próprio container `postgres:17`,
senha aleatória, porta aleatória em `127.0.0.1` e banco aleatório; somente então
definiu DATABASE_URL. API uvicorn em `127.0.0.1`, porta efêmera, clientes HTTP com
`trust_env=False`. Sem SUAP autenticado, dados reais, cloud paga ou LLM.

Imagem PostgreSQL usada: `sha256:d74eeac9a635390a49bc21bd49fccd973de707e2a53a76ac49b552b8712ec46f`.
Migration head aplicada: `i32c2026120801`. Dependências exatamente do
`tools/vertical-slice/requirements.txt` publicado; `pip check`: sem incompatibilidades.
[Versões resolvidas](../evidence/vertical-slice/2026-12-09-independent/requirements-resolved.txt),
[preflight/execução/teardown](../evidence/vertical-slice/2026-12-09-independent/execution.json).

Equivalência macOS do `Run-VerticalSlice.ps1`, a partir de um diretório de trabalho
novo, com Docker local iniciado (na execução, contexto `colima`):

```bash
git clone --no-checkout https://github.com/FaellEmiliano/MVP-Projeto.git reproduction
cd reproduction
git checkout --detach 2982e2efd5c7a0b2f49760e45fd60e116aa21e53
mkdir -p tools/vertical-slice/runtime
git clone --no-checkout --filter=blob:none https://github.com/FaellEmiliano/MVP-Projeto.git tools/vertical-slice/runtime/backend
git -C tools/vertical-slice/runtime/backend checkout --detach 991ad5ab7a8ea93264a16c66764017b433d0ad1b
git clone --no-checkout --filter=blob:none https://github.com/zazacknazzo/mvp-edtech-student-agent.git tools/vertical-slice/runtime/agent
git -C tools/vertical-slice/runtime/agent checkout --detach 1a578d87863e1ceec56125efd7c0c9422d538cca
python3 -m venv tools/vertical-slice/runtime/venv
tools/vertical-slice/runtime/venv/bin/python -m pip install --quiet -r tools/vertical-slice/requirements.txt
tools/vertical-slice/runtime/venv/bin/python -m pip check
```

Depois dessa preparação, o comando executado foi `python3 work/run_reproduction.py`
a partir do diretório desta tarefa. O [capturador exato](../evidence/vertical-slice/2026-12-09-independent/run_reproduction.py)
fica ao lado de `reproduction/` e de [vs_observer.py](../evidence/vertical-slice/2026-12-09-independent/vs_observer.py).
Ele remove os dois relatórios de runtime anteriores **antes** do preflight,
confere limpeza/SHAs, restringe o ambiente, captura eventos Docker e executa:

```bash
tools/vertical-slice/runtime/venv/bin/python -m pytest tools/vertical-slice/test_integration.py -q --tb=short -p vs_observer
```

PYTHONPATH aponta apenas ao diretório do observador; VS_OBSERVER_OUTPUT aponta
ao novo JSON de observações. Nenhum arquivo dos três checkouts foi alterado.
O plugin envolve as chamadas públicas do importador apenas para fazer SELECTs
antes/depois e comparar hashes das cinco tabelas de importação. Ele não modifica
dados, scopes, respostas, asserts originais, ciclo de fixtures ou aplicação.
Os dois scripts auxiliares foram preservados como evidência do comando usado.
Houve uma única execução integrada; nenhuma falha de produto foi observada.

## Assertions e contadores observados

[Relatório novo gerado pelo roteiro](../evidence/vertical-slice/2026-12-09-independent/integration.json),
[log pytest](../evidence/vertical-slice/2026-12-09-independent/pytest.txt) e
[12 snapshots antes/depois das CLIs](../evidence/vertical-slice/2026-12-09-independent/database-observations.json).

| Critério da ordem | Resultado desta execução |
| --- | --- |
| Parser CLI A/B | Igualdade JSON integral: saída = fixture do extrator = fixture do agente; hashes no relatório |
| Lote com segundo registro inválido | Recusado; todas as cinco tabelas de importação permaneceram vazias, hashes iguais |
| Unidade/matrícula/mapeamento | Recusados aluno de outra unidade com mesma registration, ausência de matrícula, etapa sem mapa e disciplina divergente; nenhum registro persistido |
| Dry-run A | Prevê 2 avaliações/2 resultados; tabelas continuam vazias, recibo null |
| Apply A | 2 avaliações/2 resultados; 1 recibo; receipt_id=2 |
| Repetição A | 0/0 novos, 2 resultados preservados, mesmo recibo; contagens e hashes integrais iguais |
| Dry-run B | Prevê 0 avaliações/2 resultados; mantém 2 avaliações/2 resultados e 1 recibo, hashes iguais |
| Apply B | Cria 0 avaliações/2 resultados; total 2 avaliações/4 resultados e 2 recibos; receipt_id=4 |
| Repetição B | 0/0 novos, 2 resultados preservados, mesmo recibo; contagens e hashes iguais |
| Sobrescrita de nota importada | Recusada; estado final e hashes preservados |
| API HTTP page_size=1 | Paginação concluída, 2 avaliações/2 resultados por aluno; referências de avaliações iguais e chaves de matrícula/resultado disjuntas |
| Notas e mínimos tipados | A: 0 e 8.50, mínimo 0/10; B: 9.50 e 2.25, mínimo 2.25/10; resposta de cada um exclui notas do outro |
| Autenticação/autorização | 401 sem sessão; 422 para student_id/school_id/role/sql sem eco; 404 para grant alheio; terceiro/contexto cruzado recusados |
| Logout A | Nova leitura tipada AUTH_REQUIRED, seleção limpa, sem notas antigas; B continua SUCCESS e mínimo 2.25/10 |
| Inferência | Modelo que lança se chamado; model_calls=0 |

As lacunas nos IDs de avaliações/recibos decorrem das sequences PostgreSQL após
rollback/dry-run; não indicam persistência. Snapshots incluem assessments,
assessment_results, suap_assessment_sources, suap_import_runs e suap_import_results,
com contagens e hashes de todas as linhas/colunas, inclusive recibos.

**Fonte explicitamente parcial:** os dois JSONs integrais extraídos têm
`coverage=partial`; os recibos/relatórios de apply A/B também. O gateway concluiu
a paginação (`coverage=complete`, page_size=1), mas a API v1 não transmite essa
proveniência. Os mínimos apresentados são relativos aos registros importados,
sem afirmar completude SUAP. Essa distinção foi conferida contra fixtures e
relatórios, além dos asserts do teste, e registrada na verificação final.

## Teardown e rastreabilidade

A API foi encerrada pelo finally do roteiro. As fixtures removeram o banco e
o container antes do fim da sessão pytest. O relatório pendente só foi promovido
a report.json com exit code 0 após os finalizers. Evento Docker `destroy`
observado para `academic-tests-dfc1b17729524ce1b40786e5ed8c6aa5`; nenhum container
novo restante, containers preexistentes preservados. Depois, Colima foi parado.
[Eventos sanitizados](../evidence/vertical-slice/2026-12-09-independent/container-events.txt).

[Verificação e SHA-256 dos artefatos](../evidence/vertical-slice/2026-12-09-independent/verification.json)
fixam a evidência nova, scripts auxiliares, igualdade das árvores e limpeza dos
checkouts. O JSON de integração foi copiado byte a byte da nova execução; não
foi reutilizada a evidência de Rafael. Não contém senhas, tokens, URLs de banco
ou caminhos pessoais. IDs, vínculos e respostas são exclusivamente sintéticos.

Prova anterior de Rafael, apenas referência separada:
[relatório](https://github.com/FaellEmiliano/MVP-Projeto/blob/2982e2efd5c7a0b2f49760e45fd60e116aa21e53/docs/evidence/vertical-slice/2026-12-09/README.md),
[JSON](https://github.com/FaellEmiliano/MVP-Projeto/blob/2982e2efd5c7a0b2f49760e45fd60e116aa21e53/docs/evidence/vertical-slice/2026-12-09/integration.json)
e [teste executado](https://github.com/FaellEmiliano/MVP-Projeto/blob/2982e2efd5c7a0b2f49760e45fd60e116aa21e53/tools/vertical-slice/test_integration.py).

## Limites e entrega ao orquestrador

`confirmed_with_owners=false` e `real_capture_provenance=pending` preservados.
Confirmação formal de Kleber/Rafael sobre contratos e mudanças futuras continua
separada da autorização local sintética. Recuperação e preservação de bimestre
em follow-up têm evidência offline anterior; **não foram exercitadas nesta prova
integrada**. Nenhuma regra de recuperação foi inventada.

O resultado recomenda aceite técnico determinístico e congelamento, sujeito à
revisão final da evidência. Não declara aceite P0/live, conversação livre, SUAP
real, produção, interface web ou LGPD operacional. Não aprova/mergeia o PR #33,
não fecha issues de origem e não inicia WebLLM, roteador, Teacher Agent, frontend
ou nova inferência. Este PR contém somente documentação e evidência.
