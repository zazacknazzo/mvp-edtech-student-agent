# Consumo local sintético — Kaique / Gate 04

Adaptador para revisão; não é autenticação de produção ou prova de backend real.
Snapshot Gate 04 preservado abaixo. Para Gate 05-A, origin externo e proxy, usar
[integration-local.md](integration-local.md). UI real e Gate 05-B permanecem condicionados.
Contrato: [web-contract.md](web-contract.md).

## Startup

Python 3.12 ou 3.14, diretório do repositório:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r student_agent/requirements-web.txt
python -m pip check
python -m scripts.serve_web --development --host 127.0.0.1 --port 8765
```

Windows: `.venv\Scripts\activate`. O processo fica em primeiro plano; Ctrl+C
executa teardown/revogação das sessões sintéticas. Reinício perde todo o registro.
Não há serviço publicado externamente. `--development` é obrigatório; host só
aceita 127.0.0.1 ou ::1, um worker, sem reload. Não há opções de chaves, provider,
origem acadêmica, banco ou contas reais. Nenhuma variável de ambiente é lida para
conectar backend/LLM. A factory `create_app(development=True, origin=...)` aceita
auth controlado por injeção; o launcher usa exclusivamente `ControlledUpstream`.

FastAPI 0.166.0 / Uvicorn 0.56.0 são as únicas novas dependências diretas, no
requirements web separado. SDK Google permanece 3.7.0; o web não o importa ou
instancia. `dependencies.txt` e `package-metadata.json` registram resoluções e
transitivas verificadas; CI instala e executa a matriz Python 3.12/3.14.

## Contas fictícias embutidas

| Username controlado | Senha pública só da fixture | Cenário / ano confiável |
| --- | --- | --- |
| synthetic-a | synthetic-only | Journey A, term:10; zero e 8.50 |
| synthetic-b | synthetic-only | Journey B, term:10; resultado distinto 9.50 |
| synthetic-ambiguous | synthetic-only | journey-two-subdivisions, term:1; ofertas ambíguas |

Estes valores são dados de teste, nunca contas do backend real. O navegador
informa username/senha no POST de login; não informa unidade, aluno, ano, papel,
grant, token ou provider. O servidor escolhe o único grant student que corresponde
ao cenário configurado e confere me. Token fica somente no servidor. Zero/múltiplos
grants elegíveis, paginação de contexts ou divergência de identidade falham fechados;
a sessão upstream recém-criada é revogada. O adaptador segue a superfície existente
em `FaellEmiliano/MVP-Projeto@991ad5ab7a8ea93264a16c66764017b433d0ad1b`:
`backend/app/dev_access_api.py` e `backend/app/dev_access.py`, inspecionados sem
executar o backend. Shapes e falta de TTL/ano na resposta estão no contrato.

## Sequência de integração

1. Usar proxy local same-origin da UI para `/student-agent/v1`; configurar o origin
   exato na factory se o origin externo local mudar. O launcher usa sua própria
   porta como origin. Não abrir CORS. GET sem Origin é permitido; se Origin vier,
   também precisa corresponder. Mutações exigem Origin exato e header abaixo.
2. `POST /dev/session` JSON `{username,password}`. Cookie opaco HttpOnly,
   SameSite Strict, Path `/student-agent/v1`, Max-Age 1800. A exceção a Secure é
   apenas HTTP loopback; esta implementação rejeita configuração pública/HTTPS.
3. `POST /threads` com `{}`; guardar thread_id e revision em memória de UI. GET
   thread reconcilia revisão, sem transcript. IDs de thread alheio/desconhecido
   produzem o mesmo 404. No máximo quatro threads por sessão.
4. POST turns com novo UUID client_turn_id e expected_revision visto. Não preencher
   subdivision omitida: omissão herda na mesma oferta; null explícito limpa.
   Typed exige seleção por ref ou query, nunca ambos. Explicitamente declarar self
   no controle próprio; unknown/third_party recebem a abstenção do runtime.
5. Renderizar presentation/choices como dados/texto, sem interpretar message como
   protocolo ou inserir labels como HTML. Exibir source_coverage/source_updated_at
   junto dos fatos; paginação completa não promove a fonte a complete.
6. Card confirm_intent só retoma a proposta pessoal do servidor; aceitar/cancelar
   sem adicionar recorte. Card selection só aceita uma opção oferecida naquele
   id/revision/contexto. São pendências distintas. Operação/subdivisão não oferecida
   é 422. A opção escolhida é revalidada na fonte antes de retornar avaliações.
7. `GET /threads/{id}/dashboard?selection=section:10` faz leituras transitórias;
   não modifica revisão/seleção do chat nem usa dados antigos. Disputa a mesma
   admissão exclusiva por thread; concorrência retorna 409 THREAD_BUSY. A ausência de
   selection lista somente ofertas. Sem selection, subdivision é inválida.
8. DELETE session invalida localmente antes de tentar logout remoto. Em 401/403,
   descartar todo estado da UI e autenticar novamente. Não fazer retry oculto.

Exemplo de consumidor, sem implementar UI:

```javascript
const base = '/student-agent/v1';
const headers = {'Content-Type': 'application/json', 'X-Student-Agent-Request': '1'};
const created = await fetch(`${base}/threads`, {
  method: 'POST', credentials: 'same-origin', headers, body: '{}'
}).then(r => r.json());
const response = await fetch(`${base}/threads/${created.thread_id}/turns`, {
  method: 'POST', credentials: 'same-origin', headers,
  body: JSON.stringify({client_turn_id: crypto.randomUUID(),
    expected_revision: created.revision,
    input: {kind: 'typed', intent: {operation: 'assessments',
      target: 'self', selection: 'section:10', subdivision_ref: 'subdivision:40'}}})
});
const data = await response.json();
// Exigir contract_version exata; tratar response.status antes de renderizar dados.
```

O browser define Origin; não tentar forjá-lo no JavaScript. Credenciais/token não
vão para URL, prompt, localStorage, logs ou evidências. Cookie nunca aparece nos
JSONs públicos. General retorna 503 PROVIDER_NOT_AUTHORIZED, zero modelo; não há
fallback, troca de conta ou provider. Cancelar card retorna 200 de esclarecimento,
sem leitura de fatos/modelo. Mutações rejeitadas antes da admissão não alteram revisão.

## Erros e limites

Consultar a tabela completa no contrato e o JSON Schema de ErrorEnvelope. 409 exige
reconciliar GET thread e iniciar tentativa explícita; duplicata não repete resposta
ou execução. Até 256 IDs por thread, TTL até 30 min, sem evicção de ID válido;
esgotamento é 429 DEDUPLICATION_LIMIT pré-admissão, distinto de TurnContent.
Limite global de 64 sessões inclui logins em curso. Até 256 pendências globais,
uma por thread; pendência expira em até 5 min. TTL absoluto, limitado pela sessão.

No-store em respostas de aplicação, inclusive erros; DELETE 204 não tem JSON body.
Validadores não ecoam inputs. Corpo >16 KiB é 413 antes do parsing, inclusive sem
Content-Length/chunked; extras/variantes inválidas são 422. Prazo do transporte
50 s desde entrada, recepção até 5 s e runtime até 45 s. Budget de apresentação
64.000 bytes e envelope 128.000; excesso falha sem dados/cards. Sessão revogada
ou thread expirada durante execução pode retornar ErrorEnvelope 401/403/404,
sem entregar o envelope antigo. Os limites de HTTP sintaticamente malformado
anteriores ao ASGI pertencem ao parser Uvicorn, fora do contrato de aplicação.

## Schemas, mocks e evidência

```bash
python -m unittest discover -s student_agent/tests -v
python -m scripts.eval_web
python -m scripts.eval_offline
python -m scripts.eval_typed_offline
python -m scripts.eval_router
python -m scripts.eval_presentation
```

`eval_web` inicia Uvicorn em socket TCP loopback efêmero e gera em `artifacts/web/`:
9 schemas raiz, 9 exemplos de requests/envelopes reais sintéticos, validação integral
dos 9 mocks estáticos. [Cópias publicadas](../../evidence/sprint03-http/) e
[relatório](../../reports/sprint03-gate04-http.md). O teste de processo usa spawn,
pipe de readiness/stop e socket herdado; verifica uma única escuta local, exit 0,
porta fechada, teardown e logs sem segredos. Corridas usam Events/barreiras do
upstream injetado e relógio controlado, sem sleeps como oráculo.

Diferenças dos mocks: textos autorais dos mocks não são snapshots; mensagens reais
vêm do renderer. IDs/correlation/TTL são gerados pelo servidor e não têm os valores
ilustrativos dos mocks. Login de exemplo substitui a senha de fixture por placeholder.
A fixture de escolha usa outro ano/contexto, em cenário separado de A. Os nove
mocks validam dados/envelopes, sem comprovar seus efeitos; testes de socket exercitam
os efeitos locais. Gate 03 continua com 3 schemas/8 exemplos de dados preservados.

Esta é prova HTTP do adaptador com upstream controlado via httpx.MockTransport,
sem socket para backend, PostgreSQL ou autenticação de produção. Não repetir a
alegação histórica de integração real como prova deste gate. Gate 05 precisa de
nova ordem, backend consolidado e PostgreSQL descartável. Não há UI/live/P0,
RAG/WebLLM, dados reais, gasto ou alteração de confirmed_with_owners.
