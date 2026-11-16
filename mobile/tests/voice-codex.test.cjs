const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const { observer, reply, progress } = require('./codex-harness.cjs');

function hook(name, imports) {
  const states = [], effects = [], timers = new Map();
  let identity = 0;
  const react = { useState: initial => { const id = states.length; states.push(typeof initial === 'function' ? initial() : initial); return [states[id], value => { states[id] = value; }]; },
    useRef: current => ({ current }), useCallback: fn => fn, useEffect: effect => effects.push(effect) };
  const context = { exports: {}, AbortController,
    setTimeout: (fn, ms) => { const id = ++identity; if (ms === 0) queueMicrotask(fn); else timers.set(id, fn); return id; },
    clearTimeout: id => timers.delete(id), require: id => id === 'react' ? react : id in imports ? imports[id] : (() => { throw new Error(id); })() };
  runInNewContext(ts.transpileModule(readFileSync(resolve(__dirname, '../src/hooks', name + '.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText, context);
  return { exports: context.exports, states, effects, timers };
}

test('voz transcreve para revisão; só Enviar cria Codex; resposta é entregue ao expo-speech', async () => {
  const requests = [], spoken = [], deleted = [];
  const client = observer(async (url, options) => {
    requests.push({ url, body: options.body });
    return reply(url.endsWith('/health') ? { status: 'ok' } : url.endsWith('/sessions') ? progress() : progress('completed'));
  });
  const native = { Platform: { OS: 'ios' }, AppState: { currentState: 'active', addEventListener: () => ({ remove() {} }) } };
  const audio = { setAudioModeAsync: async () => {}, setIsAudioActiveAsync: async () => {} };
  const speechHook = hook('use-agent-speech', { 'react-native': native, 'expo-audio': audio,
    'expo-speech': { stop: async () => {}, maxSpeechInputLength: 10000, speak: (value, options) => spoken.push({ value, options }) },
    '@/services/speech-text': client.load('speech-text') });
  const speech = speechHook.exports.useAgentSpeech();
  const recorder = { isRecording: false, uri: null, prepareToRecordAsync: async () => {},
    record() { this.isRecording = true; }, async stop() { this.isRecording = false; this.uri = 'file:///fixture.m4a'; } };
  let draft = '';
  const voiceHook = hook('use-voice-input', { 'react-native': native,
    'expo-audio': { ...audio, AudioModule: { requestRecordingPermissionsAsync: async () => ({ granted: true }) },
      RecordingPresets: { HIGH_QUALITY: {} }, useAudioRecorder: () => recorder, useAudioRecorderState: () => ({ durationMillis: 1000 }) },
    '@/services/agent-api': client.load('agent-api'),
    '@/services/speech-api': { transcribeAudio: async () => 'Leite revisto', deleteRecording: uri => deleted.push(uri) } });
  const voice = voiceHook.exports.useVoiceInput('http://pc', 't', value => { draft = value; }, speech.stop, 2000);
  await voice.start();
  await voice.finish();
  assert.equal(draft, 'Leite revisto');
  assert.equal(voiceHook.states[0], 'review');
  assert.equal(requests.filter(r => r.url.endsWith('/sessions')).length, 0);
  assert.ok(deleted.includes('file:///fixture.m4a'));
  // This explicit user action is the only transition into the Codex session.
  await client.client.start('http://pc', 't', draft);
  await client.client.refresh();
  assert.equal(JSON.parse(requests.find(r => r.url.endsWith('/sessions')).body).text, draft);
  await speech.read(client.client.state.answer);
  assert.equal(spoken.length, 1);
  assert.equal(spoken[0].options.language, 'pt-PT');
  assert.equal(spoken[0].value, 'Alteração verificada.');
  client.client.dispose();
});
