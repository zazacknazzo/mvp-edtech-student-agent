"""Offline input/confirmation orchestration; not a web session or auth service."""
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from .contracts import AccessContext, TurnIntent
from .grounding import Selection
from .router import RouteDecision, route
from .runtime import Runtime, Thread, TurnResult


class DisabledModel:
    async def generate(self, history):
        raise AssertionError("No provider is enabled in the offline gate")


@dataclass(frozen=True)
class RoutedTurn:
    decision: RouteDecision
    result: TurnResult
    decision_id: str | None = None


@dataclass(frozen=True)
class Pending:
    id: str
    decision: RouteDecision
    selection: Selection | None
    context: AccessContext
    expires_at: float


def stopped(decision, status, text):
    return RoutedTurn(decision, TurnResult(status, text,
        ({"event":"finish", "status":status, "model_calls":0, "tool_requests":0},),
        "clarification" if status == "CLARIFICATION_REQUIRED" else "error"))


class OfflineConversation:
    def __init__(self, runtime: Runtime, thread: Thread, context: AccessContext, *,
                 allow_general=False, clock=monotonic):
        self.runtime, self.thread, self.context = runtime, thread, context
        self.allow_general, self.clock = allow_general, clock
        self._pending: Pending | None = None

    async def submit(self, text: str, *, include_presentation: bool = False) -> RoutedTurn:
        self._pending = None
        decision = route(text, self.thread.selection)
        if self.thread.owner != self.context:
            return stopped(decision, "ACCESS_DENIED", "Contexto não autorizado.")
        if decision.mode == "typed":
            if decision.requires_confirmation:
                pending = Pending(uuid4().hex, decision, self.thread.selection, self.context, self.clock() + 300)
                self._pending = pending
                result = stopped(decision, "CLARIFICATION_REQUIRED", "Confirme a consulta dos seus próprios dados acadêmicos e o recorte proposto.")
                return RoutedTurn(decision, result.result, pending.id)
            return await self.execute(decision.intent_proposal, include_presentation=include_presentation)
        if decision.mode == "general":
            if not self.allow_general:
                return stopped(decision, "PROVIDER_NOT_AUTHORIZED", "Conversa por modelo desabilitada neste gate offline.")
            result = await self.runtime.respond(self.thread, self.context, text,
                intent=TurnIntent(operation="general"), include_presentation=include_presentation)
            return RoutedTurn(decision, result)
        if decision.mode == "unsupported":
            self.thread.selection = None
            return stopped(decision, decision.reason, "Consulta a terceiros ou operação fora do contrato não executada.")
        return stopped(decision, "CLARIFICATION_REQUIRED", "Indique uma consulta própria, operação e oferta; use os controles ou comandos explícitos.")

    async def execute(self, intent: TurnIntent, *, include_presentation: bool = False) -> RoutedTurn:
        """A structured consumer control is already explicit; no extra confirmation."""
        self._pending = None
        if not isinstance(intent, TurnIntent):
            return stopped(RouteDecision(mode="clarification"), "INVALID_INTENT", "Intenção estruturada inválida.")
        decision = RouteDecision(mode="typed", target=intent.target,
            intent_proposal=intent, reason="EXPLICIT_CONTROL")
        result = await self.runtime.query_typed(self.thread, self.context, intent=intent, include_presentation=include_presentation)
        return RoutedTurn(decision, result)

    async def confirm(self, decision_id: str, *, accept: bool, include_presentation: bool = False) -> RoutedTurn:
        pending, self._pending = self._pending, None  # consume even on cancellation/failure
        decision = pending.decision if pending else RouteDecision(mode="clarification")
        if type(accept) is not bool:
            return stopped(decision, "INVALID_INPUT", "Confirmação deve ser explícita.")
        if (pending is None or pending.id != decision_id or self.clock() >= pending.expires_at
                or self.context != pending.context or self.thread.owner != self.context
                or self.thread.selection != pending.selection):
            return stopped(decision, "STALE_DECISION", "Decisão expirada ou alterada; faça uma nova solicitação.")
        if not accept:
            return stopped(decision, "CANCELLED", "Consulta cancelada sem execução.")
        return await self.execute(pending.decision.intent_proposal, include_presentation=include_presentation)
