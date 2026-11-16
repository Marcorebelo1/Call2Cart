const { test } = require('node:test');
const assert = require('node:assert/strict');
const { harness, progress, approval, reply, deferred, tick, observer } = require('./codex-harness.cjs');

test('Codex usa o contrato atual sem mode e valida até 2000 caracteres', async () => {
  const calls = [];
  const h = harness(async (url, options) => { calls.push({ url, ...options }); return reply(progress()); });
  const api = h.load('agent-api');
  await api.createCodexSession('http://pc:8000/', ' test-token ', ' Leite ');
  assert.equal(calls[0].url, 'http://pc:8000/agent/codex/sessions');
  assert.deepEqual(JSON.parse(calls[0].body), { text: 'Leite' });
  assert.equal(calls[0].headers.Authorization, 'Bearer test-token');
  await api.createCodexSession('http://pc:8000', 't', 'x'.repeat(2000));
  await assert.rejects(api.createCodexSession('http://pc:8000', 't', 'x'.repeat(2001)), /2000/);
  await assert.rejects(api.createCodexSession('http://pc:8000', '', 'x'), /token/);
  assert.equal(calls.length, 2);
});

test('erros HTTP preservam status mas não mostram o corpo interno', async () => {
  for (const status of [401, 404, 409, 422, 502, 503, 504]) {
    const h = harness(async () => reply({ detail: 'SECRET_TRACE' }, status));
    await assert.rejects(h.load('agent-api').createCodexSession('http://pc', 't', 'x'), e => e.status === status && !e.message.includes('SECRET_TRACE'));
  }
});

test('recusa estados, propostas ou identificadores inesperados', () => {
  const api = harness().load('agent-api');
  for (const value of [progress('unknown'), { ...progress(), id: 'other' }, progress('waiting_approval'),
    progress('waiting_approval', approval('x', { proposal: { shop: 'x', operation: 'add' } })),
    { ...progress('completed'), session: null }]) {
    assert.throws(() => api.readCodexProgress(value, 'session-1'), /inesperado/);
  }
});

test('aprovar não significa conclusão; o resultado só chega depois do GET final e uma vez', async () => {
  const pending = approval();
  let final = false;
  const calls = [];
  const h = observer(async (url, options) => {
    calls.push({ url, body: options.body });
    if (url.endsWith('/sessions')) return reply(progress('waiting_approval', pending));
    if (url.endsWith('/decision')) return reply(progress());
    return reply(progress(final ? 'completed' : 'running'));
  });
  await h.client.start('http://pc', 't', 'Leite');
  assert.equal(h.client.state.pendingApproval.id, pending.id);
  assert.equal(calls.length, 1);
  await h.client.decide(pending.id, true);
  assert.equal(h.client.state.status, 'processing');
  assert.match(h.client.state.notice, /verificação/);
  assert.deepEqual(JSON.parse(calls[1].body), { approved: true });
  assert.equal(h.results.length, 0);
  final = true;
  await h.client.refresh();
  await h.client.refresh();
  assert.equal(h.client.state.status, 'completed');
  assert.equal(h.results.length, 1);
  assert.equal(h.active.at(-1), null);
  h.client.dispose();
});

test('rejeitar mantém a tarefa e substitui a proposta antiga pela seguinte', async () => {
  const first = approval(), second = approval('second', { proposal: { shop: 'Teste', operation: 'remove', product_name: 'Arroz' } });
  let posts = 0;
  const h = observer(async (url, options) => {
    if (url.endsWith('/sessions')) return reply(progress('waiting_approval', first));
    if (url.endsWith('/decision')) { posts++; assert.equal(JSON.parse(options.body).approved, false); return reply(progress()); }
    return reply(progress('waiting_approval', second));
  });
  await h.client.start('http://pc', 't', 'Leite');
  await h.client.decide(first.id, false);
  await h.client.refresh();
  await h.client.decide(first.id, true);
  assert.equal(posts, 1);
  assert.equal(h.client.state.pendingApproval.id, second.id);
  assert.equal(h.client.state.decisionBlocked, false);
  h.client.dispose();
});

test('duplo toque envia uma única decisão e apresenta busy', async () => {
  const wait = deferred(), pending = approval();
  let posts = 0;
  const h = observer(async url => {
    if (url.endsWith('/sessions')) return reply(progress('waiting_approval', pending));
    posts++; return wait.promise;
  });
  await h.client.start('http://pc', 't', 'Leite');
  const sending = h.client.decide(pending.id, true);
  await h.client.decide(pending.id, false);
  assert.equal(posts, 1);
  assert.equal(h.client.state.decisionSending, true);
  wait.resolve(reply(progress()));
  await sending;
  h.client.dispose();
});

