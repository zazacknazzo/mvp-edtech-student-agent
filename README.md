# MVP_EDTECH — Student Agent

Recorte independente da frente de IA do Isaac: agente do aluno, tools acadêmicas
de leitura, gateway fake/HTTP e adaptadores Gemini/Groq. Origem:
[FaellEmiliano/MVP-Projeto](https://github.com/FaellEmiliano/MVP-Projeto),
branch `feat/student-agent-sprint-02`, base `d0741d5` e revisão não commitada
publicada aqui a pedido do proprietário. Veja [proveniência](docs/provenance.json).

## Estado para o orquestrador

**45 testes determinísticos aprovados. Validação real parcial; P0 pendente.**

- Groq / `openai/gpt-oss-120b`: conexão e tool calling reais verificados com dados
  fictícios. O adaptador é opcional; Gemini continua sendo o padrão da CLI.
- A rodada completa de seis perguntas com prompt v3 terminou tecnicamente, mas
  foi **reprovada em grounding** por ambiguidade de oferta e regra de recuperação
  inventada. As falhas foram preservadas nas evidências.
- Prompt atual `sprint02-v4`: quatro cenários focados revalidados. Falta repetir
  integralmente as seis perguntas com v4 e executar avaliações mais amplas.
- Gemini apresentou 503/504; API acadêmica/PostgreSQL reais não foram exercitados
  nesta etapa. O backend e o parser SUAP permanecem no repositório de origem.

Comece pela [passagem ao orquestrador](docs/HANDOFF.md), pelo
[relatório Groq](reports/relatorio-groq.txt) e pelas
[evidências v4](evidence/groq-revalidacao-v4.json).

## Executar os testes

Python >= 3.11; ambiente local verificado com Python 3.14.7. A CI também verifica
Python 3.12. Os testes não precisam de credenciais, rede, banco ou serviços LLM.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r student_agent/requirements.txt
python -m unittest discover -s student_agent/tests -v
```

No Windows, ative o ambiente com `.venv\Scripts\activate`.

## Demonstração fictícia

Crie `student_agent/.env` a partir de `student_agent/.env.example` e configure
localmente a chave do provider escolhido. O arquivo é ignorado pelo Git.

```bash
python -m student_agent.main --mode fake --provider groq
```

Para Gemini, use `--provider gemini`. Para a rodada sintética de seis perguntas,
com `GROQ_API_KEY` no ambiente ou entrada oculta:

```bash
python -m scripts.demo_groq
```

Esse runner grava em `artifacts/`, diretório ignorado, e espaça os turnos para
respeitar a cota gratuita. Custo permanece UNKNOWN sem informação de faturamento.
Nunca coloque chaves, tokens, dados de alunos reais ou senhas do SUAP em commits,
issues, comentários, prompts, arquivos de evidência ou logs.

## Arquitetura e contratos

```text
CLI → Runtime → Gemini ou Groq: proposta de function call
        ↓
   ToolExecutor: allowlist, validação e limites
        ↓
   AcademicGateway → Fake ou Academic API autenticada
```

A LLM solicita; o runtime controla; o backend autoriza. Identidade e unidade
não são argumentos da LLM. Não há SQL/ORM no agente. Zero, ausência, dispensa,
pendência e ausência de resultado são distintos. Nenhuma regra de média,
aprovação ou substituição por recuperação é inferida.

- [Domínio](CONTEXT.md)
- [Contrato Academic API v1 fixado](docs/academic-api-v1.md)
- [Detalhes do Student Agent](student_agent/README.md)
- [Pesquisa Gemini](student_agent/GEMINI_RESEARCH.md)
- [Histórico da validação](reports/relatorio-student-agent.txt)
- [Resumo da validação automatizada](reports/testes-student-agent.txt)

## Coordenação

O proprietário/orquestrador é `@zazacknazzo`. Use Issues para decisões e tarefas,
branches para implementação e Pull Requests para revisão. A issue de passagem
terá os próximos gates. [AGENTS.md](AGENTS.md) delimita a atuação dos agentes.
Este repositório não altera automaticamente as issues ou critérios da
[sprint original #32](https://github.com/FaellEmiliano/MVP-Projeto/issues/32).
