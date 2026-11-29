const { test } = require('node:test');
const assert = require('node:assert/strict');
const { harness, progress, reply } = require('./codex-harness.cjs');

const MODELS = [
  { id: 'codex', label: 'Codex', kind: 'codex' },
  { id: 'ollama:qwen3:8b', label: 'Qwen3 8B', kind: 'ollama' },
];

test('a lista de modelos vem do backend e é validada', async () => {
  const calls = [];
  const h = harness(async (url, options) => { calls.push({ url, ...options }); return reply(MODELS); });
  const api = h.load('agent-api');
  assert.deepEqual(await api.listModels('http://pc:8000', ' t '), MODELS);
  assert.equal(calls[0].url, 'http://pc:8000/agent/models');
  assert.equal(calls[0].headers.Authorization, 'Bearer t');
  await assert.rejects(api.listModels('http://pc:8000', ''), /token/);
  for (const invalid of [[], [{ id: 'x', label: 'X', kind: 'cloud' }], { models: MODELS }]) {
    const bad = harness(async () => reply(invalid)).load('agent-api');
    await assert.rejects(bad.listModels('http://pc:8000', 't'), /inesperada/);
  }
});

test('o modelo escolhido segue no pedido', async () => {
  const calls = [];
  const h = harness(async (url, options) => { calls.push({ url, ...options }); return reply(progress()); });
  await h.load('agent-api').createCodexSession('http://pc:8000', 't', 'Leite', undefined, 'ollama:qwen3:8b');
  assert.deepEqual(JSON.parse(calls[0].body), { text: 'Leite', model: 'ollama:qwen3:8b' });
});

test('modelo efetivo: guardado se existir, senão o primeiro; nunca troca em silêncio', () => {
  const choice = harness(async () => reply({})).load('model-choice');
  assert.equal(choice.effectiveModel(MODELS, null).id, 'codex');
  assert.equal(choice.effectiveModel(MODELS, 'ollama:qwen3:8b').id, 'ollama:qwen3:8b');
  assert.equal(choice.effectiveModel(MODELS, 'ollama:removido'), null);
  assert.equal(choice.effectiveModel(null, 'codex'), null);
});

test('a escolha é guardada localmente', async () => {
  for (const native of [false, true]) {
    const choice = harness(async () => reply({}), { native }).load('model-choice');
    assert.equal(choice.loadModelChoice(), null);
    await choice.saveModelChoice('ollama:qwen3:8b');
    assert.equal(choice.loadModelChoice(), 'ollama:qwen3:8b');
  }
});

test('o histórico guarda o modelo e aceita sessões antigas sem modelo', async () => {
  const history = harness(async () => reply({})).load('session-history');
  const session = { id: 'a', model: 'ollama:qwen3:8b', started_at: '2026-11-29T10:00:00Z', duration_ms: 1, status: 'completed',
    request: 'Leite', description: 'Feito.', products: [], cart: [], operations: [] };
  const { model, ...old } = session;
  await history.saveHistory([session, { ...old, id: 'b' }]);
  const loaded = history.loadHistory();
  assert.equal(loaded[0].model, 'ollama:qwen3:8b');
  assert.equal(loaded[1].model, undefined);
  assert.equal(history.readSession({ ...session, model: 42 }), undefined);
  assert.equal(history.modelName('codex'), 'Codex (harness externo)');
  assert.equal(history.modelName('ollama:gemma4:12b'), 'gemma4:12b (agente local)');
});
