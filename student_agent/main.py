"""CLI: fake fixture or the authorized development student's selected session."""
import argparse
import asyncio
from getpass import getpass
import os
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import load_dotenv

from .contracts import AccessContext, TurnIntent
from .gateway import FakeAcademicGateway, HttpAcademicGateway, GatewayError
from .dispatch import DisabledModel, OfflineConversation
from .router import COMMANDS, route
from .runtime import Runtime, Thread
from .tools import ToolExecutor

def parse_intent(question, thread):
    """Compatibility for explicit commands; natural-language proposals stay separate."""
    if not isinstance(question, str) or not question.startswith("/"):
        return None
    command, _, argument = question.partition(" ")
    if command == "/escolher" and thread.selection and not argument.strip():
        raise ValueError("empty selection")
    decision = route(question, thread.selection)
    if decision.mode == "general":
        return TurnIntent(operation="general")
    if decision.mode != "typed":
        return None
    data = decision.intent_proposal.model_dump(exclude_unset=True)
    # Preserve the legacy public helper's spelling; routing itself normalizes.
    if argument.strip():
        data["selection" if command == "/escolher" else "query"] = argument.strip()
    return TurnIntent.model_validate(data)

async def run(mode: str, provider: str = "disabled", *, local_model=None):
    load_dotenv(Path(__file__).with_name(".env"))
    term = os.getenv("ACADEMIC_TERM_REF", "term:1")
    context = AccessContext(owner=uuid4().hex, academic_term_ref=term)
    if provider != "disabled":
        raise ValueError("Providers are disabled in the offline gate")
    model = local_model if local_model is not None else DisabledModel()
    async with httpx.AsyncClient(base_url=os.getenv("ACADEMIC_API_URL", "http://127.0.0.1:8000"),
                                 timeout=5.0, follow_redirects=False, trust_env=False) as client:
        if mode == "fake":
            gateway = FakeAcademicGateway(Path(__file__).parent/"fixtures"/"journey.json", context)
        else:
            if client.base_url.scheme not in {"http", "https"} or (client.base_url.scheme == "http" and client.base_url.host not in {"127.0.0.1", "localhost", "::1"}):
                raise ValueError("API URL must be HTTPS or loopback")
            token = getpass("Token da sessão de aluno de desenvolvimento (já selecionada): ")
            me = await client.get("/dev-auth/me", headers={"Authorization": f"Bearer {token}"})
            if me.status_code != 200:
                raise GatewayError("AUTH_REQUIRED")
            identity = me.json()
            if (identity.get("role") != "student" or type(identity.get("school_id")) is not int
                    or type(identity.get("student_id")) is not int):
                raise GatewayError("ACCESS_DENIED")
            gateway = HttpAcademicGateway(client, token, context,
                identity=(identity["school_id"], identity["student_id"]))
            await gateway.verify(context)
        runtime = Runtime(model, ToolExecutor(gateway), max_total_tokens=int(os.getenv("TURN_TOKEN_LIMIT", "8000")))
        thread = Thread(context)
        flow = OfflineConversation(runtime, thread, context, allow_general=local_model is not None)
        print("Student Agent —", "DADOS FICTÍCIOS" if mode == "fake" else "API DE DESENVOLVIMENTO")
        print("Gate offline: provedores desabilitados; /confirmar ID ou /cancelar ID para propostas.")
        print("Comandos: /geral pergunta; /disciplinas [busca]; /notas oferta; /menor [oferta]; /maior [oferta]; /recuperacao [oferta]; /escolher código.")
        while True:
            question = input("Você: ").strip()
            if question.lower() in {"sair", "quit", "exit"}:
                break
            if not question:
                continue
            command, _, identifier = question.partition(" ")
            if command in {"/confirmar", "/cancelar"}:
                turn = await flow.confirm(identifier.strip(), accept=command == "/confirmar")
            else:
                turn = await flow.submit(question)
            result = turn.result
            print(f"Agente: {result.text}")
            if turn.decision_id:
                intent = turn.decision.intent_proposal
                print("Proposta:", intent.model_dump(exclude_unset=True))
                print("Confirmação:", turn.decision_id)
            summary = result.events[-1]
            print(f"[{result.status} | model_calls={summary['model_calls']}]")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("fake", "http"), default="fake")
    parser.add_argument("--provider", choices=("disabled", "gemini", "groq"), default="disabled")
    try:
        args = parser.parse_args()
        if args.provider != "disabled":
            parser.error("Gate offline: provedores live desabilitados; use --provider disabled.")
        asyncio.run(run(args.mode, args.provider))
    except (KeyboardInterrupt, EOFError):
        print("\nEncerrado.")
    except ImportError:
        print("SDK ausente; instale student_agent/requirements.txt.")
        raise SystemExit(1) from None
    except Exception:
        print("Falha na inicialização. Confira a configuração e a sessão sem publicar credenciais.")
        raise SystemExit(1) from None

if __name__ == "__main__":
    main()
