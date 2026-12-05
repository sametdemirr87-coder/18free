import worker from '../src/index.js';

const rows = new Map();
rows.set('minerbytsfree_runtime', {
  project: 'minerbytsfree', licenses: [], settings: { heartbeat_seconds: 30 },
  zuncia: { licenses: [], settings: { heartbeat_seconds: 30 } },
  aztlacoin: { licenses: [], settings: { heartbeat_seconds: 30 } },
  cryptocrops: { licenses: [{ id:'1', name:'Test', key:'MBF-TEST', active:true, allowed_client_id:'client-1' }], settings: { heartbeat_seconds:30 } },
  lightningminer: { licenses: [{ id:'lm-1', name:'Lightning Test', key:'NXL-TEST', active:true, allowed_client_id:'lm-client-1' }], settings: { heartbeat_seconds:30 } },
  beemining: { licenses: [], settings: { heartbeat_seconds:30 } }
});
rows.set('cryptocrops_bot_bundle', { name:'bot.txt', content:'console.log("ok")', hash:'hash-1', version:1 });

globalThis.fetch = async (input, init = {}) => {
  const request = input instanceof Request ? input : new Request(input, init);
  const url = new URL(request.url);
  if (url.hostname === 'primary.invalid') return new Response('suspended', { status:503 });
  if (url.hostname === 'api.telegram.org') {
    if (url.pathname.endsWith('/getChat')) return Response.json({ ok:true, result:{ id:777, type:'private', username:'test_user' } });
    if (url.pathname.endsWith('/getMe')) return Response.json({ ok:true, result:{ id:12345, username:'nexus_test_bot' } });
    return Response.json({ ok:true, result:{ message_id:99 } });
  }
  if (url.hostname !== 'db.invalid') throw new Error(`unexpected fetch ${url}`);
  if (request.method === 'GET') {
    const match = url.searchParams.get('key') || '';
    const key = decodeURIComponent(match.replace(/^eq\./, ''));
    return Response.json(rows.has(key) ? [{ value:rows.get(key) }] : []);
  }
  const payload = await request.json(); rows.set(payload.key, payload.value);
  return new Response(null, { status:201 });
};

const env = {
  PRIMARY_ORIGIN:'https://primary.invalid', PROJECT_NAME:'minerbytsfree',
  SUPABASE_URL:'https://db.invalid', SUPABASE_SERVICE_KEY:'secret', ADMIN_TOKEN:'admin'
};

// AztlaCoin must stay on its dedicated Supabase row. A stale Render process
// may still overwrite the legacy shared blob, but must not make a newly
// generated AztlaCoin license disappear.
const aztlaCreate = await worker.fetch(new Request('https://gateway.invalid/aztlacoin/admin/license/create', {
  method:'POST', headers:{ 'Content-Type':'application/json', 'X-Admin-Token':'admin' },
  body:JSON.stringify({ name:'Persistent User', allowed_client_id:'azt-client-1' })
}), env).then(response => response.json());
if (!aztlaCreate.success || !aztlaCreate.license?.id) throw new Error(`aztlacoin create failed: ${JSON.stringify(aztlaCreate)}`);
if (!rows.get('aztlacoin_runtime_v1')?.licenses?.some(row => row.id === aztlaCreate.license.id)) throw new Error('aztlacoin was not saved to its dedicated row');
rows.get('minerbytsfree_runtime').aztlacoin.licenses = [];
const aztlaList = await worker.fetch(new Request('https://gateway.invalid/aztlacoin/admin/licenses', {
  headers:{ 'X-Admin-Token':'admin' }
}), env).then(response => response.json());
if (!aztlaList.licenses?.some(row => row.id === aztlaCreate.license.id)) throw new Error('stale shared state erased the dedicated aztlacoin license');

const authRequest = new Request('https://gateway.invalid/cryptocrops/api/auth', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ license_key:'MBF-TEST', client_id:'client-1', script_id:'script-1' })
});
const authResponse = await worker.fetch(authRequest, env);
const auth = await authResponse.json();
if (!auth.success || !auth.token) throw new Error(`auth failed: ${JSON.stringify(auth)}`);
if (rows.get('nexus_router_control')?.mode !== 'secondary') throw new Error('router did not persist secondary mode');

