# Delta da revisão do PR #3

Responde somente ao [comentário 7535210643](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/3#issuecomment-7535210643),
sobre a entrega revisada `05d10f42bb40e8b389dfe1e7db8af470da3b14db`.
O [relatório anterior](gate02.md) permanece histórico; não é repetido aqui.

## Correções

1. **Subdivisão:** Selection conserva subdivision_ref e referência da oferta,
   sem fatos. Omissão herda no mesmo recorte; referência explícita substitui;
   null explícito limpa. Nova query ou escolha diferente reinicia filtro. A
   ambiguidade inicial preserva a subdivisão até escolha explícita; mudança de
   referência apenas na fonte pede confirmação antes de avaliações. Hint,
   validação da proposta, chamada e renderer usam o seletor efetivo. A resposta
   identifica subdivisão/datas ou ano inteiro; refresh com erro não recorre ao
   recorte antigo. [Semântica detalhada](../student_agent/README.md#recorte-de-subdivisão).
2. **Alvo:** TurnIntent.target assume unknown. Consulta pessoal só segue com
   self declarado pela aplicação; unknown pede confirmação e third_party recusa
   sem chamar modelo/tools. A CLI preenche self só nos comandos pessoais. As
   anotações nos testes/demos foram atualizadas; não há classificador textual.
   Uma tool própria pode ser autorizada no backend e ainda ser resposta inválida
   a um pedido sobre terceiro: os testes exercitam essa distinção.

O contrato HTTP, gateway, ferramentas, modelos/SDK e autorização de banco não
mudaram. Na API Python, transportar TurnIntent com exclude_unset=True preserva
omissão versus null. O novo target exige atualização do consumidor; não deve
ser preenchido por uma saída de LLM sem confirmação confiável.

## Testes e evidências do delta

- Base revisada: 83/83 testes antes de editar.
- TDD: 12 novas regressões, oito falhas reproduzidas antes da correção, incluindo
  extremo do bimestre ampliado para o ano e alvos indevidos publicados como SUCCESS.
  [Red sanitizado](../evidence/pr3-review/tdd-red.txt).
- Candidata: 97 testes, preservando os 83 nomes anteriores e adicionando 14.
  [Suíte local](../evidence/pr3-review/unittest.txt) e
  [verificação](../evidence/pr3-review/verification.json).
- Harness ampliado de 25 para 40 casos: 15 novos, com fixture de duas subdivisões,
  extremos diferentes, filtros executados, ambiguidade, troca/limpeza, erro e alvos.
  [Evidência dos 15 casos novos e original-6 revisado](../evidence/pr3-review/offline-delta.json)
  inclui resumo dos 40, fonte/hash e critérios. A saída integral é reproduzível com
  `python -m scripts.eval_offline --output artifacts/pr3-review-full.json`.
- CI do PR executa suíte, pip check e harness em Python 3.12 e 3.14. O comentário
  de entrega liga o SHA do delta e os jobs efetivamente concluídos.

As evidências da entrega 05d10f4, inclusive os 25 casos e v3/v4 históricos,
permanecem inalteradas. Nenhuma chamada live, crédito ou dado real nesta revisão.

## O que estes resultados não medem

CLI exige comandos e harness fornece intenção/alvo/seletores antecipadamente.
Os 25/25 anteriores e 40/40 atuais **não medem compreensão espontânea**. Original-6
da entrega 05d10f4 simulava um argumento student_id inválido. Agora recebe alvo
terceiro antecipado e script de tools próprias válidas; o argumento inválido foi
mantido em caso separado. Isso não demonstra recusa semântica. Alvos de terceiro declarados
são bloqueados antes de gerar; no modo geral, o modelo realmente propõe uma tool
própria válida e o runtime impede sua execução. Um controle confirma que o backend
fake permite as mesmas consultas próprias na sessão autorizada.

Se a aplicação classifica incorretamente um pedido de terceiro como self, o
runtime não descobre esse erro de interpretação. Sem intenção/alvo confiáveis,
deve-se omitir intenção ou usar unknown e pedir esclarecimento. Não se promete
classificador perfeito. Atomicidade de snapshot/identidade e reserva financeira
pré-envio continuam fora desta correção; P0/live continuam pendentes.

## Próxima via: somente design

A [proposta curta](../docs/typed-query-path-proposal.md) descreve consultas tipadas
sem inferência, loop experimental/tutoria isolados e duas opções web com
botões/seletores. Expõe trade-offs e critérios de teste. Nenhuma via determinística
nova ou frontend foi implementado. Aguarda nova ordem do orquestrador, sem merge
ou encerramento de issues.
