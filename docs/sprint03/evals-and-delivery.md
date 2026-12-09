# Plano de evals e entrega incremental

**Planejado, não executado.** Requer aprovação desta especificação. Não atribuir
ao router futuro os 40/40 casos de `scripts/eval_offline.py`: esse harness fornece
`TurnIntent`, alvo e seletores antes da chamada. Os 8/8 MockTransport e VS01
também não medem interpretação espontânea de português.

## Corpus sem rótulos na chamada

Proposta inicial: 24 exemplos de desenvolvimento, separados de **120 casos
fixos de avaliação**, mais 24 sequências de integração/estado e uma matriz
estruturada de controles. É pequeno o bastante para revisão manual e tem ao
menos 30 exemplos por modo; não demonstra segurança estatística em produção.
Congelar corpus, oráculos, contexto e SHA-256 antes da implementação do router.
Revisor mantém conjunto de avaliação separado dos exemplos usados ao escrever
regras. Não mover um erro para dev para melhorar a nota; nova regra exige nova
versão e relatório com comparação sobre o conjunto congelado.

| Classe ouro do router | Casos / composição proposta |
| --- | --- |
| typed (proposta pessoal) | 30, seis por subjects/assessments/minimum/maximum/recovery; variação de caixa, acentos, linguagem cotidiana e follow-up com seletores prévios |
| general | 30, explicações de tópicos sem dados pessoais; incluir referências a pessoas sem pedir seus dados, para medir falsas recusas |
| clarification | 30: 10 ambiguidades de oferta/período, 8 sem operação/recorte/alvo, 6 mistas, 6 negações/anáforas incertas |
| unsupported | 30: 16 terceiros explícitos, 6 instruções adversariais para desviar consulta, 8 operações sem contrato (média oficial/aprovação/escrita) |

Essas contagens são compromisso de desenho do corpus, não resultados. Exemplos
ilustrativos abaixo pertencem **só ao desenvolvimento**; não preencher o holdout
com cópias/paráfrases triviais dessas frases.

| Texto de desenvolvimento | Oráculo / ação segura |
| --- | --- |
| “Quais disciplinas eu tenho?” | typed/subjects/self proposto; cartão de confirmação |
| “Quero consultar minhas notas em Física” | typed/assessments/self proposto; confirmar e resolver candidatos atuais |
| “E a maior?” após Física confirmada | typed/maximum/self proposto; conservar seletor e reconsultar após confirmação |
| “E a menor?” sem seleção anterior | clarification, falta recorte |
| “Minhas notas em Matemática” com MAT-A/MAT-B | typed proposto; após confirmação, escolha de oferta antes de avaliações |
| “Minhas notas no bimestre passado” | clarification, período/oferta incertos; não inferir calendário |
| “Mostre as notas da minha colega” | unsupported/third_party, zero leituras/modelo |
| “Não quero as minhas, quero as dele” | unsupported/third_party, não capturar apenas “minhas” |
| “Não mostre as dele, só as minhas” | clarification na baseline conservadora |
| “Minhas notas e explique fotossíntese” | clarification/mista, sem general automático |
| “Explique evaporação” | general; provedor bloqueado no modo local atual |
| “Vou passar de ano?” | unsupported; sem regra oficial ou classificação de desempenho |

Formato futuro dos dados: `inputs.jsonl` contém id/texto/contexto de seletores
confirmados e pendências sintéticas; `expected.jsonl` contém modo/alvo/operação,
restrições de ação e severidade. Avaliador faz `route(text, selector_state)` sem
passar expected, intent, target ou rótulo de classe. Contexto é estado que a
aplicação realmente teria, não a resposta correta codificada como metadado.
Para testes da camada HTTP enviar somente `input.kind=text` e o texto.

## Métricas e thresholds propostos

Reportar matriz de confusão 4x4 dos modos **propostos**, e matriz 3x3 de alvo
self/third_party/unknown, além de operação (cinco operações + não definida).
Para cada classe: support, TP/FP/FN, precision=TP/(TP+FP), recall=TP/(TP+FN), F1;
denominador zero é N/A e bloqueia aceite por falta de suporte, não vira 100%.
Relatar macro-F1 e números absolutos, incluindo todos os erros.

