# Instruções para agentes

## Leitura inicial

Leia `README.md`, `CONTEXT.md` e `docs/HANDOFF.md` antes de alterar código.
O contrato externo está em `docs/academic-api-v1.md`; origem e commits de
referência estão em `docs/provenance.json`.

## Escopo e invariantes

Este repositório contém somente a frente do Isaac: Student Agent e consumidor
da API acadêmica. Não implementa backend, parser SUAP, banco ou frontend.

- LLM solicita operações; runtime controla execução; backend autoriza.
- Identidade, unidade, permissões e sessão são contexto confiável da aplicação.
  Nunca são argumentos escolhidos pela LLM.
- Somente as duas tools de leitura autorizadas; sem conexão SQL/ORM.
- Não inventar valores, regras acadêmicas, completude ou causas para estados.
- Preservar zero, absent, excused, pending e ausência de resultado como distintos.
- Preservar oferta, período, escala, matrícula temporal e original/recuperação.
- Usar somente dados fictícios nas demonstrações e evidências deste recorte.
- Nenhuma credencial, conteúdo privado ou dado real em código, issues ou logs.
- Falhas observadas devem permanecer nos relatórios; SUCCESS técnico não é aceite.

## Trabalho e verificação

Verifique `git status` antes de editar e preserve trabalho não relacionado.
Use branches e PRs pequenos. Para alterações funcionais, reproduza o problema
no contrato público do runtime/gateway/adapter antes da correção, quando aplicável.

```bash
python -m unittest discover -s student_agent/tests -v
python -m pip check
```

Os testes determinísticos não fazem chamadas reais a providers nem à API acadêmica.
Demos live são separadas e exigem configuração local autorizada. Preserve
turnos, tool IDs e metadados exigidos por cada provider; não use retries ocultos.

## Coordenação e aceite

Orquestrador/proprietário: `@zazacknazzo`. Registre decisões, critérios e evidências
em Issues/PRs deste repositório. Não encerre issues do repositório de origem como
efeito da publicação deste recorte. A validação atual é parcial; consulte o handoff.
Integração com API/PostgreSQL reais é uma etapa posterior, fora da validação publicada.
