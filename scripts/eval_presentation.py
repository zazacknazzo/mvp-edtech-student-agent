"""Generate synthetic Gate 03 examples/schemas; validate only mock data fields."""
import asyncio
import json
from pathlib import Path

from pydantic import TypeAdapter

from student_agent.contracts import AccessContext, TurnIntent
from student_agent.dispatch import DisabledModel
from student_agent.gateway import FakeAcademicGateway
from student_agent.presentation import ChoiceCard, PRESENTATION_ADAPTER, TurnContent, turn_content
from student_agent.runtime import Runtime, Thread
from student_agent.tools import ToolExecutor

ROOT = Path(__file__).resolve().parents[1]


def validate_mocks():
    mocks = json.loads((ROOT / 'docs/sprint03/web-mocks.json').read_text())
    results = []
    for case in mocks['cases']:
        body = case['response']['body']
        validated = []
        for presentation in body.get('presentations', []) + ([body['presentation']] if body.get('presentation') else []):
            PRESENTATION_ADAPTER.validate_python(presentation)
            validated.append('AcademicPresentation')
        for card in body.get('choices', []):
            ChoiceCard.model_validate(card)
            validated.append('ChoiceCard')
        if 'mode' in body:
            TurnContent.model_validate({key: body[key] for key in TurnContent.model_fields})
            validated.append('TurnContent')
        results.append({'id': case['id'], 'validated_data': validated,
                        'http_session_envelope': 'DEFERRED_GATE04'})
    return results


async def examples():
    examples = {}
    for student in ('a', 'b'):
        context = AccessContext(owner=f'synthetic-{student}', academic_term_ref='term:10')
        executor = ToolExecutor(FakeAcademicGateway(ROOT / f'student_agent/fixtures/vertical-slice/journey-{student}.json', context))
        runtime = Runtime(DisabledModel(), executor, source_coverage='partial')
        for operation in ('subjects', 'assessments', 'minimum'):
            request = TurnIntent(operation=operation, target='self', **({} if operation == 'subjects' else {'selection': 'section:10'}))
            result = await runtime.query_typed(Thread(context), context, intent=request, include_presentation=True)
            assert result.status == 'SUCCESS' and result.events[-1]['model_calls'] == 0
            examples[f'{student}-{operation}'] = turn_content(result).model_dump(mode='json')
    context = AccessContext(owner='synthetic-choice', academic_term_ref='term:1')
    runtime = Runtime(DisabledModel(), ToolExecutor(FakeAcademicGateway(
        ROOT / 'student_agent/fixtures/journey-two-subdivisions.json', context)))
    for name, request in [('current-choice', TurnIntent(operation='assessments', target='self', query='Matemática')),
                          ('missing-scope', TurnIntent(operation='assessments', target='self'))]:
        result = await runtime.query_typed(Thread(context), context, intent=request, include_presentation=True)
        examples[name] = turn_content(result).model_dump(mode='json')
    return examples


async def main():
    output = ROOT / 'artifacts/sprint03-presentation'
    output.mkdir(parents=True, exist_ok=True)
    data = {'examples': await examples(), 'mock_validation': validate_mocks(), 'schemas': {
        'AcademicPresentation': PRESENTATION_ADAPTER.json_schema(),
        'ChoiceCard': TypeAdapter(ChoiceCard).json_schema(),
        'TurnContent': TypeAdapter(TurnContent).json_schema()}}
    for name, value in data.items():
        (output / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'examples': len(data['examples']), 'mocks_examined': len(data['mock_validation']),
                      'schemas': list(data['schemas']), 'model_calls': 0, 'scope': 'DATA_ONLY'}))


if __name__ == '__main__':
    asyncio.run(main())
