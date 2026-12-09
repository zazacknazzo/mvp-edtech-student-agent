"""Gate 03 data DTOs. No session, decision authority, transport or inference."""
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, Field, StrictStr, TypeAdapter, model_validator

from .contracts import (Assessment, AssessmentRef, Coverage, EnrollmentInterval,
                        ResultData, Section, SectionRef, SubdivisionRef, TermRef, Wire)

SourceCoverage = Literal['partial', 'unknown']


def timestamp(value):
    TypeAdapter(AwareDatetime).validate_python(value)
    return value


Timestamp = Annotated[StrictStr, AfterValidator(timestamp), Field(json_schema_extra={"format": "date-time"})]


class ProjectedSection(Section):
    enrollments: list[EnrollmentInterval]


class ProjectedResult(ResultData):
    enrollment_period: EnrollmentInterval


class ProjectedAssessment(Assessment):
    results: list[ProjectedResult]


class ExtremePoint(Wire):
    assessment_ref: AssessmentRef
    score: StrictStr
    performed_on: date
    enrollment_period: EnrollmentInterval


class AvailableExtrema(Wire):
    status: Literal['AVAILABLE']
    max_points: StrictStr
    minimum: list[ExtremePoint]
    maximum: list[ExtremePoint]


class UnavailableExtrema(Wire):
    status: Literal['UNAVAILABLE']
    reason: Literal['PARTIAL_COVERAGE', 'NO_GRADED_RESULTS', 'INCOMPARABLE_SCALES']


class Projection(Wire):
    status: Literal['SUCCESS']
    coverage: Coverage
    retrieved_at: Timestamp
    academic_term_ref: TermRef


class SubjectsPayload(Projection):
    subjects: list[ProjectedSection]


class AssessmentsPayload(Projection):
    section: Section
    assessments: list[ProjectedAssessment]
    score_extrema: Annotated[AvailableExtrema | UnavailableExtrema, Field(discriminator='status')]

    @model_validator(mode='after')
    def partial_extrema(self):
        if self.coverage == 'partial' and self.score_extrema.status == 'AVAILABLE':
            raise ValueError('extrema require complete pagination')
        return self


class Presentation(Wire):
    source_coverage: SourceCoverage = 'unknown'
    source_updated_at: None = None


class SubjectsPresentation(Presentation):
    kind: Literal['subjects'] = 'subjects'
    payload: SubjectsPayload


class AssessmentsPresentation(Presentation):
    kind: Literal['assessments'] = 'assessments'
    payload: AssessmentsPayload


AcademicPresentation = Annotated[SubjectsPresentation | AssessmentsPresentation, Field(discriminator='kind')]
PRESENTATION_ADAPTER = TypeAdapter(AcademicPresentation)


class ChoiceOption(Wire):
    value: StrictStr | None
    label: StrictStr


class ChoiceCard(Wire):
    field: Literal['confirm_intent', 'selection', 'subdivision_ref', 'operation']
    options: list[ChoiceOption] = Field(min_length=1)

    @model_validator(mode='after')
    def valid_options(self):
        values = [option.value for option in self.options]
        if len(set(values)) != len(values):
            raise ValueError('duplicate option')
        for value in values:
            if self.field == 'selection':
                TypeAdapter(SectionRef).validate_python(value)
            elif self.field == 'subdivision_ref' and value is not None:
                TypeAdapter(SubdivisionRef).validate_python(value)
            elif self.field == 'confirm_intent' and value not in {'accept', 'cancel'}:
                raise ValueError('invalid confirmation')
            elif self.field == 'operation' and value not in {'subjects', 'assessments', 'minimum', 'maximum', 'recovery'}:
                raise ValueError('invalid operation')
        return self


# These fields are the data slice of v0, deliberately excluding HTTP/session IDs,
# revision, TTL and decision authority, which belong to the future server.
WEB_STATUS_HTTP = {
    'SUCCESS': 200, 'PARTIAL': 200, 'CLARIFICATION_REQUIRED': 200,
    'UNSUPPORTED_TARGET': 200, 'UNSUPPORTED_OPERATION': 200,
    'AUTH_REQUIRED': 401, 'ACCESS_DENIED': 403, 'NOT_FOUND': 404,
    'INVALID_INPUT': 422, 'RATE_LIMITED': 429, 'INVALID_MODEL_RESPONSE': 502,
    'UPSTREAM_FAILURE': 502, 'PROVIDER_NOT_AUTHORIZED': 503,
    'UNAVAILABLE': 503, 'TIMEOUT': 504,
}


class Telemetry(Wire):
    model_calls: Annotated[int, Field(strict=True, ge=0)]
    tool_requests: Annotated[int, Field(strict=True, ge=0)]


class TurnContent(Wire):
    mode: Literal['typed', 'general', 'clarification', 'unsupported']
    status: Literal['SUCCESS', 'PARTIAL', 'CLARIFICATION_REQUIRED', 'UNSUPPORTED_TARGET',
                    'UNSUPPORTED_OPERATION', 'AUTH_REQUIRED', 'ACCESS_DENIED', 'NOT_FOUND',
                    'INVALID_INPUT', 'RATE_LIMITED', 'INVALID_MODEL_RESPONSE', 'UPSTREAM_FAILURE',
                    'PROVIDER_NOT_AUTHORIZED', 'UNAVAILABLE', 'TIMEOUT']
    message: StrictStr
    presentation: AcademicPresentation | None
    choices: list[ChoiceCard]
    telemetry: Telemetry

    @model_validator(mode='after')
    def data_requires_evidence(self):
        if self.status not in {'SUCCESS', 'PARTIAL'} and self.presentation is not None:
            raise ValueError('presentation on unsuccessful turn')
        if self.status not in {'SUCCESS', 'PARTIAL', 'CLARIFICATION_REQUIRED'} and self.choices:
            raise ValueError('choices on unsuccessful turn')
        if self.mode in {'general', 'unsupported'} and (self.presentation is not None or self.choices):
            raise ValueError('academic data in nonacademic mode')
        return self


def turn_content(result, *, requested_mode: Literal['typed', 'general', 'clarification', 'unsupported'] = 'typed'):
    """Explicit mapping only; this does not admit or publish a web turn."""
    status = {'INTENT_REQUIRED': 'CLARIFICATION_REQUIRED', 'INVALID_INTENT': 'INVALID_INPUT'}.get(
        result.status, result.status)
    status = status if status in WEB_STATUS_HTTP else 'UPSTREAM_FAILURE'
    mode = ('clarification' if status == 'CLARIFICATION_REQUIRED' else
            'unsupported' if status.startswith('UNSUPPORTED_') else
            'general' if result.kind == 'general' else requested_mode)
    valid_data = status in {'SUCCESS', 'PARTIAL', 'CLARIFICATION_REQUIRED'}
    finish = next((event for event in reversed(result.events) if event.get('event') == 'finish'), {})
    return TurnContent(mode=mode, status=status, message=result.text,
        presentation=result.presentation if status in {'SUCCESS', 'PARTIAL'} else None,
        choices=list(result.choices) if valid_data else [],
        telemetry=Telemetry(model_calls=finish.get('model_calls', 0), tool_requests=finish.get('tool_requests', 0)))