const heartbeatResponse = await worker.fetch(new Request('https://gateway.invalid/cryptocrops/api/heartbeat', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ token:auth.token, client_id:'client-1', script_id:'script-1' })
}), env);
const heartbeat = await heartbeatResponse.json();
if (!heartbeat.success) throw new Error(`heartbeat failed: ${JSON.stringify(heartbeat)}`);

const runtime = { token:auth.token, license_key:'MBF-TEST', client_id:'client-1', script_id:'script-1' };
const registerResponse = await worker.fetch(new Request('https://gateway.invalid/cryptocrops/api/telegram/register', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ ...runtime, telegram_token:'123456:TEST_TOKEN', telegram_chat_id:'777' })
}), env);
const registered = await registerResponse.json();
if (!registered.success) throw new Error(`telegram register failed: ${JSON.stringify(registered)}`);

const createResponse = await worker.fetch(new Request('https://gateway.invalid/cryptocrops/api/telegram/captcha/create', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ ...runtime, kind:'farm', site_key:'10000000-ffff-ffff-ffff-000000000001', page_url:'https://cryptocrops.net/farm/' })
}), env);
const created = await createResponse.json();
if (!created.success || !created.captcha_id) throw new Error(`captcha create failed: ${JSON.stringify(created)}`);
const expectedSolveUrl = `https://gateway.invalid/cryptocrops/telegram/captcha/${created.captcha_id}`;
if (created.solve_url !== expectedSolveUrl) throw new Error(`wrong solve url: ${created.solve_url}`);

// Parallel CAPTCHA creation used to overwrite the shared telegram_captchas JSON
// object, leaving valid Telegram buttons with "session not found". Each session
// must now live in its own Supabase row and survive concurrent creation.
const parallelCreates = await Promise.all(['farm','faucet'].map(kind => worker.fetch(new Request('https://gateway.invalid/cryptocrops/api/telegram/captcha/create', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ ...runtime, kind, site_key:'10000000-ffff-ffff-ffff-000000000001', page_url:'https://cryptocrops.net/earn/' })
}), env).then(response => response.json())));
for (const parallel of parallelCreates) {
  if (!parallel.success || !parallel.solve_url) throw new Error(`parallel captcha create failed: ${JSON.stringify(parallel)}`);
  const parallelPage = await worker.fetch(new Request(parallel.solve_url), env);
  if (parallelPage.status !== 200) throw new Error(`parallel captcha session was overwritten: ${parallelPage.status}`);
}

const pageResponse = await worker.fetch(new Request(created.solve_url), env);
const pageHtml = await pageResponse.text();
if (pageResponse.status !== 200 || !pageHtml.includes('Nexus CryptoCrops CAPTCHA') || !pageHtml.includes('/cryptocrops/api/telegram/captcha/solve') || !pageHtml.includes('10000000-ffff-ffff-ffff-000000000001') || !pageHtml.includes('&host=cryptocrops.net')) throw new Error(`standalone captcha page failed: ${pageResponse.status}`);

const captchaToken = 'test-captcha-token-that-is-long-enough';
const solveResponse = await worker.fetch(new Request('https://gateway.invalid/cryptocrops/api/telegram/captcha/solve', {
  method:'POST', headers:{ 'Content-Type':'application/json' }, body:JSON.stringify({ captcha_id:created.captcha_id, captcha_token:captchaToken })
}), env);
const solved = await solveResponse.json();
if (!solved.success) throw new Error(`captcha solve failed: ${JSON.stringify(solved)}`);

const statusUrl = new URL('https://gateway.invalid/cryptocrops/api/telegram/captcha/status');
Object.entries({ ...runtime, captcha_id:created.captcha_id }).forEach(([key,value]) => statusUrl.searchParams.set(key, value));
const statusResponse = await worker.fetch(new Request(statusUrl), env);
const status = await statusResponse.json();
if (!status.success || !status.solved || status.captcha_token !== captchaToken) throw new Error(`captcha token relay failed: ${JSON.stringify(status)}`);

