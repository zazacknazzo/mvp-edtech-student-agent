"""Only allowlisted operations with strict arguments. Never execute arbitrary names."""
import unicodedata
from pydantic import ValidationError

from .contracts import AccessContext, Journey, SubjectsArgs, AssessmentsArgs, number
from .gateway import AcademicGateway, GatewayError

TOOL_SCHEMAS = [
    {"name": "get_my_subjects", "description": "Lista ou busca ofertas acadêmicas do aluno autenticado no ano configurado; múltiplos candidatos exigem esclarecimento.",
     "parameters": {"type": "OBJECT", "additionalProperties": False, "properties": {"query": {"type": "STRING", "minLength": 1, "maxLength": 120, "nullable": True,
         "description": "Nome ou código da disciplina/oferta; omita ou use null para listar. Nunca envie string vazia."}}}},
    {"name": "get_my_assessments", "description": "Consulta avaliações e resultados próprios de uma oferta encontrada, com extremos determinísticos quando comparáveis; não calcula médias oficiais.",
     "parameters": {"type": "OBJECT", "additionalProperties": False, "properties": {
         "class_section_ref": {"type": "STRING", "description": "Referência section: retornada por get_my_subjects."},
         "subdivision_ref": {"type": "STRING", "description": "Referência de subdivisão conhecida, opcional."}},
         "required": ["class_section_ref"]}},
]

def json_schema(value):
    """Keep standard JSON Schema keywords intact across provider serialization."""
    if isinstance(value, list):
        return [json_schema(v) for v in value]
    if isinstance(value, dict):
        result = {k: v.lower() if k == "type" and isinstance(v, str) else json_schema(v)
                  for k, v in value.items()}
        if result.pop("nullable", False):
            result["type"] = [result["type"], "null"]
        return result
    return value

def normalize(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c)).strip()

def unique(values, key):
    result = {}
    for item in values:
        ref = key(item)
        if ref in result:
            raise GatewayError("INCONSISTENT_DATA")
        result[ref] = item
    return result

def project(journey: Journey, context: AccessContext):
    sections = unique(journey.sections, lambda x: x.ref)
    enrollments = unique(journey.enrollments, lambda x: x.ref)
    assessments = unique(journey.assessments, lambda x: x.ref)
    results = unique(journey.results, lambda x: (x.assessment_ref, x.enrollment_ref))
    for section in sections.values():
        if section.academic_term.ref != context.academic_term_ref:
            raise GatewayError("INCONSISTENT_DATA")
    for enrollment in enrollments.values():
        section = sections.get(enrollment.class_section_ref)
        if section is None and journey.coverage == "complete":
            raise GatewayError("INCONSISTENT_DATA")
        if section is not None and (enrollment.starts_on < section.academic_term.starts_on
                or enrollment.effective_ends_on > section.academic_term.ends_on
                or (enrollment.ends_on is None and enrollment.effective_ends_on != section.academic_term.ends_on)):
            raise GatewayError("INCONSISTENT_DATA")
    for assessment in assessments.values():
        if assessment.class_section_ref not in sections and journey.coverage == "complete":
            raise GatewayError("INCONSISTENT_DATA")
        if assessment.original_assessment_ref:
            original = assessments.get(assessment.original_assessment_ref)
            if ((original is None and journey.coverage == "complete")
                    or (original is not None and (original.class_section_ref != assessment.class_section_ref
                                                 or original.original_assessment_ref is not None))):
                raise GatewayError("INCONSISTENT_DATA")
    for result in results.values():
        assessment = assessments.get(result.assessment_ref)
        enrollment = enrollments.get(result.enrollment_ref)
        if assessment is None or enrollment is None:
            # Missing pages must not turn a known result into results=[].
            raise GatewayError("INCONSISTENT_DATA" if journey.coverage == "complete" else "PARTIAL")
        if (assessment.class_section_ref != enrollment.class_section_ref
                or not enrollment.starts_on <= result.performed_on < enrollment.effective_ends_on
                or result.performed_on != (result.individual_performed_on or assessment.performed_on)
                or (result.score is not None and number(result.score) > number(assessment.max_points))):
            raise GatewayError("INCONSISTENT_DATA")
    return sections, enrollments, assessments, results

