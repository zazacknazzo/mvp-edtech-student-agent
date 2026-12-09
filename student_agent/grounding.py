"""Small per-turn evidence/selection state and deterministic academic rendering."""
from dataclasses import dataclass
import json
import re

from .contracts import TurnIntent
from .gateway import GatewayError
from .tools import normalize
from .presentation import (SubjectsPresentation, AssessmentsPresentation, ChoiceCard, ChoiceOption)

RENDER_VERSION = "academic-render-v2"


@dataclass(frozen=True)
class Selection:
    # Selectors only. No grades, identity, permission or cached academic facts.
    query: str | None
    choice: str | None
    operation: str
    subdivision_ref: str | None = None
    resolved_ref: str | None = None


def label(value):
    """Quote untrusted data and escape markup/control characters, not instructions."""
    return re.sub(r"([`*_\[\]()!<>#])", r"\\\1", json.dumps(value, ensure_ascii=False))


def points(value):
    return value.replace(".", ",")


def metadata(data):
    section = data.get("section") or next(iter(data.get("subjects", [])), None)
    period = section["academic_term"] if section else None
    scope = (f"Período {label(period['name'])}: de {period['starts_on']} a {period['ends_on']}. "
             if period else "Período autorizado sem nome disponível no recorte. ")
    text = f"Consulta em {data['retrieved_at']}. {scope}Atualização da fonte desconhecida."
    if data["coverage"] != "complete":
        text += " Cobertura parcial: podem existir outros registros; ausência e extremos globais não estão confirmados."
    return text


def subjects_text(data, *, clarify=False):
    lines = [metadata(data)]
    lines += [f"- {label(s['code'])}: {label(s['name'])}" for s in data["subjects"]]
    if clarify:
        lines.append("Escolha explicitamente uma das ofertas pelo nome ou código antes de consultar avaliações.")
    elif not data["subjects"]:
        lines.append("Nenhuma oferta registrada no recorte consultado." if data["coverage"] == "complete"
                     else "Não foi possível confirmar as ofertas neste recorte parcial.")
    return "\n".join(lines)


def assessments_text(data, operation, subdivision_ref=None):
    lines = [f"Oferta: {label(data['section']['code'])} — {label(data['section']['name'])}.", metadata(data)]
    assessments = data["assessments"]
    if subdivision_ref is None:
        lines.append("Recorte de avaliações: ano letivo inteiro.")
    else:
        period = next(a["subdivision"] for a in assessments if a["subdivision"]["ref"] == subdivision_ref)
        lines.append(f"Recorte de avaliações: {label(period['name'])}, de {period['starts_on']} a {period['ends_on']}.")
    if operation in {"minimum", "maximum"}:
        extrema = data.get("score_extrema", {})
        if data["coverage"] != "complete" or extrema.get("status") != "AVAILABLE":
            reasons = {"INCOMPARABLE_SCALES": "As escalas dos resultados não são comparáveis.",
                       "NO_GRADED_RESULTS": "Não há resultados avaliados comparáveis no recorte."}
            lines.append(reasons.get(extrema.get("reason"), "A cobertura não permite confirmar um extremo global."))
            return "\n".join(lines)
        key = "minimum" if operation == "minimum" else "maximum"
        term = "Menor" if key == "minimum" else "Maior"
        names = {a["ref"]: a["name"] for a in assessments}
        lines.append(f"{term} pontuação registrada no recorte atual (incluindo empates):")
        for item in extrema[key]:
            period = item["enrollment_period"]
            lines.append(f"- {label(names[item['assessment_ref']])}: {points(item['score'])}/{points(extrema['max_points'])}; "
                         f"realização {item['performed_on']}; vínculo [{period['starts_on']}, {period['effective_ends_on']}).")
        return "\n".join(lines)
    states = {"graded": "avaliado", "absent": "ausente", "excused": "dispensado", "pending": "pendente"}
    if not assessments:
        lines.append("Nenhuma avaliação registrada no recorte consultado." if data["coverage"] == "complete"
                     else "Nenhuma avaliação disponível neste recorte parcial; outros registros podem existir.")
    for a in assessments:
        lines.append(f"- {label(a['name'])}; subdivisão {label(a['subdivision']['name'])}; "
                     f"realização {a['performed_on']}; máximo {points(a['max_points'])}; peso informado {a['weight']}.")
        if a["original_assessment_ref"]:
            lines.append("  Recuperação: registro separado da avaliação original.")
        if not a["results"]:
            lines.append("  Sem resultado registrado no recorte conhecido." if data["coverage"] == "complete"
                         else "  Resultado indisponível no recorte parcial; não implica ausência de registro.")
        for r in a["results"]:
            score = f"{points(r['score'])}/{points(a['max_points'])}" if r["state"] == "graded" else "sem pontuação"
            e = r["enrollment_period"]
            lines.append(f"  {states[r['state']]}: {score}; realização efetiva {r['performed_on']}; "
                         f"lançamento {r['recorded_at']}; vínculo [{e['starts_on']}, {e['effective_ends_on']}).")
    if operation == "recovery" or any(a["original_assessment_ref"] for a in assessments):
        lines.append("A API não fornece regras de média, aprovação ou substituição por recuperação. "
                     "Original e recuperação permanecem registros distintos. Dispensa não informa falta justificada.")
    return "\n".join(lines)