const ackResponse = await worker.fetch(new Request('https://gateway.invalid/cryptocrops/api/telegram/captcha/ack', {
  method:'POST', headers:{ 'Content-Type':'application/json' }, body:JSON.stringify({ ...runtime, captcha_id:created.captcha_id })
}), env);
const ack = await ackResponse.json();
if (!ack.success) throw new Error(`captcha ack failed: ${JSON.stringify(ack)}`);
const progressResponse = await worker.fetch(new Request(`https://gateway.invalid/cryptocrops/api/telegram/captcha/progress/${created.captcha_id}`), env);
const progress = await progressResponse.json();
if (!progress.success || progress.status !== 'consumed') throw new Error(`captcha consume state failed: ${JSON.stringify(progress)}`);

const lightningAuthResponse = await worker.fetch(new Request('https://gateway.invalid/lightningminer/api/auth', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ license_key:'NXL-TEST', client_id:'lm-client-1', script_id:'lm-script-1' })
}), env);
const lightningAuth = await lightningAuthResponse.json();
if (!lightningAuth.success || !lightningAuth.token) throw new Error(`lightning auth failed: ${JSON.stringify(lightningAuth)}`);
const lightningRuntime = { token:lightningAuth.token, license_key:'NXL-TEST', client_id:'lm-client-1', script_id:'lm-script-1' };
const lightningRegister = await worker.fetch(new Request('https://gateway.invalid/lightningminer/api/telegram/register', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ ...lightningRuntime, telegram_token:'123456:TEST_TOKEN', telegram_chat_id:'777' })
}), env).then(response => response.json());
if (!lightningRegister.success) throw new Error(`lightning telegram register failed: ${JSON.stringify(lightningRegister)}`);
const lightningCreated = await worker.fetch(new Request('https://gateway.invalid/lightningminer/api/telegram/captcha/create', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ ...lightningRuntime, kind:'mini-game', site_key:'10000000-ffff-ffff-ffff-000000000001', page_url:'https://lightningminer.com/games/play?game=hash-rush' })
}), env).then(response => response.json());
if (!lightningCreated.success || !lightningCreated.captcha_id.startsWith('lm_')) throw new Error(`lightning captcha create failed: ${JSON.stringify(lightningCreated)}`);
const lightningPageResponse = await worker.fetch(new Request(lightningCreated.solve_url), env);
const lightningPageHtml = await lightningPageResponse.text();
if (lightningPageResponse.status !== 200 || !lightningPageHtml.includes('Nexus LightningMiner CAPTCHA') || !lightningPageHtml.includes('/lightningminer/api/telegram/captcha/solve') || !lightningPageHtml.includes('&host=lightningminer.com')) throw new Error('lightning standalone captcha page failed');

const beeCreated = await worker.fetch(new Request('https://gateway.invalid/beemining/admin/license/create', {
  method:'POST', headers:{ 'Content-Type':'application/json', 'X-Admin-Token':'admin' },
  body:JSON.stringify({ name:'Bee User', allowed_client_id:'bee-client-1' })
}), env).then(response => response.json());
if (!beeCreated.success || !beeCreated.license?.key?.startsWith('BEE-')) throw new Error(`beemining create failed: ${JSON.stringify(beeCreated)}`);
const beeAuth = await worker.fetch(new Request('https://gateway.invalid/beemining/api/auth', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ license_key:beeCreated.license.key, client_id:'bee-client-1', script_id:'bee-script-1' })
}), env).then(response => response.json());
if (!beeAuth.success || !beeAuth.token) throw new Error(`beemining auth failed: ${JSON.stringify(beeAuth)}`);
const crossAppAuth = await worker.fetch(new Request('https://gateway.invalid/aztlacoin/api/auth', {
  method:'POST', headers:{ 'Content-Type':'application/json' },
  body:JSON.stringify({ license_key:beeCreated.license.key, client_id:'bee-client-1', script_id:'bee-script-1' })
}), env).then(response => response.json());
if (crossAppAuth.success) throw new Error('beemining key leaked into aztlacoin namespace');

console.log('cloudflare worker smoke test: ok');
