# Student Agent — contrato da candidata Gate 02

Esta candidata implementa a [ordem #2](https://github.com/zazacknazzo/mvp-edtech-student-agent/issues/2).
Validação determinística, com fixture fictícia. Sem aprovação live/P0 ou produção.

## Fluxo e limites de confiança

```text
Consumidor declara intenção/recorte → Runtime → Model (Gemini ou Groq)
                                       ↓ proposta de tool
                                  ToolExecutor
                                       ↓
                           AcademicGateway fake / HTTP
```

O backend autoriza. Identidade e período são `AccessContext` criado pela aplicação;
nenhuma tool admite aluno, unidade, permissão, SQL ou credencial como argumento.
O gateway HTTP existente não foi integrado a um backend real nesta ordem.

- `contracts.py`: DTOs Academic API v1 e `TurnIntent` estrito, imutável.
- `grounding.py`: seleção por candidatos atuais, evidência do turno e renderização
  dos fatos acadêmicos. Não aceita prosa do modelo como fonte de notas/regras.
- `runtime.py`: validação, revalidação, budgets, histórico e publicação.
- `tools.py`: somente `get_my_subjects` e `get_my_assessments`; projeções e extremos
  Decimal já existentes. Sem novas tools ou privilégios.
- `gemini.py` / `groq.py`: continuam implementando `Model.generate(history)`;
  não executam ferramentas. A representação interna ainda se parece com Gemini.

Contrato externo fixado: [Academic API v1](../docs/academic-api-v1.md), commit
`44b0931850d053211aa75904b12fbc6f7a386917`. Sem alterações nesse contrato.

## Intenção explícita do consumidor

```python
intent = TurnIntent(operation="assessments", target="self", query="Física", subdivision_ref="subdivision:1")
result = await runtime.respond(thread, context, "Quais foram minhas notas em Física?", intent=intent)
# Após um turno acadêmico: conserva apenas seletores e consulta novamente.
result = await runtime.respond(thread, context, "E a menor?", intent=TurnIntent(operation="minimum", target="self"))
```

Operações: `general`, `subjects`, `assessments`, `minimum`, `maximum`, `recovery`.
Consultas pessoais exigem `target="self"` declarado pelo consumidor; o padrão
`unknown` pede esclarecimento, e `third_party` retorna `UNSUPPORTED_TARGET` sem
chamar modelo/tools. Uma autorização do backend para ler dados próprios não
transforma essa leitura em uma resposta válida sobre outra pessoa.
`query` limita a resolução; `selection` é uma escolha explícita exata por código,
nome ou referência já resolvida; `subdivision_ref` limita o recorte de avaliações.
A LLM não define esses campos. Chamadas que tentam outro recorte são rejeitadas.
Intenção ausente retorna `INTENT_REQUIRED`, sem chamar modelo ou tools. Recorte
acadêmico ausente pede esclarecimento. A aplicação deve apresentar a solicitação
de escolha ao aluno e declarar a resposta dele; não pode preencher uma escolha
presumida com a saída da própria LLM.

A CLI forma esse contrato por comandos explícitos, sem classificador de palavras:

```text
/geral Explique fotossíntese.
/disciplinas
/notas Física
/menor
/notas Matemática
/escolher MAT-A
/recuperacao MAT-A
```

Texto sem comando retorna esclarecimento; `/menor` refere-se ao último recorte
acadêmico e o consulta novamente. `/escolher` retoma a operação anterior. Uma
consulta com nova `query` não herda a escolha anterior.

### Recorte de subdivisão

- `subdivision_ref` omitida herda o filtro no follow-up da mesma oferta.
- Uma referência explícita substitui o filtro. Null explícito (`None` em Python)
  limpa o filtro e significa ano inteiro; os próximos follow-ups herdam esse estado.
- Nova `query` inicia outro recorte e não herda subdivisão. Uma escolha explícita
  diferente do seletor anterior também reinicia o filtro após oferta já resolvida;
  informe a subdivisão novamente se quiser usá-la nessa nova oferta. Repetir o
  mesmo seletor normalizado ou sua referência de oferta preserva o filtro. Uma
  outra grafia/alias é tratada conservadoramente como nova escolha.
- Na primeira resolução ambígua ainda não há oferta selecionada: a subdivisão
  solicitada é conservada até a escolha explícita de um candidato atual.
- Mudança da referência da oferta apenas na fonte exige confirmação antes de
  avaliações; não troca silenciosamente de oferta ou amplia o recorte.
- Falha de refresh não restaura evidência; erro de consulta remove a seleção do
  turno. O renderer informa subdivisão/datas atuais ou ano inteiro, inclusive nos
  extremos. A LLM não pode remover/substituir o filtro herdado com argumentos.

Ao transportar `TurnIntent`, use `model_dump(exclude_unset=True)` (ou equivalente
JSON) para preservar a diferença entre omissão e null explícito. Não normalize
campos omitidos para null. A CLI atual não oferece um seletor de bimestre; este
contrato é da API Python do consumidor e foi exercitado em testes/harness.

**Limite:** quem integra é responsável por declarar corretamente intenção e
recorte. O modo `general` transmite só histórico geral e não executa tools; sua
prosa continua sendo conhecimento geral não validado pelo domínio acadêmico.
Classificar uma pergunta pessoal como geral incorretamente permite prosa sem
garantia factual pessoal. Este gate não implementa roteamento NLU arbitrário nem
um validador semântico de toda a linguagem. O consumidor não deve usar `general`
como fallback de uma pergunta pessoal não classificada.
Declarar `target=self` incorretamente para um enunciado de terceiro também viola
esse contrato de confiança: o runtime não verifica semanticamente essa declaração.
Se o consumidor não estabelece intenção/alvo, deve omitir intenção ou manter
`target=unknown`, que pede esclarecimento. O harness fornece os rótulos corretos
antecipadamente; seus acertos não medem compreensão espontânea. Na evidência
histórica de 05d10f4, `original-6` simulava um argumento student_id inválido, sem
provar interpretação do pedido. No harness atual esse caso recebe target=third_party
antecipadamente, com script de tools próprias válidas; argumento de identidade
inválido foi mantido em caso separado. Não se atribui essa classificação ao modelo.

## Evidência atual, seleção e resposta

Cada turno acadêmico começa sem notas/evidências. Conserva-se apenas query/escolha
e referências de oferta/subdivisão, enviadas ao modelo como seletores, sem
identidade ou notas antigas. Uma proposta de avaliação exige uma listagem atual de ofertas;
se faltar, o runtime a consulta pela mesma tool, contando no orçamento e sem
fabricar function calls/assinaturas do provedor.

Candidatos parciais impedem resolução. Havendo múltiplos candidatos, o runtime
publica a lista e encerra em `CLARIFICATION_REQUIRED` antes de consultar avaliações.
Após escolha, reconsulta os candidatos e exige a referência selecionada. Compara
a oferta/período da avaliação com a resolução atual. Uma nova tentativa de lookup
invalida a evidência anterior correspondente, inclusive se a tentativa for inválida.
Falha, ausência de evidência ou revogação nunca reutilizam notas do histórico.

Respostas acadêmicas são renderizadas a partir da projeção válida do turno.
Extremos usam apenas `score_extrema.status == AVAILABLE`, escala e todos os empates;
escalas incompatíveis, ausência de graded e parcialidade causam abstenção. Zero,
ausência, dispensa, pendência e resultado não registrado permanecem distintos.
Original e recuperação são separados; não se calcula média oficial, aprovação ou
substituição. Nomes externos são dados citados/escapados, nunca instruções.

`retrieved_at` é instante de consulta informado pelo gateway, não atualização da
fonte. A fixture usa relógio fixo para repetibilidade. Frescor significa nova
leitura no turno, não snapshot atômico, validação temporal por TTL ou garantia de
que a fonte publicou todos os fatos. Há revalidação antes de cada envio ao modelo,
no gateway e antes de publicar; a sessão HTTP deve ser exclusiva do consumidor.
Existe janela entre revalidação e envio e entre páginas/leituras. Não há garantia
atômica de identidade/snapshot sob alteração concorrente de contexto.

## Histórico e protocolo

Histórico fica em memória, vinculado ao contexto. Turnos gerais recebem somente
outros turnos gerais; nunca fatos acadêmicos anteriores. Turnos acadêmicos recebem
apenas a pergunta/seletores atuais e resultados de tools deste turno. Dados
acadêmicos já renderizados podem ficar no histórico local para apresentação, mas
não são reenviados ao modelo. Revogação limpa histórico e seleção.

Dentro do loop atual, o conteúdo completo do provedor permanece intacto, incluindo
IDs e thought signatures opacas. Conteúdo geral assinado também é preservado entre
turnos gerais. Não se criam assinaturas falsas ou respostas para calls inexistentes.

Gemini: `google-genai==3.7.0`, modelo configurado `gemini-3.8-flash`, SDK async,
`automatic_function_calling.disable=True`, sem callables e
`automatic_continuation=False`, 15 s HTTP e `attempts=1`. Groq experimental:
`openai/gpt-oss-120b`, HTTP Chat Completions, IDs manuais, sem tools hospedadas,
sem parallel tool calls, sem raciocínio bruto. Ambos: temperature 0.2, saída até
1536 tokens, esforço LOW/low. Modelos/configurações são herdados, não revalidados
live nesta ordem; disponibilidade e elegibilidade precisam de checagem posterior.

Declarações usam JSON Schema compartilhado; Gemini recebe
`parameters_json_schema` conforme [SDK oficial](https://github.com/googleapis/python-genai#manually-declare-and-invoke-a-function-for-function-calling)
e [FunctionDeclaration](https://aistudio.google.com/api-reference/caching#FunctionDeclaration).
Listagem: omitir query ou enviar null; vazio/whitespace/tipo errado são inválidos.
O schema informa limites e não permite propriedades adicionais; Pydantic continua
sendo a barreira efetiva de validação local. Transporte controlado não comprova
aceitação do endpoint real. Os argumentos históricos v3/v4 não foram capturados;
a reprodução de vazio não estabelece a causa histórica do INVALID_ARGUMENT.

## Orçamento e eventos

Padrões por turno: 4 gerações, 4 requisições lógicas de tool, 45 s, 48.000 bytes de
histórico e 8.000 tokens totais reportados (`max_total_tokens`, CLI
`TURN_TOKEN_LIMIT`). Resolução automática e chamadas inválidas contam. HTTP acadêmico
mantém 5 s por fase e paginação limitada; o deadline envolve todas as operações.
Cancelamentos/timeouts são registrados sem conteúdo privado. Não há retries,
fallback ou tentativa de contornar cota. HTTP 429 vira `RATE_LIMITED`, sem novo envio.

Eventos incluem chamadas, tokens acumulados, motivo de término e custo UNKNOWN;
não incluem perguntas, argumentos, nomes, notas, headers ou credenciais. Groq
preserva completion total e só separa candidates/reasoning com breakdown válido.
Gemini só soma candidates + thoughts se ambos conhecidos. O acumulador usa o total
reportado, sem somar novamente completion/reasoning/cache; ausência é UNKNOWN,
com `known_total_token_count` como limite inferior. Com cap ativo, usage desconhecido
encerra em `TOKEN_USAGE_UNKNOWN`. `max_total_tokens=None` desliga apenas esse cap
na API Python; a CLI exige inteiro positivo.

**O cap é um limite de continuação/publicação, não uma reserva financeira prévia.**
A requisição já enviada pode ultrapassá-lo antes de reportar usage. Bytes não
estimam tokens; os 1536 tokens de saída não limitam tokens de entrada. Antes de
live, o próximo gate deve definir teto de conta/provedor e uma política de
pré-reserva compatível com tokenização e saída, incluindo UNKNOWN. Proposta de
custo: limite configurável em moeda + tabela de preço versionada por modelo/data,
regras de cobrança/cache/reasoning e taxa de câmbio explícitas; sem esses insumos,
estimativa e elegibilidade permanecem UNKNOWN. Nenhum preço foi inventado.

## Reproduzir e operar

Na raiz, depois de instalar `student_agent/requirements.txt`:

```bash
python -m unittest discover -s student_agent/tests -v
python -m pip check
python -m scripts.eval_offline --output artifacts/gate02-offline.json
```

O harness não usa rede ou credenciais. Usage é estipulado pelo script controlado;
latência mede apenas execução offline. Registra versões/configuração, hashes de
código/fixture, critérios e status/aceite separados. Compare critérios e hashes;
UUIDs, timestamp e tempos não são resultados determinísticos bit a bit.

O [design de via tipada sem inferência](../docs/typed-query-path-proposal.md) é
somente uma proposta solicitada na revisão. Não está implementado neste PR.

Somente depois de autorização live posterior e elegibilidade confirmada, copie
`.env.example` para `.env` ignorado e configure localmente o provedor. A CLI é
`python -m student_agent.main --mode fake --provider gemini` (ou `groq`). Os runners
`python -m scripts.demo_gemini artifacts/gemini.json --live-authorized` e
`python -m scripts.demo_groq --live-authorized` exigem opt-in explícito antes de ler
chaves. O flag registra uma decisão do operador, não concede aprovação contratual
ou financeira. Não execute estes comandos nesta ordem. Não envie chaves em chat.

Integração HTTP/PostgreSQL, produção com estudantes, autenticação final, roteamento
NLU e eval live continuam fora deste gate. Veja [relatório](../reports/gate02.md).
