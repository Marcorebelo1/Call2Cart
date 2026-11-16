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
  const verdict = assert.rejects(api.checkBackend('http://pc:8000'), /backend não respondeu em 5 segundos/);
  expire();
  await verdict;
  assert.equal(delay, 5000);
});

test('recusa configuração e pedidos inválidos antes de enviar credenciais', async () => {
  const api = client(() => assert.fail('Não deve enviar HTTP'));
  for (const address of ['localhost:8000', 'ftp://pc', 'http://user:password@pc', 'http://pc:8000/docs']) {
    await assert.rejects(api.createCodexSession(address, 'local-test', 'Leite'), api.AgentApiError);
  }
  await assert.rejects(api.createCodexSession('http://pc:8000', '', 'Leite'), api.AgentApiError);
  await assert.rejects(api.createCodexSession('http://pc:8000', 'local-test', ' '), api.AgentApiError);
  await assert.rejects(api.createCodexSession('http://pc:8000', 'local-test', 'x'.repeat(2001)), api.AgentApiError);
});

test('explica os erros HTTP de início sem expor mensagens internas', async () => {
  for (const status of [401, 404, 409, 422, 502, 503, 504]) {
    const api = client(async () => ({ ok: false, status, json: async () => ({ detail: { message: 'private-traceback' } }) }));
    await assert.rejects(api.createCodexSession('http://pc:8000', 'local-test', 'Leite'), (error) => error.status === status && !error.message.includes('private-traceback'));
  }
});

test('falha de rede ao iniciar não repete automaticamente o pedido', async () => {
  let calls = 0;
  const api = client(async (url) => {
    calls++;
    throw new TypeError('Failed to fetch');
  });
  await assert.rejects(api.createCodexSession('http://pc:8000', 'local-test', 'Leite'), /pode ter chegado ao PC/);
  assert.equal(calls, 1);
});
