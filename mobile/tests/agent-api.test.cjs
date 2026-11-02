const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');

const source = ts.transpileModule(readFileSync(resolve(__dirname, '../src/services/agent-api.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

function client(fetch, timers = {}, health = async () => ({ ok: true, json: async () => ({ status: 'ok' }) })) {
  const context = { exports: {}, URL, AbortController, setTimeout, clearTimeout,
    fetch: (url, options) => url.endsWith('/health') ? health(url, options) : fetch(url, options), ...timers };
  runInNewContext(source, context);
  return context.exports;
}

test('envia o contrato real com token e preserva resposta e identificador', async () => {
  const api = client(async (url, options) => {
    assert.equal(url, 'http://192.168.1.10:8000/agent/query');
    assert.equal(options.headers.Authorization, 'Bearer local-test');
    assert.deepEqual(JSON.parse(options.body), { text: 'Procura leite.', mode: 'search' });
    assert.equal(options.redirect, 'error');
    return { ok: true, json: async () => ({ status: 'completed', answer: 'Produto observado.', run_id: 'run-123' }) };
  });
  const result = await api.queryAgent(' http://192.168.1.10:8000/ ', 'local-test', ' Procura leite. ');
  assert.equal(result.answer, 'Produto observado.');
  assert.equal(result.run_id, 'run-123');
});

test('backend indisponível termina em 5 segundos sem enviar o pedido ao agente', async () => {
  let expire;
  let delay;
  const api = client(() => assert.fail('Não deve enviar o pedido ao agente'), {
    setTimeout: (callback, milliseconds) => { expire = callback; delay = milliseconds; return 1; },
    clearTimeout: () => {},
  }, (url, options) => {
    assert.equal(url, 'http://pc:8000/health');
    assert.equal(options.headers, undefined, 'A verificação pública não envia o token');
    return new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(new Error('aborted'))));
  });
  const pending = api.queryAgent('http://pc:8000', 'local-test', 'Leite');
  const verdict = assert.rejects(pending, /backend não respondeu em 5 segundos/);
  expire();
  await verdict;
  assert.equal(delay, 5000);
});

test('recusa configuração e pedidos inválidos antes de enviar credenciais', async () => {
  const api = client(() => assert.fail('Não deve enviar HTTP'));
  for (const address of ['localhost:8000', 'ftp://pc', 'http://user:password@pc:8000', 'http://pc:8000/docs', 'http://pc:8000/?token=abc']) {
    await assert.rejects(api.queryAgent(address, 'local-test', 'Leite'), api.AgentApiError);
  }
  await assert.rejects(api.queryAgent('http://pc:8000', '', 'Leite'), api.AgentApiError);
  await assert.rejects(api.queryAgent('http://pc:8000', 'local-test', ' '), api.AgentApiError);
  await assert.rejects(api.queryAgent('http://pc:8000', 'local-test', 'x'.repeat(501)), api.AgentApiError);
});

test('explica os erros HTTP e conserva run_id sem expor mensagens internas', async () => {
  for (const status of [401, 404, 409, 422, 502, 503, 504]) {
    const api = client(async () => ({ ok: false, status, json: async () => ({ detail: { run_id: 'failed-run', message: 'private-traceback' } }) }));
    await assert.rejects(api.queryAgent('http://pc:8000', 'local-test', 'Leite'), error => {
      assert.equal(error.runId, 'failed-run');
      assert.ok(!error.message.includes('private-traceback'));
      return true;
    });
  }
});

test('não apresenta respostas inválidas como sucesso', async () => {
  for (const body of [null, {}, { status: 'completed', run_id: 'x', answer: '' }]) {
    const api = client(async () => ({ ok: true, json: async () => body }));
    await assert.rejects(api.queryAgent('http://pc:8000', 'local-test', 'Leite'), /resposta inesperada/);
  }
});

test('falha de rede permite nova tentativa explícita sem repetição automática', async () => {
  let calls = 0;
  const api = client(async () => {
    if (++calls === 1) throw new TypeError('Failed to fetch');
    return { ok: true, json: async () => ({ status: 'completed', run_id: 'recovered', answer: 'Resposta.' }) };
  });
  await assert.rejects(api.queryAgent('http://pc:8000', 'local-test', 'Leite'), /pode ter chegado ao PC/);
  assert.equal(calls, 1);
  assert.equal((await api.queryAgent('http://pc:8000', 'local-test', 'Leite')).run_id, 'recovered');
});

test('limita a espera e explica que timeout HTTP não cancela o agente', async () => {
  const api = client(async (_url, { signal }) => {
    assert.equal(signal.aborted, true);
    throw new Error('aborted');
  }, { setTimeout: callback => { callback(); return 1; }, clearTimeout: () => {} });
  await assert.rejects(api.queryAgent('http://pc:8000', 'local-test', 'Leite'), /pode continuar no PC/);
});
