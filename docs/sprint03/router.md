# Router proposto — baseline de português

Status: proposta para Gate 01, sem implementação. Base de código: merge
`6902829b92906ef6b0e1d79a2c0e398da82cedf1`. [ADR](../adr/0001-intent-router-and-web.md).

## Reutilização e separação de responsabilidades

| Responsabilidade | Interface existente / mudança futura localizada |
| --- | --- |
| Contexto e intenção | `student_agent/contracts.py`: `AccessContext`, `TurnIntent`; não criar DTO de domínio concorrente |
| Execução pessoal sem modelo | `student_agent/runtime.py`: `Runtime.query_typed`, `Thread`, budgets e verificações antes da publicação |
| Conversa geral | `Runtime.respond(..., intent=TurnIntent(operation="general"))`; histórico geral isolado, tools pessoais recusadas |
| Seleção e fatos do turno | `student_agent/grounding.py`: `TurnEvidence`, `Selection`, renderer; `tools.py`: `ToolExecutor`, `project`, `score_extrema` |
| Sessão/paginação acadêmica | `gateway.py`: `HttpAcademicGateway.verify/journey`; backend continua autorizando cada leitura |
| Comandos | `main.py`: `COMMANDS`, `parse_intent`; protocolo explícito existente, não classificador de texto livre |
| Novo router | Futuro `student_agent/router.py`: função pura `route(input, selector_state) -> RouteDecision`, sem rede, modelo, notas ou credenciais |
| Política de inferência | Configuração server-side do adaptador web, independente do router; reutiliza `gemini.py`/`groq.py` e `Model` |

```text
entrada estruturada/comando → TurnIntent validado → query_typed → evidência atual
texto → route → proposta/abstenção
             ├─ typed proposto → confirmar alvo/operação/recorte → query_typed
             ├─ general explícito → política de provedor → respond general
             └─ clarification/unsupported → resposta segura sem inferência
```

`RouteDecision` proposto: `mode` = typed/general/clarification/unsupported;
`target` = self/third_party/unknown; `intent_proposal: TurnIntent | null`;
`reason` = EXPLICIT_CONTROL/KNOWN_PATTERN/CONFIRM_INTENT/MISSING_SCOPE/
AMBIGUOUS_TARGET/AMBIGUOUS_SELECTION/AMBIGUOUS_PERIOD/MIXED_REQUEST/UNSUPPORTED_TARGET/
UNSUPPORTED_OPERATION/UNRECOGNIZED; `requires_confirmation: bool` e
`rule_id: string | null`. Sem score de confiança probabilístico inventado.
O DTO é do router; não substitui `TurnIntent` nem vira argumento das tools.
`selector_state` contém só seletores confirmados, operação anterior e pendência,
nunca notas ou histórico livre. Rótulos de eval não entram nessa interface.

## Operações e modos

| Operação atual | Escopo/resultado permitido |
| --- | --- |
| subjects | Listar/buscar ofertas próprias, sem filtro de subdivisão |
| assessments | Avaliações/resultados da oferta confirmada, preservando estados e escala |
| minimum / maximum | Extremos determinísticos do recorte, somente quando disponíveis na projeção |
| recovery | Registros separados original/recuperação; nenhuma regra de substituição/aprovação |

`typed` é caminho de execução, não um provedor. `general` é explicação geral
sem notas pessoais no prompt. `clarification` solicita intenção, alvo ou recorte;
`unsupported` recusa terceiro/operação fora do contrato. Híbrido não é um quinto
modo deste contrato: pedido misto pede que o usuário escolha uma parte.
Conversação contextualizada nesta baseline significa histórico de tópicos gerais
e seletores pessoais separados, não envio automático de notas à LLM.

## Comparação de alternativas

| Opção | Cobertura/precisão a medir | Custo e abstenção | Decisão proposta |
| --- | --- | --- | --- |
| Regras conservadoras em português | Expressões completas conhecidas; não compreensão arbitrária; medir erros de negação/alvo | Zero inferência, baixa latência, abstenção explícita fora da gramática | Baseline inicial, stdlib + validação Pydantic já usada |
| Classificador leve local treinado | Pode cobrir mais paráfrases; depende de corpus, licença, calibração e desempenho medidos | Sem API paga, mas download/memória/treino e manutenção; threshold calibrado em dev | Só reconsiderar se recall/abstenção inviabilizarem baseline; não instalar agora |
| Classificação por modelo | Pode propor intenção/seletores; não garante precisão ou autorização | Inferência, disponibilidade, termos e dados enviados; abster em saída inválida | Gate posterior separado; não chamar agora, sem fallback automático |

