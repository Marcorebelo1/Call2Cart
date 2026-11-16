const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const ts = require('typescript');

function harness(fetch, { native = false, realTimers = false } = {}) {
  const modules = {}, storage = new Map(), timers = new Map(), files = new Map();
  let nextTimer = 0;
  const react = {
    useState: initial => [typeof initial === 'function' ? initial() : initial, () => {}],
    useRef: current => ({ current }), useEffect: () => {},
  };
  const jsx = (type, props) => ({ type, props });
  class File {
    constructor(...parts) { this.path = parts.join('/'); }
    get exists() { return files.has(this.path); }
    textSync() { return files.get(this.path); }
    create() { files.set(this.path, ''); }
    write(data) { files.set(this.path, data); }
    async move(other) { files.set(other.path, files.get(this.path)); files.delete(this.path); }
    delete() { files.delete(this.path); }
  }
  function load(name) {
    if (modules[name]) return modules[name];
    const path = name.startsWith('components/') ? name + '.tsx' : 'services/' + name + '.ts';
    const exports = modules[name] = {};
    const context = { exports, URL, Date, AbortController, fetch,
      setTimeout: realTimers ? setTimeout : (callback, ms) => { const id = ++nextTimer; timers.set(id, { callback, ms }); return id; },
      clearTimeout: realTimers ? clearTimeout : id => timers.delete(id), setInterval, clearInterval,
      localStorage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key) },
      require: id => {
        if (id.startsWith('@/services/')) return load(id.slice('@/services/'.length));
        if (id === 'expo-file-system') return { File, Paths: { document: 'document' } };
        if (id === 'react-native') return { Platform: { OS: native ? 'ios' : 'web' }, StyleSheet: { create: value => value },
          useColorScheme: () => 'light', Pressable: 'Pressable', View: 'View', ActivityIndicator: 'ActivityIndicator' };
        if (id === 'react') return react;
        if (id === 'react/jsx-runtime') return { jsx, jsxs: jsx };
        if (id === '@/constants/home-theme') return { HomeColors: { light: { text: 'black', secondary: 'gray', focus: 'green', background: 'white' } } };
        if (id === '@/components/external-link') return { ExternalLink: 'ExternalLink' };
        if (id.startsWith('@/components/')) return id.includes('themed-text') ? { ThemedText: 'Text' } : { FrostedSurface: 'Surface' };
        throw new Error(id);
      },
    };
    const source = ts.transpileModule(readFileSync(resolve(__dirname, '../src', path), 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
    }).outputText;
    runInNewContext(source, context);
    return exports;
  }
  return { load, storage, files, timers };
}

const progress = (status = 'running', pending = null, approvals = []) => ({ id: 'session-1', status,
  operations: [{ id: 'operation-1', elapsed_ms: 3, description: 'A consultar a página.', status: 'running' }],
  session: ['completed', 'error', 'cancelled'].includes(status) ? {
    id: 'session-1', started_at: '2026-11-16T12:00:00Z', duration_ms: 100, status,
    request: 'Leite', description: status === 'completed' ? 'Alteração verificada.' : 'Pedido interrompido.',
    products: [], cart: [], operations: [] } : null,
  pending_approval: pending, approvals, run_id: 'codex-session-1' });

const approval = (id = 'approval-1', overrides = {}) => ({ id, status: 'pending',
  created_at: new Date().toISOString(), expires_at: new Date(Date.now() + 300000).toISOString(),
  proposal: { shop: 'Loja de teste', operation: 'add', product_name: 'Leite Demo A', quantity: 1,
    package: '1 L', total_price: '1.00', unit_price: null, currency: 'EUR' }, ...overrides });
const reply = (body, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => body });
const deferred = () => { let resolve, reject; const promise = new Promise((yes, no) => { resolve = yes; reject = no; }); return { promise, resolve, reject }; };
const tick = () => new Promise(resolve => setImmediate(resolve));

function observer(fetch, seed = null) {
  const h = harness(fetch), states = [], active = [], results = [];
  const { CodexSession } = h.load('codex-session');
  const client = new CodexSession({ onChange: state => states.push(state),
    onActive: async value => { active.push(value && { ...value }); await h.load('session-history').saveActiveSession(value); },
    onResult: async session => { results.push(session); return true; } }, seed);
  client.configure('test-token', true);
  return { ...h, client, states, active, results };
}

module.exports = { harness, progress, approval, reply, deferred, tick, observer };
