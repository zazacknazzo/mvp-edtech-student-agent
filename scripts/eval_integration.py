"""Gate 05-A browser/proxy consumer probe. This is not Kaique's frontend.

Requires optional playwright==1.57.0 and an explicitly supplied local Chromium.
No browser download, academic backend/PG or provider is invoked.
"""
import argparse
import asyncio
import json
from pathlib import Path

from student_agent.tests.test_web_proxy import running_proxy

PROBE = r"""async () => {
  const base = '/student-agent/v1';
  const rows = [];
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const request = async (path, method='GET', body) => {
    const r = await fetch(base + path, {method, credentials:'same-origin', cache:'no-store',
      headers: {'Content-Type':'application/json', 'X-Student-Agent-Request':'1'},
      ...(body === undefined ? {} : {body: JSON.stringify(body)})});
    const data = r.status === 204 ? null : await r.json();
    check(r.headers.get('Cache-Control') === 'no-store', 'no-store');
    if (data?.contract_version) check(data.contract_version === 'student-agent-web-v0', 'version');
    rows.push({path, http_status:r.status, status:data?.status ?? null,
      model_calls:data?.telemetry?.model_calls ?? null});
    return {code:r.status, data};
  };
  const authenticate = alias => request('/dev/session', 'POST',
    {username:'synthetic-' + alias, password:'synthetic-only'});
  check((await request('/session')).code === 401, 'unauthenticated');
  check((await authenticate('a')).code === 200, 'login A');
  check(!document.cookie.includes('student_agent_session'), 'HttpOnly cookie');
  let state = (await request('/threads','POST',{})).data;
  const aThread = state.thread_id;
  const send = async input => {
    const r = await request('/threads/' + state.thread_id + '/turns', 'POST',
      {client_turn_id:crypto.randomUUID(), expected_revision:state.revision, input});
    if (r.data?.revision !== undefined) state.revision = r.data.revision;
    return r;
  };
  const a = await send({kind:'typed',intent:{operation:'assessments',target:'self',selection:'section:10',
    subdivision_ref:'subdivision:40'}});
  check(a.data.presentation.payload.assessments[0].results[0].score === '0', 'A zero');
  check(a.data.telemetry.model_calls === 0, 'zero model');
  const card = (await send({kind:'text',text:'E a menor?'})).data;
  const accept = card.choices.find(c => c.field === 'confirm_intent').options.find(o => o.value === 'accept');
  check(accept.label.includes('section:10') && accept.label.includes('subdivision:40'), 'scope label');
  const accepted = await send({kind:'confirm',decision_id:card.decision.id,accept:true});
  check(accepted.code === 200 && accepted.data.telemetry.model_calls === 0, 'confirm');
  check((await send({kind:'confirm',decision_id:card.decision.id,accept:true})).code === 409, 'single use');
  check((await request('/threads/' + state.thread_id + '/dashboard?selection=section:10')).code === 200, 'dashboard');
  check((await send({kind:'text',text:'Explique evaporação'})).code === 503, 'provider disabled');
  // A real UI must discard data/cards/transcript before replacing the session.
  state = null;
  check((await authenticate('b')).code === 200, 'login B');
  check((await request('/threads/' + aThread)).code === 404, 'old thread gone');
  state = (await request('/threads','POST',{})).data;
  const b = await send({kind:'typed',intent:{operation:'assessments',target:'self',selection:'section:10'}});
  check(b.data.presentation.payload.assessments[0].results[0].score === '9.50', 'B isolated');
  state = null;
  check((await request('/session','DELETE')).code === 204, 'logout');
  check((await request('/session')).code === 401, 'revocation');
  await authenticate('ambiguous');
  state = (await request('/threads','POST',{})).data;
  const choice = (await send({kind:'typed',intent:{operation:'assessments',target:'self',query:'Matemática'}})).data;
  const option = choice.choices.find(c => c.field === 'selection').options[0].value;
  check((await send({kind:'confirm',decision_id:choice.decision.id,accept:true,selection:option})).code === 200, 'choice');
  await request('/session','DELETE');
  return {rows, confirmation_label:accept.label, http_only:true, automatic_retries:0,
    frontend_executed:false, probe_only:true};
}"""


async def evaluate(executable):
    from playwright.async_api import async_playwright
    async with running_proxy() as (client, fixture, app):
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(executable_path=executable, headless=True)
            try:
                context = await browser.new_context()
                page = await context.new_page()
                # Deliberate JSON 404; only supplies a same-origin browser document.
                await page.goto(str(client.base_url))
                result = await page.evaluate(PROBE)
                result['browser_version'] = browser.version
                await context.close()
            finally:
                await browser.close()
        assert not app.state.service.sessions
        assert not fixture.active_tokens
        result['active_tokens_after_logout'] = 0
        result['academic_reads'] = fixture.reads
    result.update(gate='05-A', upstream='MockTransport synthetic', model_calls=0,
        postgresql_executed=False, backend_executed=False, frontend_executed=False,
        teardown='browser closed; both socket servers stopped; proxy port closed; no active synthetic token')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser-executable', required=True)
    args = parser.parse_args()
    result = asyncio.run(evaluate(args.browser_executable))
    target = Path('artifacts/integration')
    target.mkdir(parents=True, exist_ok=True)
    (target/'browser-proxy.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'gate':'05-A', 'browser_proxy':'PASS', 'requests':len(result['rows']),
        'model_calls':0, 'backend_executed':False, 'frontend_executed':False}))


if __name__ == '__main__':
    main()