def interval(e):
    return e.model_dump(mode="json", include={"starts_on", "ends_on", "effective_ends_on"})

def score_extrema(assessments: list[dict], coverage: str) -> dict:
    """Raw recorded points in one section; never normalize or replace originals."""
    if coverage != "complete":
        return {"status": "UNAVAILABLE", "reason": "PARTIAL_COVERAGE"}
    graded = [(a, r) for a in assessments for r in a["results"] if r["state"] == "graded"]
    if not graded:
        return {"status": "UNAVAILABLE", "reason": "NO_GRADED_RESULTS"}
    if len({number(a["max_points"]) for a, _ in graded}) != 1:
        return {"status": "UNAVAILABLE", "reason": "INCOMPARABLE_SCALES"}
    scores = [number(r["score"]) for _, r in graded]
    def matches(target):
        return [{"assessment_ref": a["ref"], "score": r["score"],
                 "performed_on": r["performed_on"], "enrollment_period": r["enrollment_period"]}
                for a, r in graded if number(r["score"]) == target]
    return {"status": "AVAILABLE", "max_points": graded[0][0]["max_points"],
            "minimum": matches(min(scores)), "maximum": matches(max(scores))}

class ToolExecutor:
    def __init__(self, gateway: AcademicGateway):
        self.gateway = gateway

    async def execute(self, name: str, args: dict, context: AccessContext) -> dict:
        try:
            if name == "get_my_subjects":
                parsed = SubjectsArgs.model_validate(args)
            elif name == "get_my_assessments":
                parsed = AssessmentsArgs.model_validate(args)
            else:
                return {"status": "INVALID_TOOL"}
        except ValidationError:
            return {"status": "INVALID_ARGUMENT"}
        try:
            journey = await self.gateway.journey(context)
            sections, enrollments, assessments, results = project(journey, context)
            meta = {"status": "SUCCESS", "coverage": journey.coverage,
                    "retrieved_at": journey.retrieved_at.isoformat(), "academic_term_ref": context.academic_term_ref}
            if isinstance(parsed, SubjectsArgs):
                query = normalize(parsed.query or "")
                data = []
                for s in sections.values():
                    if query and not any(query in normalize(v) for v in (s.name, s.code, s.subject.name, s.subject.code)):
                        continue
                    data.append({**s.model_dump(mode="json"), "enrollments": [
                        interval(e) for e in enrollments.values() if e.class_section_ref == s.ref]})
                return {**meta, "subjects": data}
            section = sections.get(parsed.class_section_ref)
            if section is None:
                raise GatewayError("NOT_FOUND" if journey.coverage == "complete" else "PARTIAL")
            selected = [a for a in assessments.values() if a.class_section_ref == section.ref
                        and (parsed.subdivision_ref is None or a.subdivision.ref == parsed.subdivision_ref)]
            if parsed.subdivision_ref and not selected and not any(
                    a.subdivision.ref == parsed.subdivision_ref and a.class_section_ref == section.ref
                    for a in assessments.values()):
                raise GatewayError("NOT_FOUND" if journey.coverage == "complete" else "PARTIAL")
            data = []
            for a in selected:
                own = []
                for r in results.values():
                    if r.assessment_ref != a.ref:
                        continue
                    e = enrollments.get(r.enrollment_ref)
                    if e is None:
                        continue
                    own.append({**r.model_dump(mode="json", exclude={"enrollment_ref", "assessment_ref"}),
                        "enrollment_period": interval(e)})
                data.append({**a.model_dump(mode="json"), "results": own})
            return {**meta, "section": section.model_dump(mode="json"), "assessments": data,
                    "score_extrema": score_extrema(data, journey.coverage)}
        except GatewayError as error:
            return {"status": error.status}
