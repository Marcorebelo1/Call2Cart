const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');

function compile(path) {
  return ts.transpileModule(readFileSync(resolve(__dirname, path), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
}

function client(fetch) {
  const api = { exports: {}, URL, AbortController, setTimeout, clearTimeout, require: name => {
    if (name === '@/services/session-history') return {};
    throw new Error(name);
  } };
  runInNewContext(compile('../src/services/agent-api.ts'), api);
  const deleted = [];
  class File {
    constructor(uri) { this.uri = uri; this.exists = true; this.size = 1024; }
    delete() { deleted.push(this.uri); }
  }
  const context = { exports: {}, require: name => {
    if (name === 'expo/fetch') return { fetch };
    if (name === 'expo-file-system') return { File };
    if (name === '@/services/agent-api') return api.exports;
    throw new Error(name);
  } };
  runInNewContext(compile('../src/services/speech-api.ts'), context);
  return { ...context.exports, deleted };
}

test('envia áudio binário com token e recebe só o rascunho sem chamar o agente', async () => {
  let calls = 0;
  const api = client(async (url, options) => {
    calls++;
    assert.equal(url, 'http://pc:8000/speech/transcribe/parakeet');
    assert.equal(options.body.uri, 'file:///recording.m4a');
    assert.equal(options.headers['Content-Type'], 'audio/mp4');
    assert.equal(options.headers.Authorization, 'Bearer local-test');
    return { ok: true, json: async () => ({ text: '  Procura leite.  ' }) };
  });
  assert.equal(await api.transcribeAudio('http://pc:8000', 'local-test', 'file:///recording.m4a', new AbortController().signal), 'Procura leite.');
  assert.equal(calls, 1);
});

test('explica erros de autenticação, modelo, áudio e concorrência sem expor detalhes internos', async () => {
  for (const status of [401, 404, 408, 409, 413, 415, 422, 502, 503, 504]) {
    const api = client(async () => ({ ok: false, status, json: async () => ({ detail: { message: 'private-traceback' } }) }));
    await assert.rejects(api.transcribeAudio('http://pc:8000', 'local-test', 'file:///recording.m4a', new AbortController().signal), error => {
      assert.ok(!error.message.includes('private-traceback'));
      return true;
    });
  }
});

test('transcrição vazia não substitui o pedido por um falso resultado', async () => {
  const api = client(async () => ({ ok: true, json: async () => ({ text: '' }) }));
  await assert.rejects(api.transcribeAudio('http://pc:8000', 'local-test', 'file:///recording.m4a', new AbortController().signal), /transcrição válida/);
});

test('interrupção não faz repetição automática e avisa sobre trabalho pendente no PC', async () => {
  const controller = new AbortController();
  controller.abort();
  let calls = 0;
  const api = client(async () => { calls++; throw new Error('aborted'); });
  await assert.rejects(api.transcribeAudio('http://pc:8000', 'local-test', 'file:///recording.m4a', controller.signal), /interrompida/);
  assert.equal(calls, 1);
});

test('apaga apenas o ficheiro temporário identificado', () => {
  const api = client(() => assert.fail());
  api.deleteRecording(null);
  api.deleteRecording('file:///recording.m4a');
  assert.deepEqual(api.deleted, ['file:///recording.m4a']);
});
