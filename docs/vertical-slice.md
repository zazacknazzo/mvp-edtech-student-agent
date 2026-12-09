# Vertical Slice sintética

## Estado em 09/12/2026

PR #5 integrado em `4f2d35a`; reprodução independente bem-sucedida do roteiro
publicado por Rafael, nos candidatos fixados em `pins.json`: PostgreSQL 17 e
HTTP real em loopback, `1 passed in 10.90s`, `model_calls=0`, teardown concluído.
[Relatório, comandos, SHAs, contadores e limites](../reports/vertical-slice-independent-2026-12-09.md).
A [ordem final](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4#issuecomment-7554341711)
autorizou o novo ambiente sintético local; confirmação formal dos responsáveis
continua separada e `confirmed_with_owners=false` foi preservado.
Recomendado aceite técnico determinístico/congelamento, sujeito à revisão final.

O roteiro de preparação abaixo é histórico. O procedimento efetivamente
reproduzido é o [publicado no SHA 2982e2e](https://github.com/FaellEmiliano/MVP-Projeto/blob/2982e2efd5c7a0b2f49760e45fd60e116aa21e53/docs/database/vertical-slice.md),
com as equivalências macOS descritas no novo relatório. Ele não depende do
Compose principal nem usa banco existente. Fonte parcial e paginação completa
continuam conceitos separados; os mínimos são apenas dos registros importados.

Ordem: [aprovação offline e novo objetivo](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/3#issuecomment-7537200562).
PR #3 integrado no merge `eacb73a47542cbad2c9a0541f03e6592466c0939`, com
head `586f5d3d0bed6b79a185fe30791f795da8665890` e base `843cfc4` reconfirmados.

## Via tipada disponível

`Runtime.query_typed(thread, context, intent=TurnIntent(...))` não usa
`Model.generate`. Aceita `subjects`, `assessments`, `minimum`, `maximum` e
`recovery`, com `target=self` confirmado pelo consumidor. `general` é recusado
nessa via. Alvo desconhecido pede confirmação; terceiro é recusado antes de ler.
Não há interpretação de uma pergunta livre nem roteamento automático para LLM.

```python
request = TurnIntent(operation="assessments", target="self",
                     selection="VS-MAT-A", subdivision_ref="subdivision:40")
result = await runtime.query_typed(thread, context, intent=request)
# Depois, consulta atual do mesmo recorte (somente seletores são herdados):
minimum = await runtime.query_typed(thread, context,
    intent=TurnIntent(operation="minimum", target="self"))
```

O exemplo usa referências ilustrativas da fixture. A aplicação deve apresentar
ofertas/subdivisões conhecidas por consultas autorizadas, com confirmação do aluno.
As referências nunca autorizam leitura. Identidade, ano e sessão são contexto
confiável separado; não viram campos da consulta escolhidos por uma LLM.

Cada turno relê ofertas e, quando resolvidas, avaliações usando as duas tools
existentes. `TurnEvidence`, projeção e renderer são compartilhados com `respond`.
Ambiguidade interrompe antes das avaliações; o próximo turno exige escolha.
Omissão de subdivisão herda; null explícito limpa; nova oferta reinicia o recorte.
Ao transportar o DTO, usar `model_dump(exclude_unset=True)` para conservar isso.
Falha não restaura seleção antiga. Somente seletores são guardados; as respostas
tipadas não entram no histórico enviado à conversa geral.

O gateway verifica contexto antes da leitura e antes de publicar. Preserva
deadlines, limite de tools, limite de páginas do gateway e limite de tamanho de
resposta (`history_bytes`). Revogação impede publicação e limpa histórico/seleção.
Leituras independentes não formam snapshot atômico. Erros não acionam fallback.
Telemetria registra caminho `typed-v1`, tools/status, zero chamadas/tokens e custo
de inferência zero. Hospedagem/rede/backend não estão incluídos nesse custo.

O loop `respond`, adapters e requisito Gemini permanecem disponíveis para
avaliação live posterior. Uma consulta tipada correta não demonstra conversa
livre, compreensão espontânea ou aceite P0. Não há frontend, router, WebLLM,
SQL/ORM ou regra acadêmica nova neste recorte.

## Contratos encontrados em 09/12/2026

| Frente | Evidência publicada | Estado desta verificação |
| --- | --- | --- |
| Rafael: extração v1 | [schema no SHA 1702095](https://github.com/FaellEmiliano/MVP-Projeto/blob/170209546cb571104f15ca8b0c3acac6a4b4852c/docs/database/suap-import-v1.schema.json), [limites](https://github.com/FaellEmiliano/MVP-Projeto/blob/170209546cb571104f15ca8b0c3acac6a4b4852c/docs/database/suap-import.md) | Publicado em main; sem identidade do aluno; `coverage=partial` |
| Kleber: importador/API | [PR #33](https://github.com/FaellEmiliano/MVP-Projeto/pull/33), head `991ad5ab7a8ea93264a16c66764017b433d0ad1b` | Candidata publicada, PR aberto; revisão documental/código, sem execução por este agente |
| Mapeamento | [TrustedImportScope e import_export](https://github.com/FaellEmiliano/MVP-Projeto/blob/991ad5ab7a8ea93264a16c66764017b433d0ad1b/backend/app/suap_import.py) | Configuração local revisada do operador; não é endpoint nem claim de upload |
| API acadêmica | [Academic API v1](academic-api-v1.md) e [candidata atual](https://github.com/FaellEmiliano/MVP-Projeto/blob/991ad5ab7a8ea93264a16c66764017b433d0ad1b/docs/database/academic-api.md) | Consumidor usa somente `GET /academic/student/journey` e verificação `/dev-auth/me` |

O PR #33 é uma entrega nova em relação ao comentário autorizador. Inclui
pré-requisitos do PR #31 e da branch de consultas ainda fora da main original.
Os 386 testes e a demonstração nele descritos são resultados reportados por
Kleber, não uma execução independente deste agente. A confirmação conjunta da
revisão e do contrato continua pendente. Não escrever no repositório original.

## Fixture de dois alunos

[Pasta versionada](../student_agent/fixtures/vertical-slice/manifest.json):
`export-a.json` e `export-b.json` seguem o schema de extração v1 e representam
dois alunos sintéticos, autorizados pelo operador como matrículas `VS-A` e
`VS-B`, ambos com nome descritivo “Pessoa sintética”. Nome e diário coincidem
deliberadamente: não podem ser usados para inferir o dono da exportação.

| Avaliação compartilhada | Etapa/data | A | B | Máximo/peso |
| --- | --- | --- | --- | --- |
| A1, diário VS-900001 | Etapa sintética 4, 01/12/2026 | 0 | 9.50 | 10 / 2.5 |
| A2, mesmo diário | Etapa sintética 4, 07/12/2026 | 8.50 | 2.25 | 10 / 1 |

`journey-a.json` e `journey-b.json` são respostas esperadas **autorais** para o
consumidor: avaliações compartilhadas, matrículas/resultados distintos. Não
vieram de um importador. IDs e timestamps são ilustrativos; resolver os IDs
da base autorizada em vez de copiar os da fixture para um mapeamento real.
As exportações não contêm aluno, senha, sessão nem número de matrícula.

`coverage=complete` na resposta API significa paginação concluída. A extração
continua parcial; isso não prova histórico SUAP completo. A API v1 não entrega
a proveniência/cobertura de importação ao consumidor; manter essa limitação no
relatório integrado, sem inventar campos no contrato ou concluir ausência na fonte.

## Roteiro histórico de preparação da integração

Pré-condições: confirmação de Kleber/Rafael sobre o contrato/revisão, autorização
explícita da base descartável, checkout separado do backend candidato e Docker
disponível. Nada abaixo foi executado contra API, PostgreSQL ou SUAP nesta ordem.
Nenhum dado real, sessão preexistente ou provedor live será necessário.

1. Fixar o SHA do backend aprovado. Seguir o [ambiente isolado do PR #33](https://github.com/FaellEmiliano/MVP-Projeto/blob/991ad5ab7a8ea93264a16c66764017b433d0ad1b/tools/suap-demo/README.md)
   em projeto Compose/volume próprios, sem tocar bancos existentes. Aplicar as
   migrations incluindo `i32c2026120801`. Registrar SHA, versões, migrations e
   identificador não secreto do ambiente no relatório. Não alterar o original.
2. Operador cria a unidade/ano, oferta compartilhada, subdivisão com datas
   explícitas e alunos `VS-A`/`VS-B`; vincula ambos à mesma oferta nas datas das
   avaliações. Mapear “Etapa sintética 4” ao bimestre é decisão explícita desta
   fixture, sem regra inferida sobre SUAP. Resolver registros pelo escopo e
   matrícula únicos da base, não por nome nem IDs presumidos.
3. Para cada exportação, operador cria um `TrustedImportScope` local revisado:
   `school_id`, `student_id`, `school_ref=vs-school`, `source=vs-synthetic`,
   `academic_year=2026`, `academic_term_id`, `offerings` com `diary_ref`,
   `subject`, `class_section_id` e `subdivisions={"Etapa sintética 4": ID}`.
   O importador resolve a matrícula única vigente na realização. Preservar a
   associação autorizada exportação → aluno/unidade/matrícula fora do JSON.
   O scope é autoridade do operador; esse contrato não autentica propriedade
   de um HTML real. Uma troca entre alunos válidos pode passar sem essa revisão.
4. No ambiente do backend descartável (`APP_ENV=development`), executar para A
   e B o dry-run e a aplicação usando a CLI existente, sem escrever um importador
   paralelo. Copiar somente as fixtures sintéticas para o checkout autorizado.

   ```text
   python -m app.suap_import_cli export-a.json --mapping mapping-a.local.json --confirm-dev
   python -m app.suap_import_cli export-a.json --mapping mapping-a.local.json --confirm-dev --apply
   python -m app.suap_import_cli export-b.json --mapping mapping-b.local.json --confirm-dev --apply
   ```

   Em base vazia para esta fonte: A cria duas avaliações/dois resultados; B
   cria zero avaliações/dois resultados. Repetir A/B: zero avaliações/resultados
   novos, dois resultados preservados por aluno e o mesmo recibo de cada carga.
   Conferir pelo backend os contadores antes/depois do dry-run. Não confundir
   avanço de sequence com persistência. Se o primeiro apply já encontrar fatos,
   interromper a comparação e revisar o ambiente, sem reset automático.
5. Antes de aceitar a carga, testar transação e vínculo: scope de aluno de outra
   unidade, oferta incompatível, ausência de matrícula vigente, etapa sem mapa e
   campo obrigatório ausente/`state=unknown` devem recusar sem commit parcial.
   Corrigir uma nota por reimportação divergente deve ser recusado para revisão,
   conforme a candidata; não presumir atualização silenciosa. Mudança de nota
   consumida pelo agente é testada offline e, no futuro, pelo fluxo autorizado
   de correção do backend, separado dessa regra de importação.
6. Criar duas contas/sessões fictícias e selecionar o grant de aluno de cada
   uma, sem presumir seu ID: `POST /dev-auth/login`, `GET /dev-auth/contexts`,
   `POST /dev-auth/context` com `grant_id`. `GET /dev-auth/me` fornece a identidade
   confirmada ao código confiável que configura `HttpAcademicGateway`; nunca
   derivá-la da exportação ou de `TurnIntent`. Não publicar tokens/senhas.
7. Executar `GET /academic/student/journey` para cada sessão e percorrer as
   coleções até cursores nulos. Comparar pelo conteúdo/refs retornados: as mesmas
   duas avaliações, resultados de A `0`/`8.50`, de B `9.50`/`2.25`, sem resultado
   alheio. Verificar mesmo número de matrícula em outra unidade em cenário
   negativo independente. Não tentar usar parâmetros de identidade como acesso.
8. Pelo consumidor, criar `AccessContext`/`Thread` separados e gateways HTTP
   vinculados às sessões. Executar `query_typed` de ofertas, avaliações e mínimo
   na oferta/bimestre retornados, com `Model` que lança se invocado. A deve obter
   mínimo 0/10, B 2.25/10; cada resposta deve excluir a nota específica do outro.
   Repetir após nova leitura. Nenhum acesso direto do agente ao banco/ORM.
9. Negativas HTTP: sem sessão → 401; `student_id`, `school_id`, `role` e SQL
   como query params → 422 sem eco; terceiro recusado pelo consumidor; contexto
   cruzado recusado. Revogar/logout da sessão de A e repetir pelo gateway →
   AUTH_REQUIRED/ACCESS_DENIED, sem notas/histórico. Revalidar B separadamente.
   Revogar entre leitura e publicação deve impedir a resposta, sem promessa
   de atomicidade além das verificações possíveis.
10. Publicar só evidência sintética sanitizada: SHAs dos dois repos, hashes das
    fixtures, migrations/versões, recibos sem segredo, contadores, assertions
    HTTP, respostas tipadas, chamadas de modelo=0, checks e falhas. Distinguir
    avaliação do consumidor, prova de autorização do backend e aceite humano.
    Falha crítica bloqueia a demonstração; não fechar issues da origem.

## Reprodução offline da preparação

```text
python -m unittest discover -s student_agent/tests -v
python -m pip check
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
```

O último comando usa `httpx.MockTransport`, respostas fixas e rótulos de sessão
fictícios; não abre sockets. Gera `artifacts/typed-offline.json`: oito casos de
consumidor HTTP, com respostas, eventos e hashes. **Não testa importador,
idempotência, autenticação de backend nem PostgreSQL.** Esses critérios só serão
atestados após a execução do roteiro autorizado. O relatório desta entrega está
em [reports/vertical-slice.md](../reports/vertical-slice.md).