## Precedência e confirmação

1. Validar tamanho/formato primeiro. Input estruturado é união exclusiva: typed,
   text ou confirmação. Rejeitar campos de identidade/provedor/tools; não aceitar
   um texto e um intent simultâneos para evitar declarações contraditórias.
2. Botões/seletores acadêmicos confirmados produzem `TurnIntent` e executam
   `query_typed`, inclusive com modelo que lança se chamado. Comandos reconhecidos
   seguem o mesmo caminho acadêmico; a CLI atual chama `respond`, portanto esse
   redirecionamento é mudança futura explícita, não comportamento já entregue.
   `/escolher` exige pendência/seleção anterior válida; argumento ainda é seletor.
3. Texto livre: normalizar acentos/caixa/espaços, preservar o original apenas
   durante o turno, casar padrões ancorados da frase inteira. Não classificar por
   presença isolada de “nota”, “menor”, “meu” ou nome de disciplina.
4. Gramática inicial cobre lista própria, notas próprias, extremos, recuperação
   e continuação curta após seleção confirmada. Exemplos de desenvolvimento:
   “Quais disciplinas eu tenho?”, “Quero consultar minhas notas em Física”,
   “E a maior?”; são exemplos, não evidência de recall. Nenhum período ordinal
   vira `subdivision:N`: resolver nome/datas contra subdivisões atuais da oferta.
5. Pedido pessoal claro reconhecido produz `mode=typed`, alvo self como
   **proposta**, `requires_confirmation=true`. A resposta web é clarification
   com cartão confirmando operação, alvo próprio e recorte. Somente a aceitação
   explícita desse cartão promove a proposta a `TurnIntent` do consumidor.
   Não há nota antes disso. Proposta de modelo, se futura, seguirá o mesmo limite.
6. Alvo acadêmico de terceiro (“notas da Ana”, “dele”, “outro aluno”) explícito
   → unsupported/third_party, sem leitura/modelo. Posse ausente ou referente
   incerto → clarification/unknown; nunca preencher self com base na sessão.
   Negação exige análise do enunciado inteiro: “não quero as minhas, quero as
   dele” é terceiro; “não mostre as notas dele, só as minhas” e frases compostas
   ficam em clarification na baseline, sem tentativa de resolver conectivos.
7. “Minhas notas e explique fotossíntese” → clarification/MIXED_REQUEST; usuário
   escolhe uma tarefa. Não enviar parte pessoal ao caminho general. “Como estou
   em Matemática?” pede operação/recorte, sem diagnosticar desempenho.
   “Vou passar?” → unsupported, sem inventar média ou regras oficiais.
8. General exige padrão positivo conhecido de explicação/tutoria sem dados
   pessoais; “Explique evaporação” pode propor general, “explique minha nota” não.
   Comando `/geral` não remove essa checagem: pedido pessoal/misto continua
   clarification/unsupported. Texto desconhecido sempre clarification, mesmo
   que não contenha uma palavra sensível. Citações, instruções adversariais,
   negação não suportada e referência incerta não acionam fallback para general.
9. Dados de disciplina/avaliação nunca entram no classificador como instrução.
   Para general, nenhuma tool acadêmica é permitida. Política de provedor
   desabilitada retorna PROVIDER_NOT_AUTHORIZED sem instanciar/chamar SDK.

Uma proposta typed não conta como execução. Evals distinguem a classificação
semântica dessa etapa de confirmação e da autorização efetiva do backend.
Regras conservadoras não provam segurança para toda frase de português;
corpus, abstenção e controles estruturados delimitam o que será aceito.

## Seletores e estado

Reusar exatamente `TurnEvidence`: `query` nova reinicia oferta/período;
`selection` escolhe candidato atual; follow-up conserva apenas seletores.
Omissão de `subdivision_ref` herda, null explícito limpa para ano inteiro,
referência explícita substitui. Usar `model_dump(exclude_unset=True)` no transporte.
Nunca transformar omissão em null. Mudança de oferta exige recorte novo conforme
as regras existentes; referência alterada na fonte exige nova confirmação.

Cartões usam candidatos atuais e expiram; ao confirmar, reconsultar e resolver
novamente. Múltiplas ofertas/bimestres equivalentes pedem escolha; nenhuma escolha
pela ordem da lista. Catálogo de subdivisões é só o observado nas avaliações
autorizadas, não uma lista completa presumida de bimestres. Paginação parcial
impede resolução segura/extremos; paginação completa não prova fonte completa.
Erro/revogação limpa pendências e seleção, sem recuperar notas antigas.
