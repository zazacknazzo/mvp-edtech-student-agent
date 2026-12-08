# Decisões iniciais do adapter Gemini (08/12/2026)

Nota de pesquisa para #20, revista em 08/12/2026 com documentação oficial e
SDK instalado. Chamadas reais foram tentadas; geração indisponível (503/504)
impede validar a conversa. Nenhum ticket está sendo declarado concluído.

## Fontes primárias e decisões

- SDK: `google-genai==3.7.0`, [release publicada em 02/12/2026](https://github.com/googleapis/python-genai/releases/tag/v3.7.0), commit
  `8885c53edd9367eb069d9bdd4148443e64f1b826`.
  Escolha reprodutível para a sprint, não afirmação de ser a última versão.
- Modelo: `gemini-3.8-flash`, configuração via ambiente.
  [Documentação de modelo](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash)
  lista código estável, function calling, 1.048.576 tokens de entrada, 65.536
  de saída e thinking low/medium/high. Escolha low e 1536 tokens de saída
  como orçamento inicial; ajustar apenas após medir.
- Protocolo: `client.aio.models.generate_content` (GenerateContent). É a
  superfície usada para evoluir o protótipo. A API Interactions é outra opção,
  mas a migração não é necessária para este recorte. O SDK fixado utiliza
  `/v1beta/models/{model}:generateContent`; a chamada real de metadados confirmou
  `models/gemini-3.8-flash` e suporte a `generateContent`.
- [README fixado na versão](https://github.com/googleapis/python-genai/blob/v3.7.0/README.md):
  declarações de function calling em vez de callables; desabilitar execução
  automática e continuação automática. Usar duas declarações estreitas e
  validação Pydantic no executor, não confiar apenas no schema do provider.
  Retorno de tool em parte estruturada `function_response`, nunca texto que
  se faça passar por system message.
- [Function calling em GenerateContent](https://ai.google.dev/gemini-api/docs/function-calling?generate-content=true):
  schemas são um subconjunto de OpenAPI; as duas declarações rasas usam
  OBJECT/STRING e `required`. Não presumir suporte a todo JSON Schema nem
  que o provider substitua a allowlist/validação estrita do executor.
- [Thought signatures](https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures):
  reenviar conteúdo completo do candidato, incluindo assinatura opaca e ID de
  chamadas. [SDK BaseModel](https://github.com/googleapis/python-genai/blob/v3.7.0/google/genai/_common.py)
  usa serialização e validação base64 para bytes. O aplicativo mantém turns
  inteiros, sem cortar uma cadeia de chamadas no meio.
- [Tipos fixados](https://github.com/googleapis/python-genai/blob/v3.7.0/google/genai/types.py)
  e [cliente HTTP](https://github.com/googleapis/python-genai/blob/v3.7.0/google/genai/_api_client.py):
  timeout em milissegundos, `HttpRetryOptions(attempts=1)` inclui a tentativa
  inicial e desliga retries. `automatic_continuation=False` impede requests
  adicionais invisíveis. Runtime com deadline 45 s, máximo 4 rodadas e 4
  chamadas; HTTP acadêmico com 5 s por fase e SDK 15 s, sujeitos ao deadline
  assíncrono. A revisão adicionou verificação monotônica antes de aceitar
  resultado ou confirmar histórico, mesmo com cancelamento suprimido.
- Histórico: limite de 48 KB de JSON e até 5 turns anteriores inicialmente,
  proxy conservadora de tamanho, não equivalência a tokens. Não é constante
  de arquitetura; a contagem de tokens oficial deve ser verificada antes do
  gate completo. Falha de orçamento retorna abstenção em vez de cortar turno.
- Usage: campos numéricos de prompt, candidato, pensamento, cache, uso de
  tools e total quando disponíveis. Não somar total com seus componentes.
  [Preço oficial](https://ai.google.dev/gemini-api/docs/pricing) depende da
  modalidade, modelo, data e cache; custo UNKNOWN até medir e versionar
  precificação. Não inferir custo zero por ausência de usage.

## Evidências locais e limitações

- `google-genai==3.7.0` foi instalado, sem alterar o pin. `pip check` passou.
- Testes com o SDK real e HTTP controlado verificaram assinatura com bytes não
  UTF-8 preservada entre chamadas e turnos, IDs em `function_response`, uso das
  declarações, validação de campos extras, ausência de retry de 503 e de
  continuação automática, rejeição de respostas truncadas e sanitização de logs.
- Duas demos reais com fake, seis perguntas cada, tiveram cinco 503 e um 504
  por execução; o runtime retornou `UNAVAILABLE`. Portanto a qualidade factual,
  a escolha real de tools, o follow-up e a recusa adversarial continuam pendentes.
- Com outra chave de teste: metadados disponíveis, geração mínima excedeu 15 s;
  uma tentativa diagnóstica com timeout de 30 s retornou 503/alta demanda em
  10,563 s. Não houve retry automático, alteração do timeout de produção ou
  mudança de modelo. A troca de chave não desbloqueou a geração.
- Usage real não retornou; custo permanece UNKNOWN. Usage sintético foi
  validado por campos separados, sem somar total com componentes.
- O limite de 48 KB/5 turnos é uma proxy de memória, não contagem de tokens.
  A [contagem oficial](https://ai.google.dev/gemini-api/docs/tokens) continua
  pendente para o gate completo. A janela nominal não é orçamento de produto.
- Não houve chamada à Academic API ou PostgreSQL reais nesta etapa.
