const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');

const source = ts.transpileModule(readFileSync(resolve(__dirname, '../src/hooks/use-voice-input.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

function voiceHarness({ granted = true, hangingStep, preparationError } = {}) {
  const states = [], effects = [], modes = [], drafts = [], deleted = [];
  const timers = new Map();
  let timerId = 0;
  const never = () => new Promise(() => {});
  const recorder = { isRecording: false, uri: null,
    prepareToRecordAsync: () => preparationError ? Promise.reject(preparationError) : hangingStep === 'recorder' ? never() : Promise.resolve(),
    record(options) { assert.equal(options.forDuration, 30); this.isRecording = true; },
    async stop() { this.isRecording = false; },
  };
  const context = { exports: {}, setTimeout: (callback, milliseconds) => {
    const id = ++timerId;
    if (milliseconds === 0) queueMicrotask(callback);
    else timers.set(id, { callback, milliseconds });
    return id;
  }, clearTimeout: id => timers.delete(id), AbortController,
    require: name => {
      if (name === 'react') return {
        useState(initial) { const index = states.length; states.push(initial); return [initial, value => { states[index] = value; }]; },
        useRef: current => ({ current }), useCallback: callback => callback,
        useEffect: effect => { effects.push(effect); },
      };
      if (name === 'react-native') return { Platform: { OS: 'ios' }, AppState: { currentState: 'active', addEventListener: () => ({ remove() {} }) } };
      if (name === 'expo-audio') return {
        RecordingPresets: { HIGH_QUALITY: {} },
        useAudioRecorder: () => recorder, useAudioRecorderState: () => ({ durationMillis: 0 }),
        AudioModule: { requestRecordingPermissionsAsync: () => hangingStep === 'permission' ? never() : Promise.resolve({ granted }) },
        async setAudioModeAsync(mode) {
          modes.push(mode);
          if (mode.allowsRecording && hangingStep === 'mode') return never();
          // Restrição real de expo-audio/ios/AudioUtils.swift; o default é false.
          if (mode.allowsRecording && !mode.playsInSilentMode) {
            throw new Error('playsInSilentMode == false and allowsRecording == true cannot be set on iOS');
          }
        },
      };
      if (name === '@/services/agent-api') return { AgentApiError: class extends Error {}, backendAddress: address => address, checkBackend: async () => {} };
      if (name === '@/services/speech-api') return {
        deleteRecording: uri => deleted.push(uri), transcribeAudio: async () => assert.fail('Não deve transcrever ao iniciar o microfone'),
      };
      throw new Error(name);
    },
  };
  runInNewContext(source, context);
  const voice = context.exports.useVoiceInput('http://pc:8000', 'local-test', text => drafts.push(text), () => hangingStep === 'tts' ? never() : Promise.resolve());
  const cleanups = effects.map(effect => effect());
  return { voice, recorder, modes, states, drafts, deleted, timers, dispose: () => cleanups.forEach(cleanup => cleanup?.()) };
}

test('Falar inicia o microfone com a configuração exigida pelo iOS, sem enviar o pedido', async () => {
  const harness = voiceHarness();
  try {
    await harness.voice.start();
    assert.equal(harness.recorder.isRecording, true, harness.states[1]);
    assert.equal(harness.states[0], 'recording');
    assert.equal(harness.modes[0].playsInSilentMode, true);
    assert.equal(harness.drafts.length, 0);
    await harness.voice.cancel();
    assert.equal(harness.recorder.isRecording, false);
    assert.equal(harness.states[0], 'idle');
  } finally { harness.dispose(); }
});

for (const [step, label] of [['tts', /parar a leitura/i], ['permission', /permissão/i], ['mode', /ativar o áudio/i], ['recorder', /preparar o gravador/i]]) {
  test(`preparação bloqueada em ${step} identifica a etapa e termina com erro limitado`, async () => {
    const harness = voiceHarness({ hangingStep: step });
    try {
      const pending = harness.voice.start();
      await new Promise(resolve => setImmediate(resolve));
      assert.match(harness.states[1], label);
      const deadline = [...harness.timers.values()].find(timer => timer.milliseconds > 0);
      assert.ok(deadline, 'A operação nativa deve ter um timeout');
      deadline.callback();
      await pending;
      assert.equal(harness.states[0], 'error');
      assert.match(harness.states[1], label);
      assert.match(harness.states[1], /Recarrega/);
      assert.equal(harness.recorder.isRecording, false);
      assert.equal(harness.drafts.length, 0);
    } finally { harness.dispose(); }
  });
}

test('permissão recusada mantém a alternativa textual e não inicia a gravação', async () => {
  const harness = voiceHarness({ granted: false });
  try {
    await harness.voice.start();
    assert.equal(harness.recorder.isRecording, false);
    assert.equal(harness.states[0], 'error');
    assert.match(harness.states[1], /Microfone sem permissão/);
    assert.equal(harness.drafts.length, 0);
  } finally { harness.dispose(); }
});

test('falha na preparação conserva a mensagem nativa do iOS e o pedido anterior', async () => {
  const harness = voiceHarness({ preparationError: new Error('Failed to prepare recorder: OSStatus -50') });
  try {
    await harness.voice.start();
    assert.equal(harness.states[0], 'error');
    assert.match(harness.states[1], /A preparar o gravador/);
    assert.match(harness.states[1], /OSStatus -50/);
    assert.equal(harness.recorder.isRecording, false);
    assert.equal(harness.drafts.length, 0);
  } finally { harness.dispose(); }
});
