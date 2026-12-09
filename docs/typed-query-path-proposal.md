# Proposta: consultas tipadas sem inferência

Design solicitado na [revisão do PR #3](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/3#issuecomment-7535210643).
**Não implementado; depende de nova ordem.** Não inclui frontend neste PR,
WebLLM, mudança de provedor, SQL ou novo contrato/autorização de backend.

## Caminho proposto

Consumidor confirma operação, alvo próprio, oferta e subdivisão/ano inteiro em
campos estruturados. Um serviço de consulta tipada valida esses seletores, consulta
o gateway com contexto da aplicação, resolve candidatos atuais, executa somente
as duas operações de leitura existentes e usa projeção/renderer determinísticos.
Não chama `Model.generate`. O backend continua autorizando cada leitura.

Isso elimina tokens, falhas de inferência e escolha de operações pelo provedor
nessa via. Custo zero refere-se à **inferência LLM**, não a hospedagem, rede ou
backend. Continuam necessários deadlines, limites de leitura, tratamento de
partial, seleção ambígua, política de herdar/substituir/limpar subdivisão e
revalidação de contexto. Nenhum snapshot atômico é presumido.

O loop de ferramentas atual fica experimental para entrada livre; uma proposta
da LLM de intenção/seletores não é autoridade. Quando houver dúvida, a aplicação
mostra um cartão de confirmação ou pede esclarecimento antes de promover para
uma operação pessoal tipada. Tutoria geral permanece isolada, sem recebimento
automático de notas/histórico acadêmico e sem executar tools pessoais.

## Opções de interface web para o próximo gate

| Opção | Benefício | Custo/limite |
|---|---|---|
| Painel de consultas com botões, oferta e período + aba de conversa geral | Mapeamento explícito para operações tipadas; separação clara de escopo; sem NLU para consultas | Mais navegação e menor liberdade de formular consultas compostas |
| Conversa com cartões de consulta e seletores, mais área livre isolada | Mantém uma superfície de conversa; confirma operação/escopo/alvo de forma visível | Mais estados de interface e risco de confundir resposta geral com fato pessoal; precisa sinalização e confirmação claras |

Sugestão para avaliação: começar pelo painel/aba separados, ou cartões que nunca
executem sem seleção/confirmação explícitas. Os seletores de oferta devem vir de
leitura autorizada atual; as subdivisões só podem ser oferecidas quando conhecidas
no contrato disponível, sem inventar endpoint de catálogo ou completude a partir
de página parcial. Alterar oferta reinicia período ou exige sua nova confirmação.

## Critérios para uma futura implementação

- Teste com `Model` que lança se chamado: todas as operações tipadas válidas
  continuam funcionando com zero chamadas de inferência.
- Mesmas garantias de contexto, escopo temporal, estados, escalas, empates,
  recuperação, abstenção parcial e autorização; falha não recorre ao modelo para
  inventar fatos nem a outro provedor.
- Testes de consumidor para alvo desconhecido/terceiro, confirmação de seleção,
  mudança de período/oferta e isolamento da conversa livre.
- Evals da via tipada separados dos de NLU/tutoria; rótulos fornecidos pela
  interface não contam como compreensão espontânea de linguagem.
- Para o gate de inferência real: elegibilidade contratual, autorização de
  orçamento e reserva pré-envio. O cap pós-usage atual não vira teto financeiro.

O PR atual corrige seletores e alvo no runtime existente. Esta proposta não
antecipa aprovação para construir a via, UI ou integração real com Kleber.
