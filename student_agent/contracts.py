"""Academic API v1 wire types; data rather than instructions."""
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictStr, model_validator

Ref = Annotated[StrictStr, Field(pattern=r"^[a-z]+:[1-9][0-9]{0,9}$")]
TermRef = Annotated[StrictStr, Field(pattern=r"^term:[1-9][0-9]{0,9}$")]
SectionRef = Annotated[StrictStr, Field(pattern=r"^section:[1-9][0-9]{0,9}$")]
SubdivisionRef = Annotated[StrictStr, Field(pattern=r"^subdivision:[1-9][0-9]{0,9}$")]
Cursor = Annotated[int, Field(strict=True, gt=0, le=2147483647)]
Text = Annotated[StrictStr, Field(min_length=1, max_length=400)]
Coverage = Literal["complete", "partial"]

class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class Period(Wire):
    ref: Ref
    name: Text
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def valid_period(self):
        if self.ends_on <= self.starts_on:
            raise ValueError("invalid period")
        return self

class Subject(Wire):
    ref: Annotated[StrictStr, Field(pattern=r"^subject:[1-9][0-9]{0,9}$")]
    code: Text
    name: Text

class Section(Wire):
    ref: SectionRef
    code: Text
    name: Text
    subject: Subject
    academic_term: Period

class EnrollmentInterval(Wire):
    starts_on: date
    ends_on: date | None
    effective_ends_on: date

    @model_validator(mode="after")
    def valid_enrollment(self):
        if self.effective_ends_on <= self.starts_on:
            raise ValueError("invalid enrollment interval")
        if self.ends_on is not None and self.ends_on != self.effective_ends_on:
            raise ValueError("invalid effective end")
        return self

class Enrollment(EnrollmentInterval):
    ref: Annotated[StrictStr, Field(pattern=r"^enrollment:[1-9][0-9]{0,9}$")]
    class_section_ref: SectionRef
    student: None = None  # the student projection never includes student objects

def number(value: str) -> Decimal:
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError("invalid decimal") from None
    if not result.is_finite():
        raise ValueError("non-finite decimal")
    return result

AssessmentRef = Annotated[StrictStr, Field(pattern=r"^assessment:[1-9][0-9]{0,9}$")]

class Assessment(Wire):
    ref: AssessmentRef
    class_section_ref: SectionRef
    name: Text
    subdivision: Period
    max_points: StrictStr
    weight: StrictStr
    performed_on: date
    original_assessment_ref: AssessmentRef | None

    @model_validator(mode="after")
    def valid_assessment(self):
        if not self.subdivision.ref.startswith("subdivision:"):
            raise ValueError("invalid subdivision ref")
        if number(self.max_points) <= 0 or number(self.weight) <= 0:
            raise ValueError("invalid scale or weight")
        if self.original_assessment_ref == self.ref:
            raise ValueError("invalid recovery")
        return self

class ResultData(Wire):
    state: Literal["graded", "absent", "excused", "pending"]
    score: StrictStr | None
    performed_on: date
    individual_performed_on: date | None
    recorded_at: AwareDatetime

    @model_validator(mode="after")
    def valid_result(self):
        if (self.state == "graded") != (self.score is not None):
            raise ValueError("state/score mismatch")
        if self.score is not None and number(self.score) < 0:
            raise ValueError("negative score")
        return self

class Result(ResultData):
    assessment_ref: AssessmentRef
    enrollment_ref: Annotated[StrictStr, Field(pattern=r"^enrollment:[1-9][0-9]{0,9}$")]

class Cursors(Wire):
    sections: Cursor | None
    enrollments: Cursor | None
    assessments: Cursor | None
    results: Cursor | None

class Journey(Wire):
    sections: list[Section]
    enrollments: list[Enrollment]
    assessments: list[Assessment]
    results: list[Result]
    next_cursors: Cursors
    coverage: Coverage
    retrieved_at: AwareDatetime

    @model_validator(mode="after")
    def valid_coverage(self):
        if self.coverage == "complete" and any(v is not None for v in self.next_cursors.model_dump().values()):
            raise ValueError("complete coverage with open cursors")
        return self

class AccessContext(Wire):
    """Only trusted application code creates this context, never the model."""
    owner: Annotated[StrictStr, Field(min_length=1)]
    academic_term_ref: TermRef

class SubjectsArgs(Wire):
    query: Annotated[StrictStr, Field(min_length=1, max_length=120)] | None = None

    @model_validator(mode="after")
    def non_blank(self):
        if self.query is not None and not self.query.strip():
            raise ValueError("blank query")
        return self

class AssessmentsArgs(Wire):
    class_section_ref: SectionRef
    subdivision_ref: SubdivisionRef | None = None

class TurnIntent(Wire):
    """Application-supplied purpose/scope, never inferred or changed by the LLM."""
    operation: Literal["general", "subjects", "assessments", "minimum", "maximum", "recovery"]
    # A valid own-tool proposal cannot establish the subject of the user's request.
    target: Literal["self", "third_party", "unknown"] = "unknown"
    query: Annotated[StrictStr, Field(min_length=1, max_length=120)] | None = None
    selection: Annotated[StrictStr, Field(min_length=1, max_length=400)] | None = None
    subdivision_ref: SubdivisionRef | None = None

    @model_validator(mode="after")
    def valid_scope(self):
        if any(v is not None and not v.strip() for v in (self.query, self.selection)):
            raise ValueError("blank scope")
        if self.operation == "general" and any(v is not None for v in (self.query, self.selection, self.subdivision_ref)):
            raise ValueError("general has no academic scope")
        if self.operation == "subjects" and (self.selection is not None or self.subdivision_ref is not None):
            raise ValueError("listing has no assessment scope")
        return self
