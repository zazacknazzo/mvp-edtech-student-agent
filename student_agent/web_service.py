"""Single-event-loop in-memory admission/publication registry for synthetic HTTP.

All registry transitions are synchronous (no await); I/O runs outside them.
Candidates own a disposable Thread, so late/suppressed cancellation cannot mutate
published selectors. There is no distributed authorization transaction.
"""
import asyncio
from dataclasses import dataclass, field
from contextvars import ContextVar
from datetime import datetime, timezone
import secrets
import hashlib
import json
from time import monotonic
from uuid import uuid4

from .contracts import TurnIntent
from .dispatch import DisabledModel, OfflineConversation
from .gateway import GatewayError
from .grounding import Selection, TurnEvidence
from .presentation import ChoiceCard, ChoiceOption, turn_content
from .runtime import Runtime, Thread, TurnResult
from .tools import ToolExecutor
from .web_auth import AuthFailure, Authenticated
from .web_contracts import (ConfirmInput, DashboardView, DecisionView, SessionView,
                            ThreadView, TurnResponse)


REQUEST_DEADLINE = ContextVar('student_agent_request_deadline', default=None)


def check_deadline():
    deadline = REQUEST_DEADLINE.get()
    if deadline is not None and monotonic() >= deadline:
        raise WebFailure('TIMEOUT')


def confirmation_label(intent, previous):
    """Display existing selectors only; TurnEvidence owns omission/null semantics.

    This is a label for direct text rendering, never a protocol for UI parsing.
    No lookup, cached academic name or invented reference is used here.
    """
    operations = {'subjects':'Disciplinas', 'assessments':'Avaliações e notas',
        'minimum':'Menor pontuação', 'maximum':'Maior pontuação', 'recovery':'Recuperações'}
    if intent.operation == 'subjects':
        return 'Disciplinas próprias; ofertas do ano letivo configurado; período: não se aplica'
    effective = TurnEvidence(intent, previous)
    selector = effective.choice or effective.previous_ref
    scope = []
    if effective.query:
        scope.append('consulta: ' + effective.query)
    if selector:
        scope.append('oferta: ' + selector)
    if not scope:
        scope.append('oferta indeterminada; será necessário escolher')
    if effective.period_explicit:
        period = (effective.subdivision_ref + ' (explícito)' if effective.subdivision_ref
            else 'ano letivo inteiro (limpo explicitamente)')
    elif effective.subdivision_ref:
        period = effective.subdivision_ref + ' (herdado)'
    elif previous and (effective.query != previous.query or effective.choice != previous.choice):
        period = 'ano letivo inteiro (limpo ao alterar consulta/oferta)'
    else:
        period = 'ano letivo inteiro (sem filtro de subdivisão herdado)'
    return operations[intent.operation] + '; dados próprios; ' + '; '.join(scope) + '; período: ' + period