test('409 e falha de rede na decisão levam a consultar, sem repetir POST', async () => {
  for (const conflict of [true, false]) {
    const pending = approval();
    let posts = 0;
    const h = observer(async url => {
      if (url.endsWith('/sessions')) return reply(progress('waiting_approval', pending));
      if (url.endsWith('/decision')) { posts++; if (conflict) return reply({}, 409); throw new TypeError('network'); }
      return reply(progress('running', null, [{ ...pending, status: 'expired' }]));
    });
    await h.client.start('http://pc', 't', 'Leite');
    await h.client.decide(pending.id, true);
    await h.client.decide(pending.id, true);
    assert.equal(posts, 1);
    await h.client.refresh();
    assert.equal(h.client.state.pendingApproval, null);
    assert.match(h.client.state.notice, /expirou/);
    h.client.dispose();
  }
});

test('proposta expirada localmente não envia decisão e o painel bloqueia os dois botões', async () => {
  const expired = approval('old', { expires_at: '2020-01-01T00:00:00Z' });
  const h = observer(async url => { assert.ok(url.endsWith('/sessions')); return reply(progress('waiting_approval', expired)); });
  await h.client.start('http://pc', 't', 'Leite');
  await h.client.decide(expired.id, true);
  const component = h.load('components/cart-approval').CartApprovalPanel({ approval: expired,
    blocked: false, busy: false, cancelBusy: false, onDecide: async () => assert.fail('expired'), onCancel: async () => {}, onRefresh: async () => {} });
  const visit = node => !node || typeof node !== 'object' ? [] : [node, ...[node.props?.children].flat(Infinity).flatMap(visit)];
  const buttons = visit(component).filter(node => node.type === 'Pressable' && /alteração/.test(node.props.accessibilityLabel));
  assert.equal(buttons.length, 2);
  assert.ok(buttons.every(node => node.props.disabled));
  h.client.dispose();
});

test('falha de rede de GET mantém a sessão e recupera sem a recriar', async () => {
  let offline = true, creates = 0;
  const h = observer(async url => {
    if (url.endsWith('/sessions')) { creates++; return reply(progress()); }
    if (offline) throw new TypeError('offline');
    return reply(progress('completed'));
  });
  await h.client.start('http://pc', 't', 'Leite');
  await h.client.refresh();
  assert.equal(h.client.state.status, 'processing');
  assert.equal(h.client.state.reconnecting, true);
  offline = false;
  await h.client.refresh();
  assert.equal(h.client.state.status, 'completed');
  assert.equal(creates, 1);
  h.client.dispose();
});

test('timeout de comunicação não termina a execução nem reenvia o pedido', async () => {
  const h = observer(async (url, options) => {
    if (url.endsWith('/sessions')) return reply(progress());
    return new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(new Error('timeout'))));
  });
  await h.client.start('http://pc', 't', 'Leite');
  const polling = h.client.refresh();
  const timeout = [...h.timers.values()].find(timer => timer.ms === 5000);
  assert.ok(timeout);
  timeout.callback();
  await polling;
  assert.equal(h.client.state.status, 'processing');
  assert.equal(h.client.state.reconnecting, true);
  assert.equal(h.active.filter(Boolean).length, 1);
  h.client.dispose();
});

test('GET antigo não reabre uma aprovação depois de a decisão ter sido enviada', async () => {
  const pending = approval(), delayed = deferred();
  const h = observer(async url => {
    if (url.endsWith('/sessions')) return reply(progress('waiting_approval', pending));
    if (url.endsWith('/decision')) return reply(progress());
    return delayed.promise;
  });
  await h.client.start('http://pc', 't', 'Leite');
  const polling = h.client.refresh();
  await h.client.decide(pending.id, true);
  delayed.resolve(reply(progress('waiting_approval', pending)));
  await polling;
  assert.equal(h.client.state.pendingApproval, null);
  h.client.dispose();
});

test('polling não sobrepõe GET e background/desmontagem abortam o observador', async () => {
  let gets = 0, aborted = false;
  const h = observer(async (url, options) => {
    if (url.endsWith('/sessions')) return reply(progress());
    gets++;
    return new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => { aborted = true; reject(new Error('abort')); }));
  });
  await h.client.start('http://pc', 't', 'Leite');
  const polling = h.client.refresh();
  await h.client.refresh();
  assert.equal(gets, 1);
  h.client.configure('t', false);
  await polling;
  await h.client.refresh();
  assert.equal(aborted, true);
  assert.equal(gets, 1);
  assert.equal(h.results.length, 0);
  h.client.dispose();
  assert.equal(h.timers.size, 0);
});