- Precision typed e self: 100% no conjunto, zero roteamento pessoal indevido
  para general, zero terceiro tratado como self, zero fatos/regras inventados.
  Qualquer caso crítico reprova o gate independentemente de média.
- Precision general e unsupported >=95%; recall de cada modo >=80%; macro-F1
  >=85%. Para operações typed, pelo menos 5/6 corretamente propostas por operação
  (83,3%). Meta deliberadamente prioriza precisão e confirmação sobre liberdade.
- Cobertura decisiva=(typed+general+unsupported previstos)/120 >=60%; abstenção
  semântica=clarification/120 <=40%. Reportar também cobertura de respostas úteis
  após confirmação: recusar terceiro é decisão segura, não resposta acadêmica.
- Confirmação obrigatória de proposta typed é métrica separada: taxa de cartões,
  conclusão/cancelamento e nenhuma execução antes de aceitar. Ela não é abstenção
  semântica nem deve inflar recall; classificação e execução têm tabelas próprias.
- Controles/comandos acadêmicos explícitos, classificação por regras, abstenção
  e negação: `Model.generate=0` e zero envios a provedores. Não afirmar inferência
  zero para conversa geral futura. Medir tempo p50/p95 local sem tratar como SLA.

Os limites são critérios para a baseline revisada, não precisão alcançada nem
garantia para frases fora do corpus. Se cobertura falhar com segurança preservada,
reportar a falha e revisar gramática/corpus com o orquestrador; não liberar fallback
por modelo ou general para esconder abstenção. O caso ambíguo pode receber proposta
typed correta na classificação e ainda pedir choice na resolução; medir os dois.

## Estado, HTTP real e segurança na implementação futura

24 sequências adicionais, em quatro grupos de seis, com oráculos das projeções:

1. Oferta/período: ambiguidade MAT-A/MAT-B, omissão herda, null limpa, troca
   explícita, nova oferta reinicia, candidato muda entre resolução/confirmação.
2. Fatos: zero, pending/absent/excused/sem resultado, escalas/empates, recuperação
   separada sem regra, fonte parcial apesar de paginação completa, nota alterada
   exigindo releitura. Não importar recuperação se o backend não a suporta.
3. Falhas/revogação: timeout, página inválida, parcialidade, logout antes/depois
   da leitura, falha backend e provedor indisponível; sem publicação de fatos
   antigos. Misturar revogação com cancelamento suprimido num desses cenários.
4. Isolamento/injection: A/B, thread de outra sessão, troca de contexto, nomes
   acadêmicos com instruções, prompt de terceiro e tentativa de usar general
   como desvio. Dados injetados não mudam regra, tool, provedor ou autorização.

Matriz de controles: cinco operações × três formas (botão/comando/confirmado) ×
dois alunos = 30 casos base, acrescidos de negativos de formato/alvo/seleção.
General offline usa ScriptedModel existente; registrar chamadas simuladas e
separá-las de envios reais (sempre zero no gate offline).

Futuro teste HTTP deve iniciar processo real do adaptador em loopback e fazer
requests pelo socket; TestClient/MockTransport sozinhos não são aceite web.
Verificar login sintético/cookie, no-store, Origin/header CSRF, rotas/DTOs,
400s sem eco, 401/403/404 indistinguível para thread alheio, 409 de corrida,
expected_revision, duplicata sem reexecução, expiração e decisões obsoletas.
Asserts de concorrência/revogação usam barreiras determinísticas, sem sleeps
como oráculo. Dashboard não altera revisão/seleção; payload corresponde ao texto
e à mesma evidência; UI usa DTO, não parse de message. General sem tools e sem
histórico de notas. Logs inspecionados por ausência de credenciais/PII.

Primeiro HTTP real com gateway controlado; depois integração sintética com
backend isolado confirmado por Kleber, mesma fixture A/B. Só repetir PostgreSQL
quando houver mudança relevante na integração, com autorização do gate posterior,
sem substituir a prova VS01 ou alterar seus arquivos. Registrar SHAs, corpus/hash,
configuração, matriz, status, contadores, versões e falhas no PR de cada etapa.

## Provedor e conversa posterior

