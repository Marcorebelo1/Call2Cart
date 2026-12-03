const { test } = require('node:test');
const assert = require('node:assert/strict');
const { harness, reply } = require('./codex-harness.cjs');

const PROGRESS = { id: 'login-1', state: 'running', waiting: null, reason: '', activity: 'browser_navigate', steps: 1, result: null };

test('o login só aceita HTTPS e sugere o IP do backend com a porta 8443', () => {
  const api = harness(async () => reply(PROGRESS)).load('login-api');
  assert.equal(api.defaultLoginAddress('http://192.168.68.104:8000'), 'https://192.168.68.104:8443');
  assert.equal(api.defaultLoginAddress('não é um url'), '');
  assert.equal(api.loginAddress('https://pc:8443/'), 'https://pc:8443');
  assert.throws(() => api.loginAddress('http://pc:8443'), /HTTPS/);
  assert.throws(() => api.storeAddress('http://loja.pt'), /https/);
});

test('o pedido de login leva as credenciais só no corpo, com o token', async () => {
  const calls = [];
  const api = harness(async (url, options) => { calls.push({ url, ...options }); return reply(PROGRESS); }).load('login-api');
  const result = await api.startLogin('https://pc:8443', ' t ', {
    storeUrl: 'https://www.loja.pt/', identifier: ' ana@example.test ', password: 'segredo' });
  assert.equal(result.id, 'login-1');
  assert.equal(calls[0].url, 'https://pc:8443/login/sessions');
  assert.equal(calls[0].headers.Authorization, 'Bearer t');
  assert.deepEqual(JSON.parse(calls[0].body),
    { store_url: 'https://www.loja.pt/', identifier: 'ana@example.test', password: 'segredo' });
  assert.ok(!calls[0].url.includes('segredo'));
});

test('erros do serviço mostram a mensagem do PC e respostas inválidas são recusadas', async () => {
  const busy = harness(async () => reply({ detail: { code: 'login_busy', message: 'Já está um login a decorrer.' } }, 409))
    .load('login-api');
  await assert.rejects(busy.getLogin('https://pc:8443', 't', 'login-1'), /Já está um login/);
  const odd = harness(async () => reply({ id: 'x' })).load('login-api');
  await assert.rejects(odd.getLogin('https://pc:8443', 't', 'x'), /inesperada/);
  const down = harness(async () => { throw new TypeError('network'); }).load('login-api');
  await assert.rejects(down.getLogin('https://pc:8443', 't', 'x'), /certificado/);
  await assert.rejects(down.getLogin('https://pc:8443', '', 'x'), /token/);
});