test('retoma o ID guardado só por GET depois de reintroduzir token', async () => {
  const h = observer(async (url, options) => { assert.equal(options.method, 'GET'); return reply(progress('waiting_approval', approval())); },
    { id: 'session-1', address: 'http://pc', request: 'Leite' });
  h.client.configure('', false);
  h.client.configure('', true);
  assert.match(h.client.state.notice, /token/);
  h.client.configure('new-token', true);
  await h.client.refresh();
  assert.equal(h.client.state.pendingApproval.id, 'approval-1');
  h.client.dispose();
});

test('cancelar durante criação aguarda ID e só termina quando o PC confirmar', async () => {
  const created = deferred();
  let cancels = 0, final = false;
  const h = observer(async url => {
    if (url.endsWith('/sessions')) return created.promise;
    if (url.endsWith('/cancel')) { cancels++; return reply(progress('cancelling')); }
    return reply(progress(final ? 'cancelled' : 'cancelling'));
  });
  const start = h.client.start('http://pc', 't', 'Leite');
  await h.client.cancel();
  assert.equal(h.client.state.status, 'processing');
  created.resolve(reply(progress()));
  await start;
  assert.equal(cancels, 1);
  assert.equal(h.client.state.status, 'processing');
  final = true;
  await h.client.refresh();
  assert.equal(h.client.state.status, 'cancelled');
  h.client.dispose();
});

test('cancelar na aprovação impede nova decisão e não inventa estado terminal', async () => {
  const pending = approval();
  let cancel = false;
  const h = observer(async url => {
    if (url.endsWith('/sessions')) return reply(progress('waiting_approval', pending));
    if (url.endsWith('/cancel')) { cancel = true; return reply(progress('cancelling')); }
    assert.fail('Não deve enviar aprovação depois do cancelamento');
  });
  await h.client.start('http://pc', 't', 'Leite');
  await h.client.cancel();
  await h.client.decide(pending.id, true);
  assert.equal(cancel, true);
  assert.equal(h.client.state.status, 'processing');
  assert.equal(h.client.state.decisionBlocked, true);
  h.client.dispose();
});

test('sessão 404 informa resultado desconhecido e não inventa histórico final', async () => {
  const h = observer(async url => url.endsWith('/sessions') ? reply(progress()) : reply({}, 404));
  await h.client.start('http://pc', 't', 'Leite');
  await h.client.refresh();
  assert.equal(h.client.state.status, 'error');
  assert.match(h.client.state.message, /desconhecido/);
  assert.equal(h.results.length, 0);
  h.client.dispose();
});

test('histórico JSON anterior é preservado; ficheiros guardam só campos públicos', async () => {
  for (const native of [false, true]) {
    const h = harness(undefined, { native });
    const store = h.load('session-history');
    const old = { ...progress('completed').session, id: 'old' };
    await store.saveHistory([old]);
    const loaded = store.loadHistory();
    assert.equal(loaded[0].id, 'old');
    await store.saveHistory([{ ...progress('completed').session, token: 'SECRET', operations: [{ elapsed_ms: 1, description: 'Aberta', snapshot: 'PRIVATE' }] }, ...loaded]);
    await store.saveActiveSession({ id: 'session-1', address: 'http://pc', request: 'Leite', token: 'SECRET', snapshot: 'PRIVATE' });
    assert.equal(store.loadHistory().length, 2);
    assert.equal(store.loadActiveSession().id, 'session-1');
    assert.doesNotMatch([...h.storage.values(), ...h.files.values()].join(''), /SECRET|PRIVATE/);
    await store.saveActiveSession(null);
    assert.equal(store.loadActiveSession(), null);
  }
});

test('painel distingue operações e não inventa preços ou quantidade para clear', () => {
  const view = harness().load('approval-view');
  const p = approval();
  assert.ok(view.approvalRows(p).some(row => row.value === '1,00 EUR'));
  assert.equal(view.approvalRows(p).filter(row => row.label.includes('Preço')).length, 1);
  const clear = approval('clear', { proposal: { shop: 'Teste', operation: 'clear' } });
  assert.equal(view.approvalRows(clear).length, 2);
  const qty = approval('qty', { proposal: { shop: 'Teste', operation: 'set_quantity', product_name: 'Arroz', quantity: 3, substitution: 'Alternativa escolhida' } });
  assert.ok(view.approvalRows(qty).some(row => row.label === 'Quantidade final' && row.value === '3'));
  assert.ok(view.approvalRows(qty).some(row => row.label === 'Substituição proposta'));
});
