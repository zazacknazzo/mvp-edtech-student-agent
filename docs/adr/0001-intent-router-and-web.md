---
status: accepted
---

# Intenção separada de inferência e autorização

Na Sprint 03 / VS 02, propomos um router conservador de português que produz
intenção/alvo ou abstenção, separado da política de provedor. Controles e comandos
acadêmicos explícitos usam `Runtime.query_typed`; propostas pessoais em texto
exigem confirmação estruturada antes da execução, e só a sessão verificada no
servidor cria `AccessContext`. Reutilizamos `TurnIntent`, `TurnEvidence`, projeção,
renderer e gateway existentes: um classificador pode sugerir o que consultar,
mas não pode autorizar, inventar seletores ou publicar fatos do histórico.

Regras pequenas sem nova dependência oferecem cobertura limitada e auditável;
classificador local treinado e classificação por modelo ficam como alternativas
a avaliar se o corpus mostrar necessidade. General só é escolhido positivamente,
nunca como fallback de consulta pessoal, mista ou ambígua. Essa separação custa
um cartão de confirmação, mas evita confundir precisão semântica, elegibilidade
de provedor e permissão do backend. Híbrido e roteamento por hardware ficam fora.

Contrato web proposto em [sprint03/web-contract.md](../sprint03/web-contract.md);
decisões operacionais e alternativas em [router.md](../sprint03/router.md).
Arquitetura aceita na [revisão do PR #8](https://github.com/zazacknazzo/mvp-edtech-student-agent/pull/8#issuecomment-7557992031).
Implementação web e aceite de produto/live dependem dos gates posteriores.
