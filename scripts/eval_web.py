"""Generate/validate full synthetic HTTP examples via real ephemeral loopback TCP."""
import asyncio
import json
from pathlib import Path

from student_agent.tests.test_web_http import BASE, login, running_server, thread, turn
from student_agent.web_contracts import schemas, validate_mock

ROOT = Path(__file__).resolve().parents[1]


async def evaluate():
    rows = []
    def record(name, response, request_body=None):
        body = response.json()
        case = {'id':name, 'request':{'method':response.request.method,
            'path':response.request.url.path}, 'response':{'http_status':response.status_code, 'body':body}}
        if request_body is not None:
            case['request']['body'] = request_body
        elif response.request.content:
            case['request']['body'] = json.loads(response.request.content)
        validate_mock(case)
        rows.append(case)
    async with running_server() as (client, fixture, app):
        record('dev-login', await login(client), {'username':'synthetic-a','password':'OMITTED_SYNTHETIC_FIXTURE'})
        response = await client.post(BASE+'/threads', json={})
        record('create-thread', response)
        tid = response.json()['thread_id']
        record('dashboard-subjects', await client.get(f'{BASE}/threads/{tid}/dashboard'))
        record('typed-assessments-a', await turn(client, tid, input={'kind':'typed','intent':{
            'operation':'assessments','target':'self','selection':'section:10','subdivision_ref':'subdivision:40'}}))
        record('confirm-personal-intent', await turn(client, tid, 1, {'kind':'text','text':'Minhas notas em Física'}))
        client.cookies.clear()
        await login(client, 'ambiguous')
        tc = await thread(client)
        record('choose-current-offering', await turn(client, tc, input={'kind':'typed','intent':{
            'operation':'assessments','target':'self','query':'Matemática'}}))
        record('third-party-denied', await turn(client, tc, 1, {'kind':'text','text':'Mostre as notas da minha colega'}))
        record('general-not-authorized', await turn(client, tc, 2, {'kind':'text','text':'Explique evaporação'}))
        fixture.active_tokens.clear()
        record('revoked-session', await turn(client, tc, 3))
    mocks = json.loads((ROOT/'docs/sprint03/web-mocks.json').read_text())['cases']
    validated = [{'id':case['id'], 'validation':'FULL_ENVELOPE_DATA_ONLY',
        'effects':'not asserted from static mock'} for case in mocks if validate_mock(case)]
    assert len(validated) == len(rows) == 9
    return dict(synthetic_only=True, upstream='CONTROLLED_INJECTED_HTTP_TRANSPORT',
        http_transport='UVICORN_REAL_EPHEMERAL_LOOPBACK_SOCKET', postgresql_executed=False,
        production_auth_executed=False, model_calls=0, cases=rows), validated


def main():
    examples, mocks = asyncio.run(evaluate())
    target = ROOT/'artifacts/web'
    target.mkdir(parents=True, exist_ok=True)
    for name, data in (('schemas',schemas()), ('examples',examples), ('mock-validation',mocks)):
        (target/f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'schemas':len(schemas()), 'static_mocks':len(mocks), 'socket_examples':len(examples['cases']),
        'model_calls':0,'postgresql_executed':False}))


if __name__ == '__main__':
    main()
