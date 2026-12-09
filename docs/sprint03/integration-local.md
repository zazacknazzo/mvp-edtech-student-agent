# Gate 05-A — handoff executável para Kaique e Kleber

Ordem: [Gate 05](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/11#issuecomment-7560769467).
Base consolidada: `7410b4122a1247c468f02ed8380e0d656bf00e14`, merge exclusivo
do PR #11 no head aprovado `03889ee3b9c50ae22ea590b3f061943137ed5f69`.

**05-A: consumidor/proxy sintético. 05-B: BLOCKED_UPSTREAM / BLOCKED_FRONTEND.**
A prova de navegador usa fetch em Chrome e um documento JSON 404 para fixar a
origem. Não implementa UI e não executa o frontend de Kaique. O backend acadêmico
continua sendo `ControlledUpstream` via MockTransport. Não há PostgreSQL neste
gate. Aceite de Gate 05 depende da integração requerida e revisão do orquestrador.

## Startup da fixture e proxy

Na raiz do checkout, Python 3.12/3.14, sem carregar `.env` ou chaves:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r student_agent/requirements-web.txt
python -m pip check
python -m scripts.serve_web --development --host 127.0.0.1 --port 8765 --origin http://127.0.0.1:5173
```

Em outro terminal com a mesma venv:

```bash
python -m scripts.serve_proxy --development --port 5173 --upstream-port 8765
```

Windows: `.venv\Scripts\activate`. Portas devem estar livres; se ocupadas, escolher
outras duas e trocar o origin exato. Não encerrar serviços existentes. Bind do
agente é **127.0.0.1:8765**; origin externo é **http://127.0.0.1:5173**, sem slash.
O launcher não usa origin para determinar bind ou destino acadêmico. Um worker,
sem reload, logs de acesso desativados, sem interpretar X-Forwarded-*.

O proxy incluído encaminha somente `/student-agent/v1/*` ao porto loopback
configurado. Não serve frontend ou assets. Preserva **Host: 127.0.0.1:5173**,
Origin e Cookie; não substitui Host pela authority interna. Não compartilha
cookie jar entre consumidores, não segue redirects, não repete requests, não
abre CORS. Rejeita corpo >16 KiB, espera recepção até 5 s, timeout upstream 55 s.
Somente o upstream sintético do launcher é autorizado nesta entrega.

Quando Kaique disponibilizar seu servidor de desenvolvimento em 5173, parar
somente o proxy deste handoff e usar o proxy da própria UI. Exemplo de opção
para um servidor Vite **se essa for a ferramenta do frontend**:

```javascript
server: {
  host: '127.0.0.1', port: 5173, strictPort: true,
  proxy: { '/student-agent/v1': {
    target: 'http://127.0.0.1:8765', changeOrigin: false
  }}
}
```

Esse exemplo não comprova configuração ou execução do frontend real. O navegador
usa URLs relativas e define Origin sozinho. Não usar localhost (nome), endereço
LAN, changeOrigin:true ou origin público. Se usar ::1 externamente, configurar
`http://[::1]:5173` no agente e `--host ::1` no proxy. Essa variante não foi
executada na prova Chrome/IPv4. Não há opção de backend real nesta ordem A.

Contas fictícias: `synthetic-a`, `synthetic-b`, `synthetic-ambiguous`; senha pública
de fixture `synthetic-only`. Não são contas do backend. A/B compartilham refs,
com resultados próprios; a fixture ambígua usa outro ano e é cenário separado.
[Startup anterior](web-local.md), [contrato](web-contract.md),
[schemas congelados v0](../../evidence/sprint03-http/schemas.json),
[mocks](web-mocks.json), [fixture de transporte](../../student_agent/web_synthetic.py).

## Contrato que Kaique deve consumir

Payload **student-agent-web-v0**, rotas **/student-agent/v1**. Nenhuma extensão de
DTO neste PR: os nove schemas são idênticos aos do Gate 04. Login e criação de
thread usam SessionView/ThreadView; erros, turnos e dashboard usam seus envelopes.
Validar o shape aplicável, exigir versão exata onde declarada e falhar fechado
em versão desconhecida. `message` é somente texto para exibir.

1. Login POST `/dev/session` com username/password fictícios. Cookie opaco HttpOnly,
   SameSite Strict, Path `/student-agent/v1`, duração local até 1800 s. Usar
   `credentials:'same-origin'`, JSON e `X-Student-Agent-Request: 1` nas mutações.
   Token/grant/aluno/unidade/ano são responsabilidade do servidor.
2. POST `/threads` com `{}`. Guardar thread_id, revision, decisões e apresentações
   somente no estado da sessão da UI. Criar client_turn_id novo por ação explícita.
   Mandar expected_revision vista; uma ação em voo por thread. Não repetir POST
   automaticamente após erro de rede, 409 ou timeout.
3. `input.kind=typed` usa intent self/operation e ref **ou** query. Omitir
   subdivision_ref herda somente nas condições do runtime; null explícito limpa.
   Não preencher defaults no formulário que convertam omissão em null.
4. Texto pessoal retorna `decision` + `choices` com `field=confirm_intent`.
   Mostrar operação e **label completo do accept**, produzido pelo servidor.
   A ação usa decision.id + revision + accept booleano. Não extrair consulta,
   oferta ou período do label/message; não permitir modificar recorte no aceite.
   `field=selection/subdivision_ref/operation` são escolhas diferentes: enviar
   somente valores oferecidos naquele card, sem criar opções próprias.
5. Apresentação vem de presentation.payload. Renderizar como texto/dados, sem HTML
   não confiável; exibir source_coverage/source_updated_at. Paginação completa não
   promove cobertura de origem. Dashboard faz leitura transitória, não muda revision
   ou recorte do chat e disputa a mesma admissão do turno.
6. Login de outra conta, logout, 401/403 ou perda de sessão: limpar imediatamente
   notas, transcript local, choices, decision, thread/revision e requests pendentes.
   Ignorar respostas de uma geração de sessão anterior, mesmo se chegarem depois.
   Nunca armazenar credenciais, cookie ou token em localStorage/URLs/logs.

| HTTP | Ação do consumidor |
| --- | --- |
| 401 / 403 | Limpar dados e sessão local; exigir ação de autenticação/checar origin conforme status, sem retry automático |
| 404 | Descartar thread/recurso alheio ou inexistente; não reaproveitar card antigo |
| 409 | Consultar GET thread para reconciliar revision; descartar card obsoleto; nova tentativa somente por ação explícita |
| 429 | Mostrar limite conforme status; não trocar conta para contornar e não repetir em background |
| 503 | Mostrar indisponibilidade/provider não autorizado; zero fallback para modelo |
| 422 / 413 | Corrigir entrada/tamanho; não repetir o mesmo corpo |
| 502 / 504 / erro de rede | Resultado pode ser incerto; reconciliar thread antes de outra ação, nunca replay oculto |

Todas as respostas da aplicação têm `Cache-Control: no-store`; DELETE 204 não
possui JSON. Cache/service worker da UI não deve guardar estes endpoints.

## Confirmação pessoal e prazo

O servidor reutiliza `TurnEvidence(intent, previous)` para calcular o recorte
**sem lookup acadêmico**: operação, consulta já proposta, selector/ref já conhecido
ou oferta indeterminada. Labels não resolvem nomes de ofertas ou subdivisões.
Omissão pode herdar período; null explicita limpeza para ano inteiro; mudança de
consulta/oferta limpa herança conforme runtime. Sem filtro significa ano inteiro,
não uma promessa de fonte completa. Campos ausentes não são inventados.

Exemplo do botão existente, para exibição literal:
`Menor pontuação; dados próprios; oferta: section:10; período: subdivision:40 (herdado)`.
`DecisionView.operation` continua disponível. ID/contexto/revisão/seleção/TTL e
uso único continuam vinculados no servidor. Cancelar não lê fatos nem chama modelo.
Qualquer necessidade futura de campos estruturados de escopo exige alinhamento
com Kaique **antes** de alterar versão/DTO. [Handoff/solicitação na #7](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/7#issuecomment-7563652865).

Prazo absoluto de 50 s revalidado após operações limitadas, depois de serializar
e imediatamente antes da publicação do turno, no wire e antes de response.start.
Login tardio perde sessão local e agenda revogação remota; logout invalida localmente
antes de I/O e participa do mesmo prazo. A resposta de timeout nunca entrega dados,
cards ou cookie de login. Após publicação anterior ao prazo, se a entrega se perder
ou cruzar o prazo, o cliente reconcilia revision; não há garantia de entrega atômica
distribuída nem retirada de bytes já enviados ao socket.

Exceção explícita de envelope: um turno admitido cujo prazo vence antes do commit
encerra dedup como TIMEOUT e incrementa revision uma única vez, se sessão/thread
continuarem válidas. Descarta candidato, pendências e recorte acadêmico anterior.
O transporte devolve ErrorEnvelope 504 sem revision/dados/cards; consultar GET
ThreadView para reconciliar, sem replay automático. Timeout pré-admissão não
consome revisão ou confirmação; timeout somente na entrega de commit já concluído
não incrementa novamente. Sessão/thread revogada ou expirada não é recriada.

## Comandos de prova e teardown

```bash
python -m unittest student_agent.tests.test_web_integration student_agent.tests.test_web_proxy -v
python -m pip install -r student_agent/requirements-browser.txt
python -m scripts.eval_integration --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
```

Playwright 1.57.0 é ferramenta **opcional** da prova, não dependência do servidor;
não baixar browser. No Windows/Linux, passar caminho de Chromium/Chrome instalado.
`eval_integration` inicia agente e proxy em duas portas efêmeras loopback, abre
browser novo isolado, faz fetch same-origin com cookie real e grava
`artifacts/integration/browser-proxy.json`. Fecha browser, encerra ambos servidores,
verifica proxy fechado e ausência de tokens sintéticos ativos. Nenhum backend/PG.
Testes verificam autoridade, 401/403/404/409/429/503, concorrência por Events,
cookie não compartilhado e zero replay. Não substituem testes do frontend real.

Para o startup manual: logout via DELETE `/session`, Ctrl+C **nos dois processos
criados acima**. Reiniciar apaga todas as sessões/threads em memória. Nenhum volume,
banco ou container é criado; nada preexistente precisa ser removido/resetado.

## Gate 05-B — dependências explícitas

Em 09/12/2026, origem main `2982e2efd5c7a0b2f49760e45fd60e116aa21e53` e
PR #33 OPEN, head `991ad5ab7a8ea93264a16c66764017b433d0ad1b`, base
`170209546cb571104f15ca8b0c3acac6a4b4852c`, somente conferidos por leitura.
[Solicitações a Kleber/Rafael e bloqueio na #4](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/4#issuecomment-7563628534).
Confirmação exata de SHA, API, mapeamento/proveniência e ambiente descartável
permanecem pendentes. `confirmed_with_owners=false`. Frontend de Kaique não foi
disponibilizado com URL/SHA/comando no checkpoint lido; solicitado na #7.

Não executar 05-B até cumprir essas condições. Depois, usar backend pinado,
PostgreSQL novo e fixtures/importador/migrations VS01, com credenciais/portas
próprias. Demonstrar HTTP real entre serviços e UI real quando disponível, A
0/8.50 e B 9.50/2.25, mínimos 0/2.25, isolamento, revogação/falhas, cobertura
parcial versus paginação e escolha em fixture separada. Nenhuma autorização de
merge da origem/PR33, alteração de backend ou dados reais. Prova VS01 anterior é
separada; não reexecutada nem apresentada como esta integração. Parar no novo PR
para revisão; não declarar Gate 05 aceito, P0/live, produção ou Gate 06.
