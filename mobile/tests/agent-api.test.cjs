const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');

function client(fetch, timers = {}) {
  const modules = {};
  for (const name of ['session-history', 'agent-api']) {
    const source = ts.transpileModule(readFileSync(resolve(__dirname, '../src/services', name + '.ts'), 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    }).outputText;
    const exports = {};
    runInNewContext(source, { exports, URL, AbortController, setTimeout, clearTimeout, fetch, ...timers,
      require: (id) => id === '@/services/session-history' ? modules['session-history'] : {} });
    modules[name] = exports;
  }
  return modules['agent-api'];
}

const reply = (body) => ({ ok: true, json: async () => body });
const follow = (api, address = 'http://pc:8000', token = 'local-test', text = 'Leite') =>
  api.followAgent(address, token, text, () => {}, () => {});

test('envia o pedido de carrinho e recebe o resumo verificado', async () => {
  const session = { id: 'session-1', started_at: '2026-11-04T12:00:00Z', duration_ms: 50,
    status: 'completed', request: 'Adiciona leite.', description: 'Verificado.', products: [],
    cart: [{ name: 'Leite', quantity: 1 }], operations: [] };
  const api = client(async (url, options) => {
    if (url.endsWith('/health')) return reply({ status: 'ok' });
    assert.equal(options.headers.Authorization, 'Bearer local-test');
    if (url.endsWith('/sessions')) {
      assert.deepEqual(JSON.parse(options.body), { text: 'Adiciona leite.', mode: 'cart' });
      return reply({ id: session.id });
    }
    assert.equal(url, 'http://pc:8000/agent/sessions/session-1');
    assert.equal(options.method, 'GET');
    return reply({ id: session.id, status: 'completed', operations: [], session, run_id: 'run-1' });
  }, { setTimeout: (fn, ms) => setTimeout(fn, ms === 2000 ? 0 : ms) });
  const result = await follow(api, undefined, undefined, ' Adiciona leite. ');
  assert.equal(result.runId, 'run-1');
  assert.deepEqual(result.session.cart, session.cart);
});

test('backend indisponível termina em 5 segundos sem enviar o pedido', async () => {
  let expire;
  let delay;
  const api = client((url, options) => {
    assert.equal(url, 'http://pc:8000/health');
    assert.equal(options.headers, undefined);
    return new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(new Error('aborted'))));
  }, {
    setTimeout: (callback, milliseconds) => { expire = callback; delay = milliseconds; return 1; },
    clearTimeout: () => {},
  });
  const verdict = assert.rejects(follow(api), /backend não respondeu em 5 segundos/);
  expire();
  await verdict;
  assert.equal(delay, 5000);
});

test('recusa configuração e pedidos inválidos antes de enviar credenciais', async () => {
  const api = client(() => assert.fail('Não deve enviar HTTP'));
  for (const address of ['localhost:8000', 'ftp://pc', 'http://user:password@pc', 'http://pc:8000/docs']) {
    await assert.rejects(follow(api, address), api.AgentApiError);
  }
  await assert.rejects(follow(api, undefined, ''), api.AgentApiError);
  await assert.rejects(follow(api, undefined, undefined, ' '), api.AgentApiError);
  await assert.rejects(follow(api, undefined, undefined, 'x'.repeat(501)), api.AgentApiError);
});

test('explica os erros HTTP de início sem expor mensagens internas', async () => {
  for (const status of [401, 404, 409, 422, 502, 503, 504]) {
    const api = client(async (url) => url.endsWith('/health') ? reply({ status: 'ok' })
      : ({ ok: false, status, json: async () => ({ detail: { message: 'private-traceback' } }) }));
    await assert.rejects(follow(api), (error) => error.status === status && !error.message.includes('private-traceback'));
  }
});

test('falha de rede ao iniciar não repete automaticamente o pedido', async () => {
  let calls = 0;
  const api = client(async (url) => {
    if (url.endsWith('/health')) return reply({ status: 'ok' });
    calls++;
    throw new TypeError('Failed to fetch');
  });
  await assert.rejects(follow(api), /pode ter chegado ao PC/);
  assert.equal(calls, 1);
});
