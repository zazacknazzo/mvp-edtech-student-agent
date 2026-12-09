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
from .gemini import GeminiModel
from .groq import GroqModel
from .runtime import Runtime, Thread
from .tools import ToolExecutor

COMMANDS = {"/geral":"general", "/disciplinas":"subjects", "/notas":"assessments",
            "/menor":"minimum", "/maior":"maximum", "/recuperacao":"recovery"}

def parse_intent(question, thread):
    """Explicit CLI protocol, not a keyword classifier of natural language."""
    command, _, argument = question.partition(" ")
    if command == "/escolher" and thread.selection and thread.selection.operation not in {"general", "subjects"}:
        return TurnIntent(operation=thread.selection.operation, target="self", selection=argument.strip())
    operation = COMMANDS.get(command)
    if operation is None:
        return None
    return TurnIntent(operation=operation, target="unknown" if operation == "general" else "self",
                      **({"query":argument.strip()} if argument.strip() and operation != "general" else {}))

async def run(mode: str, provider: str = "gemini"):
    load_dotenv(Path(__file__).with_name(".env"))
    term = os.getenv("ACADEMIC_TERM_REF", "term:1")
    context = AccessContext(owner=uuid4().hex, academic_term_ref=term)
    if provider == "groq":
        model = GroqModel(os.getenv("GROQ_API_KEY", ""), os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"))
    elif provider == "gemini":
        model = GeminiModel(os.getenv("GEMINI_API_KEY", ""), os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    else:
        raise ValueError("Invalid provider")
    try:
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
            print("Student Agent —", "DADOS FICTÍCIOS" if mode == "fake" else "API DE DESENVOLVIMENTO")
            print("Comandos: /geral pergunta; /disciplinas [busca]; /notas oferta; /menor [oferta]; /maior [oferta]; /recuperacao [oferta]; /escolher código.")
            while True:
                question = input("Você: ").strip()
                if question.lower() in {"sair", "quit", "exit"}:
                    break
                if not question:
                    continue
                try:
                    intent = parse_intent(question, thread)
                except ValueError:
                    print("Escopo inválido. Informe uma oferta ou escolha um código apresentado.")
                    continue
                result = await runtime.respond(thread, context, question, intent=intent)
                print(f"Agente: {result.text}")
                summary = result.events[-1]
                print(f"[{result.status} | {summary['duration_ms']} ms]")
    finally:
        await model.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("fake", "http"), default="fake")
    parser.add_argument("--provider", choices=("gemini", "groq"), default="gemini")
    try:
        args = parser.parse_args()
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
