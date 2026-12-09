"""Strict local HTTP v0 envelopes; presentation remains owned by the runtime."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, StrictStr, TypeAdapter, model_validator

from .contracts import SectionRef, SubdivisionRef, TurnIntent, Wire
from .presentation import (AcademicPresentation, ChoiceCard, Timestamp, TurnContent,
                           WEB_STATUS_HTTP)

VERSION = 'student-agent-web-v0'
Operation = Literal['subjects', 'assessments', 'minimum', 'maximum', 'recovery']
Opaque = Annotated[StrictStr, Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9_-]+$')]
Revision = Annotated[int, Field(strict=True, ge=0)]
HTTP_STATUS = {**WEB_STATUS_HTTP, 'THREAD_BUSY': 409, 'STALE_REVISION': 409,
    'DUPLICATE_TURN': 409, 'STALE_DECISION': 409, 'SESSION_CONTEXT_REQUIRED': 409,
    'THREAD_LIMIT': 409, 'SESSION_LIMIT': 429, 'DEDUPLICATION_LIMIT': 429,
    'PAYLOAD_TOO_LARGE': 413, 'ORIGIN_DENIED': 403, 'HOST_DENIED': 403,
    'METHOD_NOT_ALLOWED': 405}
ErrorStatus = Literal['AUTH_REQUIRED', 'ACCESS_DENIED', 'NOT_FOUND', 'INVALID_INPUT',
    'RATE_LIMITED', 'INVALID_MODEL_RESPONSE', 'UPSTREAM_FAILURE', 'PROVIDER_NOT_AUTHORIZED',
    'UNAVAILABLE', 'TIMEOUT', 'THREAD_BUSY', 'STALE_REVISION', 'DUPLICATE_TURN',
    'STALE_DECISION', 'SESSION_CONTEXT_REQUIRED', 'THREAD_LIMIT', 'SESSION_LIMIT',
    'DEDUPLICATION_LIMIT', 'PAYLOAD_TOO_LARGE', 'ORIGIN_DENIED', 'HOST_DENIED', 'METHOD_NOT_ALLOWED']


class DevLogin(Wire):
    username: Annotated[StrictStr, Field(min_length=1, max_length=120)]
    password: Annotated[StrictStr, Field(min_length=1, max_length=256, repr=False)]


class Empty(Wire):
    pass


class WebIntent(TurnIntent):
    operation: Operation
    selection: SectionRef | None = None

    @model_validator(mode='after')
    def one_selector(self):
        if self.query is not None and self.selection is not None:
            raise ValueError('one selector')
        return self


class TypedInput(Wire):
    kind: Literal['typed']
    intent: WebIntent


class TextInput(Wire):
    kind: Literal['text']
    text: Annotated[StrictStr, Field(min_length=1, max_length=3000, pattern=r'\S')]


class ConfirmInput(Wire):
    kind: Literal['confirm']
    decision_id: Opaque
    accept: StrictBool
    operation: Operation | None = None
    selection: SectionRef | None = None
    subdivision_ref: SubdivisionRef | None = None


class TurnRequest(Wire):
    client_turn_id: UUID
    expected_revision: Revision
    input: Annotated[TypedInput | TextInput | ConfirmInput, Field(discriminator='kind')]


class DashboardQuery(Wire):
    selection: SectionRef | None = None
    subdivision_ref: SubdivisionRef | None = None

    @model_validator(mode='after')
    def period_requires_selection(self):
        if self.subdivision_ref is not None and self.selection is None:
            raise ValueError('selection required')
        return self


class Capabilities(Wire):
    typed: Literal[True] = True
    general: Literal[False] = False


class SessionView(Wire):
    authenticated: Literal[True] = True
    synthetic: Literal[True] = True
    display_label: StrictStr
    expires_at: Timestamp
    capabilities: Capabilities = Capabilities()


class ThreadView(Wire):
    thread_id: Opaque
    revision: Revision
    expires_at: Timestamp


class Envelope(Wire):
    contract_version: Literal['student-agent-web-v0'] = VERSION
    correlation_id: UUID


class ErrorEnvelope(Envelope):
    status: ErrorStatus
    message: StrictStr


class DecisionView(Wire):
    id: Opaque
    proposed_mode: Literal['typed'] = 'typed'
    target: Literal['self', 'unknown', 'third_party']
    operation: Operation | None
    reason: StrictStr
    expires_at: Timestamp


class TurnResponse(TurnContent, Envelope):
    thread_id: Opaque
    revision: Revision
    decision: DecisionView | None


class DashboardView(Envelope):
    thread_id: Opaque
    status: Literal['SUCCESS', 'PARTIAL']
    presentations: list[AcademicPresentation]
    choices: list[ChoiceCard]


def validate_mock(case):
    """Validate full envelopes, without asserting that static prose is runtime output."""
    request, response = case['request'], case['response']
    path = request['path']
    if path.endswith('/dev/session'):
        DevLogin.model_validate(request['body'])
        dto = SessionView
    elif path.endswith('/threads'):
        Empty.model_validate(request['body'])
        dto = ThreadView
    elif path.endswith('/dashboard'):
        dto = DashboardView
    else:
        TurnRequest.model_validate(request['body'])
        dto = ErrorEnvelope if 'thread_id' not in response['body'] else TurnResponse
    value = dto.model_validate(response['body'])
    dto.model_validate_json(value.model_dump_json())
    if hasattr(value, 'status'):
        assert HTTP_STATUS[value.status] == response['http_status']
    return value


def schemas():
    return {dto.__name__: dto.model_json_schema() for dto in
        (DevLogin, Empty, TurnRequest, DashboardQuery, SessionView, ThreadView,
         ErrorEnvelope, TurnResponse, DashboardView)}