class WebFailure(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__(status)


@dataclass(frozen=True)
class Limits:
    sessions: int = 64
    threads: int = 4
    pending: int = 256
    dedup: int = 256
    session_ttl: float = 1800
    thread_ttl: float = 1800
    pending_ttl: float = 300
    dedup_ttl: float = 1800
    deadline: float = 50
    runtime_deadline: float = 45
    presentation_bytes: int = 64000
    envelope_bytes: int = 128000

    def __post_init__(self):
        if any(type(v) not in {int, float} or v <= 0 for v in vars(self).values()):
            raise ValueError('positive limits required')
        if any(type(getattr(self, key)) is not int for key in
                ('sessions', 'threads', 'pending', 'dedup', 'presentation_bytes', 'envelope_bytes')):
            raise ValueError('integer capacity limits required')
        if (self.sessions > 64 or self.threads > 4 or self.dedup > 256 or self.pending > 256
                or self.session_ttl > 1800 or self.thread_ttl > 1800
                or self.pending_ttl > 300 or self.dedup_ttl > 1800
                or self.deadline > 50 or self.runtime_deadline > 45
                or self.presentation_bytes > 64000 or self.envelope_bytes > 128000):
            raise ValueError('limits exceed local contract')


@dataclass
class Decision:
    id: str
    kind: str
    intent: TurnIntent
    choices: tuple[ChoiceCard, ...]
    revision: int
    selection: Selection | None
    expires: float
    flow: OfflineConversation | None = field(default=None, repr=False)
    flow_id: str | None = None


@dataclass
class DedupEntry:
    expires: float
    envelope_hash: str
    status: str = 'ADMITTED'


@dataclass
class WebThread:
    id: str
    state: Thread = field(repr=False)
    expires: float
    revision: int = 0
    decision: Decision | None = field(default=None, repr=False)
    ids: dict = field(default_factory=dict, repr=False)
    busy: bool = False
    tasks: set = field(default_factory=set, repr=False)


@dataclass
class Session:
    auth: Authenticated = field(repr=False)
    expires: float
    active: bool = True
    threads: dict = field(default_factory=dict, repr=False)


class WebService:
    def __init__(self, auth, *, limits=Limits(), clock=monotonic, wall_clock=None):
        self.auth, self.limits, self.clock = auth, limits, clock
        self.wall_clock = wall_clock or (lambda: datetime.now(timezone.utc).timestamp())
        self.sessions = {}
        self.creating = 0
        self.background = set()

    def timestamp(self, deadline):
        return datetime.fromtimestamp(self.wall_clock() + max(0, deadline-self.clock()), timezone.utc).isoformat()

    def track(self, task):
        self.background.add(task)
        task.add_done_callback(self.background.discard)
        # Always retrieve errors from abandoned candidates without logging content.
        task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
        return task

    def retire(self, session):
        if session.active:
            session.active = False
            for thread in session.threads.values():
                for task in thread.tasks:
                    task.cancel()
                thread.state.selection = None
                thread.state.turns.clear()
                thread.state.turn_kinds.clear()
                thread.decision = None
                thread.ids.clear()
            session.threads.clear()
            self.sessions = {k:v for k,v in self.sessions.items() if v is not session}

    def cleanup(self):
        """Explicit bounded cleanup; also called before every registry lookup."""
        now = self.clock()
        for session in list(self.sessions.values()):
            if now >= session.expires:
                self.retire(session)
                self.track(asyncio.create_task(self.auth.logout(session.auth)))
                continue
            for tid, thread in list(session.threads.items()):
                if now >= thread.expires:
                    for task in thread.tasks:
                        task.cancel()
                    del session.threads[tid]
                    continue
                if thread.decision and now >= thread.decision.expires:
                    thread.decision = None
                thread.ids = {k:v for k,v in thread.ids.items() if v.expires > now}

    def session(self, cookie):
        self.cleanup()
        session = self.sessions.get(cookie)
        if session is None or not session.active:
            raise WebFailure('AUTH_REQUIRED')
        return session

    def alive(self, session, thread=None):
        if not session.active or self.clock() >= session.expires:
            was_active = session.active
            self.retire(session)
            if was_active:
                self.track(asyncio.create_task(self.auth.logout(session.auth)))
            raise WebFailure('AUTH_REQUIRED')
        if thread and (self.clock() >= thread.expires or session.threads.get(thread.id) is not thread):
            raise WebFailure('NOT_FOUND')

    async def verify(self, session):
        self.alive(session)
        try:
            await session.auth.gateway.verify(session.auth.context)
        except GatewayError as error:
            if error.status in {'AUTH_REQUIRED', 'ACCESS_DENIED'}:
                self.retire(session)
                self.track(asyncio.create_task(self.auth.logout(session.auth)))
            raise WebFailure(error.status) from None
        self.alive(session)

    async def bounded(self, coroutine, *, timeout=None, thread=None, on_late=None):
        # asyncio.wait does not wait indefinitely for suppressed cancellation.
        task = self.track(asyncio.create_task(coroutine))
        if thread:
            thread.tasks.add(task)
            task.add_done_callback(thread.tasks.discard)
        try:
            budget = timeout or self.limits.deadline
            deadline = REQUEST_DEADLINE.get()
            if deadline is not None:
                budget = min(budget, max(0, deadline-monotonic()))
            done, _ = await asyncio.wait({task}, timeout=budget)
            if not done:
                task.cancel()
                if on_late:
                    task.add_done_callback(lambda t: on_late(t.result())
                        if not t.cancelled() and t.exception() is None else None)
                raise WebFailure('TIMEOUT')
            try:
                check_deadline()
            except WebFailure:
                if on_late and not task.cancelled() and task.exception() is None:
                    on_late(task.result())
                raise
            return task.result()
        except asyncio.CancelledError:
            task.cancel()
            if on_late:
                task.add_done_callback(lambda t: on_late(t.result())
                    if not t.cancelled() and t.exception() is None else None)
            raise

    async def login(self, body):
        self.cleanup()
        if len(self.sessions) + self.creating >= self.limits.sessions:
            raise WebFailure('SESSION_LIMIT')
        self.creating += 1
        try:
            authenticated = await self.auth.login(body.username, body.password)
            deadline = REQUEST_DEADLINE.get()
            if asyncio.current_task().cancelling() or (deadline is not None and monotonic() >= deadline):
                await self.auth.logout(authenticated)
                raise WebFailure('TIMEOUT')
            session = Session(authenticated, self.clock() + self.limits.session_ttl)
            cookie = secrets.token_urlsafe(32)
            view = self.session_view(session)
            try:
                check_deadline()
            except WebFailure:
                self.track(asyncio.create_task(self.auth.logout(authenticated)))
                raise
            self.sessions[cookie] = session
            return cookie, view
        finally:
            self.creating -= 1

    def discard_login(self, value):
        session = self.sessions.get(value[0])
        if session:
            self.retire(session)
            self.track(asyncio.create_task(self.auth.logout(session.auth)))

    def session_view(self, session):
        self.alive(session)
        return SessionView(display_label=session.auth.display_label, expires_at=self.timestamp(session.expires))

    def create_thread(self, session):
        self.alive(session)
        check_deadline()
        if len(session.threads) >= self.limits.threads:
            raise WebFailure('THREAD_LIMIT')
        tid = secrets.token_urlsafe(24)
        thread = WebThread(tid, Thread(session.auth.context),
            min(session.expires, self.clock()+self.limits.thread_ttl))
        session.threads[tid] = thread
        return self.thread_view(thread)

    def thread(self, session, tid):
        self.alive(session)
        thread = session.threads.get(tid)
        if not thread:
            raise WebFailure('NOT_FOUND')
        self.alive(session, thread)
        return thread

    def thread_view(self, thread):
        return ThreadView(thread_id=thread.id, revision=thread.revision, expires_at=self.timestamp(thread.expires))

    def runtime(self, session):
        return Runtime(DisabledModel(), ToolExecutor(session.auth.gateway),
            turn_timeout=self.limits.runtime_deadline,
            presentation_bytes=self.limits.presentation_bytes, source_coverage=session.auth.source_coverage)

    def confirmation(self, session, thread, value):
        pending = thread.decision
        if (not pending or pending.id != value.decision_id or pending.revision != thread.revision
                or pending.expires <= self.clock() or pending.selection != thread.state.selection):
            raise WebFailure('STALE_DECISION')
        offered = {card.field:{option.value for option in card.options} for card in pending.choices}
        updates = value.model_dump(exclude_unset=True, exclude={'kind', 'decision_id', 'accept'})
        if not value.accept:
            if updates:
                raise WebFailure('INVALID_INPUT')
            return pending, None
        if pending.kind == 'personal':
            if updates:
                raise WebFailure('INVALID_INPUT')
            return pending, pending.intent
        if not updates or any(k not in offered or v not in offered[k] for k,v in updates.items()):
            raise WebFailure('INVALID_INPUT')
        # Reconstruct only from trusted effective intent + options of this exact card.
        data = pending.intent.model_dump(exclude_unset=True)
        data.update(updates)
        return pending, TurnIntent.model_validate(data)

    def admit(self, session, thread, request):
        self.alive(session, thread)
        if thread.busy:
            raise WebFailure('THREAD_BUSY')
        if request.expected_revision != thread.revision:
            raise WebFailure('STALE_REVISION')
        key = str(request.client_turn_id)
        if key in thread.ids:
            raise WebFailure('DUPLICATE_TURN')
        if len(thread.ids) >= self.limits.dedup:
            raise WebFailure('DEDUPLICATION_LIMIT')
        confirmed = self.confirmation(session, thread, request.input) if isinstance(request.input, ConfirmInput) else None
        digest = hashlib.sha256(json.dumps(request.model_dump(mode='json', exclude_unset=True),
            sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        thread.ids[key] = DedupEntry(min(thread.expires, self.clock()+self.limits.dedup_ttl), digest)
        thread.busy = True
        thread.decision = None
        return confirmed

    def pending_view(self, pending):
        return DecisionView(id=pending.id, target=pending.intent.target, operation=pending.intent.operation,
            reason='CONFIRM_INTENT' if pending.kind == 'personal' else 'AMBIGUOUS_SELECTION',
            expires_at=self.timestamp(pending.expires))

    async def candidate(self, session, thread, request, confirmed):
        context = session.auth.context
        candidate = Thread(context, selection=thread.state.selection)
        flow = OfflineConversation(self.runtime(session), candidate, context, clock=self.clock)
        value = request.input
        if value.kind == 'typed':
            routed = await flow.execute(TurnIntent.model_validate(value.intent.model_dump(exclude_unset=True)), include_presentation=True)
        elif value.kind == 'text':
            routed = await flow.submit(value.text, include_presentation=True)
        elif not value.accept:
            routed = None
        else:
            pending, intent = confirmed
            if pending.kind == 'personal':
                routed = await pending.flow.confirm(pending.flow_id, accept=True, include_presentation=True)
                candidate = pending.flow.thread
                flow = pending.flow
            else:
                routed = await flow.execute(intent, include_presentation=True)
        pending = None
        if routed is None:
            result = TurnResult('CLARIFICATION_REQUIRED', 'Consulta cancelada sem execução.', ())
            content = turn_content(result, requested_mode='clarification')
        else:
            result = routed.result
            content = turn_content(result, requested_mode=routed.decision.mode)
            intent = routed.decision.intent_proposal
            choices = tuple(content.choices)
            kind = 'choice'
            if routed.decision_id and intent:
                kind = 'personal'
                choices = (ChoiceCard(field='confirm_intent', options=[
                    ChoiceOption(value='accept', label=confirmation_label(intent, candidate.selection)),
                    ChoiceOption(value='cancel', label='Cancelar')]),)
            elif choices and candidate.selection:
                effective = candidate.selection
                intent = TurnIntent(operation=effective.operation, target='self', query=effective.query,
                    selection=effective.choice, subdivision_ref=effective.subdivision_ref)
            if intent and (routed.decision_id or choices):
                pending = Decision(secrets.token_urlsafe(24), kind, intent, choices,
                    thread.revision+1, candidate.selection,
                    min(thread.expires, self.clock()+self.limits.pending_ttl),
                    flow if kind == 'personal' else None, routed.decision_id)
                content = content.model_copy(update={'choices':list(choices)})
        await self.verify(session)  # includes cards/abstentions with no runtime reads
        self.alive(session, thread)
        if asyncio.current_task().cancelling():
            raise asyncio.CancelledError
        return content, candidate, pending

    async def turn(self, session, thread, request):
        confirmed = self.admit(session, thread, request)
        try:
            try:
                content, candidate, pending = await self.bounded(
                    self.candidate(session, thread, request, confirmed), thread=thread)
            except asyncio.CancelledError:
                self.alive(session, thread)
                raise WebFailure('UNAVAILABLE') from None
            except Exception as error:
                self.alive(session, thread)
                content = turn_content(TurnResult(getattr(error, 'status', 'UPSTREAM_FAILURE'), 'Não foi possível concluir a consulta com segurança.', ()))
                candidate, pending = Thread(session.auth.context), None
            self.alive(session, thread)
            if pending and sum(bool(t.decision) for s in self.sessions.values() for t in s.threads.values()) >= self.limits.pending:
                content = turn_content(TurnResult('RATE_LIMITED', 'Limite de decisões pendentes.', ()))
                candidate, pending = Thread(session.auth.context), None
            # Build/validate/budget before the atomic local publication (no await).
            response = TurnResponse(**content.model_dump(), correlation_id=uuid4(), thread_id=thread.id,
                revision=thread.revision+1, decision=self.pending_view(pending) if pending else None)
            if len(response.model_dump_json().encode()) > self.limits.envelope_bytes:
                content = turn_content(TurnResult('UPSTREAM_FAILURE', 'Resposta excedeu o limite local.', ()))
                candidate, pending = Thread(session.auth.context), None
                response = TurnResponse(**content.model_dump(), correlation_id=uuid4(), thread_id=thread.id,
                    revision=thread.revision+1, decision=None)
            check_deadline()
            thread.revision += 1
            thread.state = candidate
            thread.decision = pending
            if str(request.client_turn_id) in thread.ids:
                thread.ids[str(request.client_turn_id)].status = content.status
            return response
        except WebFailure as error:
            if error.status == 'TIMEOUT':
                # Admission already consumed the ID/decision. Finalize only safe
                # bookkeeping, never the late candidate, and never revive a thread.
                # Delivery after a prior commit happens outside this method.
                self.alive(session, thread)
                thread.state = Thread(session.auth.context)
                thread.decision = None
                thread.revision += 1
                if str(request.client_turn_id) in thread.ids:
                    thread.ids[str(request.client_turn_id)].status = 'TIMEOUT'
            raise
        finally:
            thread.busy = False

    async def dashboard(self, session, thread, query):
        self.alive(session, thread)
        if thread.busy:
            raise WebFailure('THREAD_BUSY')
        thread.busy = True
        async def read():
            context = session.auth.context
            runtime = self.runtime(session)
            temporary = Thread(context)
            intents = [TurnIntent(operation='subjects', target='self')]
            if query.selection:
                intents.append(TurnIntent(operation='assessments', target='self', selection=query.selection,
                    subdivision_ref=query.subdivision_ref))
            presentations, choices, status = [], [], 'SUCCESS'
            for intent in intents:
                result = await runtime.query_typed(temporary, context, intent=intent, include_presentation=True)
                content = turn_content(result)
                if content.status not in {'SUCCESS', 'PARTIAL'}:
                    raise WebFailure(content.status if content.status != 'CLARIFICATION_REQUIRED' else 'INVALID_INPUT')
                status = 'PARTIAL' if content.status == 'PARTIAL' else status
                if content.presentation:
                    presentations.append(content.presentation)
                choices.extend(content.choices)
            await self.verify(session)
            self.alive(session, thread)
            if asyncio.current_task().cancelling():
                raise asyncio.CancelledError
            return DashboardView(correlation_id=uuid4(), thread_id=thread.id, status=status,
                presentations=presentations, choices=choices)
        try:
            result = await self.bounded(read(), thread=thread)
        except asyncio.CancelledError:
            self.alive(session, thread)
            raise WebFailure('UNAVAILABLE') from None
        finally:
            thread.busy = False
        self.alive(session, thread)
        check_deadline()
        return result

    async def logout(self, session):
        self.retire(session)  # immediate local invalidation, before remote I/O
        return await self.auth.logout(session.auth)

    async def close(self):
        for session in list(self.sessions.values()):
            self.retire(session)
            self.track(asyncio.create_task(self.auth.logout(session.auth)))
        if self.background:
            _, pending = await asyncio.wait(self.background, timeout=6)
            for task in pending:
                task.cancel()
        await self.auth.aclose()