class TurnEvidence:
    def __init__(self, intent: TurnIntent, previous: Selection | None):
        self.intent = intent
        followup = intent.query is None and intent.operation not in {"general", "subjects"}
        self.query = previous.query if followup and previous else intent.query
        self.choice = intent.selection or (previous.choice if followup and previous else None)
        self.previous_ref = previous.resolved_ref if followup and previous else None
        # Omission inherits; explicit null clears. A new offer selector resets.
        # Completing a still-ambiguous first choice keeps its requested period.
        self.period_explicit = "subdivision_ref" in intent.model_fields_set
        new_choice = (intent.selection is not None and self.previous_ref is not None
                      and normalize(intent.selection) not in {
                          normalize(previous.choice or ""), normalize(self.previous_ref)})
        self.subdivision_ref = (intent.subdivision_ref if self.period_explicit else
                                previous.subdivision_ref if followup and previous and not new_choice else None)
        self.subjects = None
        self.selected = None
        self.assessments = None
        self.choice_candidates = []

    @property
    def missing_scope(self):
        return self.intent.operation not in {"general", "subjects"} and not self.query and not self.choice

    def subject_args(self):
        return {"query": self.query} if self.query is not None else {}

    def resolve(self, data):
        self.subjects, self.assessments, self.selected = data, None, None
        self.choice_candidates = []
        if data["coverage"] != "complete":
            return "PARTIAL", subjects_text(data)
        if self.intent.operation == "subjects":
            return None
        candidates = data["subjects"]
        if self.choice is not None:
            candidates = [s for s in candidates if normalize(self.choice) in {
                normalize(s["code"]), normalize(s["name"]), normalize(s["ref"])}]
        if not candidates:
            return "NOT_FOUND", "Não foi possível confirmar a oferta no recorte autorizado atual."
        if len(candidates) != 1:
            self.choice_candidates = candidates
            return "CLARIFICATION_REQUIRED", subjects_text({**data, "subjects": candidates}, clarify=True)
        if (self.previous_ref is not None and candidates[0]["ref"] != self.previous_ref
                and (self.intent.selection is None or (not self.period_explicit and self.subdivision_ref is not None))):
            self.choice_candidates = data["subjects"]
            return "CLARIFICATION_REQUIRED", (subjects_text(data, clarify=True) +
                    "\nA referência da oferta mudou. Confirme a oferta e o recorte temporal; não ampliei a consulta.")
        self.selected = candidates[0]
        return None

    def snapshot(self):
        return Selection(self.query, self.choice, self.intent.operation, self.subdivision_ref,
                         self.selected["ref"] if self.selected else self.previous_ref)

    def accept_assessments(self, data):
        """Reject a different offer/period between independent gateway reads."""
        if (self.selected is None or any(data["section"][k] != self.selected[k]
                for k in ("ref", "code", "name", "subject", "academic_term"))
                or (self.subdivision_ref is not None and any(
                    a["subdivision"]["ref"] != self.subdivision_ref for a in data["assessments"]))):
            raise GatewayError("INCONSISTENT_DATA")
        self.assessments = data

    def choices(self, status):
        if (status != "CLARIFICATION_REQUIRED" or not self.subjects
                or self.subjects["coverage"] != "complete" or not self.choice_candidates):
            return ()
        return (ChoiceCard(field="selection", options=[ChoiceOption(
            value=s["ref"], label=f"{s['code']} — {s['name']}") for s in self.choice_candidates]),)

    def presentation(self, status, source_coverage="unknown"):
        """Map the renderer's current projection, with no reads or calculations."""
        if status not in {"SUCCESS", "PARTIAL"}:
            return None
        if self.assessments is not None:
            return AssessmentsPresentation(payload=self.assessments, source_coverage=source_coverage)
        if self.subjects is not None:
            return SubjectsPresentation(payload=self.subjects, source_coverage=source_coverage)
        return None

    def render(self):
        if self.intent.operation == "subjects" and self.subjects is not None:
            return "SUCCESS", subjects_text(self.subjects)
        if self.assessments is not None:
            return ("SUCCESS" if self.assessments["coverage"] == "complete" else "PARTIAL",
                    assessments_text(self.assessments, self.intent.operation, self.subdivision_ref))
        return "GROUNDING_REQUIRED", "Não houve consulta acadêmica válida neste turno; não posso afirmar notas ou regras pelo histórico."