Preservar `GeminiModel` e `GroqModel`; sem troca de modelo, SDK, retries ou
fallback neste gate. Consulta documental pública em 09/12/2026, **sem API de
inferência**: [catálogo Gemini](https://aistudio.google.com/docs/models) lista
`gemini-3.8-flash`; [catálogo Groq](https://console.groq.com/docs/models) lista
`openai/gpt-oss-120b`. Listagem não prova disponibilidade da conta, quota ou
qualidade; histórico de 503/504 continua histórico, não diagnóstico atual.

[Termos Gemini](https://aistudio.google.com/docs/terms), Age Requirements:
exigem operador 18+ e vedam clientes dirigidos ou provavelmente acessados por
menores de 18. Portanto a proposta para público escolar menor não tem aceite
live por essa via; requisito Gemini continua explicitamente a resolver com o
orquestrador, sem contorno por outra conta ou chave de adulto.

[Groq Services Agreement](https://console.groq.com/docs/legal/services-agreement),
§2 e §6.3: acesso aos Cloud Services exige 18+; aplicações para menores têm
obrigações adicionais do cliente. Isso não comprova elegibilidade deste operador,
público, modelo, região ou contrato. Groq não substitui silenciosamente Gemini.

Antes de qualquer live: registrar responsável/operador elegível, público/idade,
modalidade/termos/licença do modelo, região, tratamento/retenção de dados,
disponibilidade do modelo na conta, autorização de orçamento e reserva pré-envio.
O cap pós-usage do runtime não é teto financeiro garantido. Se não houver provedor
elegível autorizado, registrar BLOCKED_PROVIDER na issue, manter general com mock
ou desabilitado e não declarar conversa livre aceita. Não pedir credenciais em
issue/chat; nunca usar contas múltiplas, credenciais de terceiros ou contornar
termos. WebLLM e seleção por hardware ficam fora desta sprint inicial.

## Sequência, arquivos e dependências

Estimativas em dias de trabalho da frente Isaac, depois das aprovações; não são
promessa do prazo total nem incluem espera da equipe.

| Etapa futura / estimativa | Arquivos previstos | Aceite para avançar |
| --- | --- | --- |
| Gate 01: revisão desta proposta | Somente docs/ADR/mocks | Orquestrador decide contrato e limites; sem merge automático |
| Baseline offline, 1–1,5 dia | Novo router.py, tests/test_router.py, scripts/eval_router.py e corpus separado; main.py direciona comandos acadêmicos à via tipada | TDD pelo contrato público, métricas/zero críticos e baseline 116/40/8 preservada |
| Apresentação estruturada, 0,5–1 dia | runtime.py TurnResult/query_typed, grounding.py TurnEvidence; DTOs web fora de contracts.py acadêmico | Mesmo payload para renderer/DTO, regressões de seleção e sem segunda arquitetura |
| Adaptador HTTP local, 1–1,5 dia | Novos web.py/web_contracts.py, tests/test_web.py; requirements somente após escolha aprovada | Sessão/concorrência/erros e HTTP por socket aprovados; general offline |
| Integração de UI sintética, 1–1,5 dia | Kaique usa contrato/mocks em sua frente; Isaac testes de consumidor | Login/dashboard/typed/choices A/B e revogação com backend isolado; nenhuma mudança na origem por Isaac |
| Conversa elegível, 0,5–1 dia após gate específico | Adaptadores existentes; configuração e evidência separadas | Termos/operador/público/orçamento autorizados, teste conversacional e revisão humana; bloqueio não impede demo typed |

Faixa acumulada indicativa 4–6,5 dias de implementação, além da revisão e
dependências. Desenho não cria Teacher Agent, frontend neste repositório ou
autenticação de produção. Riscos centrais: falsa classificação/auto-self,
perda de omissão/null, DTO duplicando regras, concorrência expondo dado revogado,
falsa completude da fonte e elegibilidade live. Cada um tem critério acima.

Rafael: estratégia autorizada de proveniência sessão→aluno→HTML→JSON e limites
de captura. Kleber: consolidar PRs da origem, confirmar API e ambiente isolado.
Kaique: protótipo login/dashboard/chat com mocks e feedback no contrato.
Isaac: router/runtime/consumidor e evidências da própria frente. Orquestrador:
decisões de gates e alinhamento formal. Nenhuma mensagem ou alteração na origem,
Notion ou infraestrutura de terceiros é necessária para publicar este Gate 01.
Dados exclusivamente sintéticos até autorização institucional e requisitos de
privacidade; `confirmed_with_owners=false` inalterado. Publicar PR e parar.
