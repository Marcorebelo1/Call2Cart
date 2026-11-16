const { test } = require('node:test');
const assert = require('node:assert/strict');
const { harness, progress } = require('./codex-harness.cjs');

const productUrl = 'https://www.continente.pt/produto/leite-observado.html';
const changes = () => [
  { approval_id: 'a', operation: 'add', name: 'Leite', quantity: 2, quantity_after: 3, url: productUrl },
  { approval_id: 'b', operation: 'remove', name: 'Arroz', quantity: null, quantity_after: 0, url: 'https://shop.example/product/b' },
  { approval_id: 'c', operation: 'set_quantity', name: 'Massa', quantity: 4, quantity_after: 4, url: null },
  { approval_id: 'd', operation: 'clear', name: null, quantity: null, quantity_after: 0, url: null },
];
const summary = () => ({ ...progress('completed').session,
  products: [{ name: 'Leite', url: productUrl }, { name: 'Arroz', url: 'https://shop.example/product/b' }],
  cart_changes: changes() });

test('aceita links públicos observados sem restringir a lista ao Continente', () => {
  const store = harness().load('session-history');
  assert.ok(store.readSession(summary()));
  assert.ok(store.isProductUrl('http://127.0.0.1:12345/product/a'));
  assert.ok(store.isProductUrl(productUrl));
  for (const url of ['javascript:alert(1)', 'file:///private', 'https://user:password@shop.example/p',
    'https://shop.example/p?access_token=secret', 'https://shop.example/p?session_id=private']) {
    assert.equal(store.isProductUrl(url), false);
    assert.equal(store.readSession({ ...summary(), products: [{ name: 'Inválido', url }] }), undefined);
    assert.equal(store.readSession({ ...summary(), cart_changes: [{ ...changes()[0], url }] }), undefined);
  }
});

test('guarda e volta a abrir produtos e alterações, preservando sessões antigas', async () => {
  for (const native of [false, true]) {
    const h = harness(undefined, { native });
    const store = h.load('session-history');
    const old = { ...progress('completed').session, id: 'old' };
    await store.saveHistory([old]);
    await store.saveHistory([summary(), ...store.loadHistory()]);
    const loaded = store.loadHistory();
    assert.equal(loaded.length, 2);
    assert.equal(loaded[1].id, 'old');
    assert.equal(loaded[1].cart_changes, undefined);
    assert.equal(loaded[0].products[0].url, productUrl);
    assert.equal(loaded[0].cart_changes.length, 4);
    assert.equal(loaded[0].cart_changes[0].quantity_after, 3);
  }
});

test('cart_changes não permite esvaziar/remover declarando quantidades incompatíveis', () => {
  const store = harness().load('session-history');
  for (const change of [
    { ...changes()[0], quantity: null }, { ...changes()[1], quantity_after: 1 },
    { ...changes()[2], quantity_after: 2 }, { ...changes()[3], quantity_after: 1 },
  ]) assert.equal(store.readSession({ ...summary(), cart_changes: [change] }), undefined);
});

test('API aceita o resumo estruturado e a gravação exclui dados internos adicionais', async () => {
  const h = harness();
  const store = h.load('session-history');
  const state = { ...progress('completed'), session: summary() };
  assert.equal(h.load('agent-api').readCodexProgress(state).session.cart_changes.length, 4);
  await store.saveHistory([{ ...summary(), cart_changes: changes().map(change => ({ ...change, token: 'SECRET', snapshot: 'PRIVATE' })) }]);
  assert.doesNotMatch([...h.storage.values()].join(''), /SECRET|PRIVATE/);
});

test('Resumo e detalhe de Histórico apresentam links e os quatro tipos de alteração', () => {
  const h = harness();
  const component = h.load('components/session-details').SessionDetails({ session: summary() });
  const visit = node => !node || typeof node !== 'object' ? [] : [node, ...[node.props?.children].flat(Infinity).flatMap(visit)];
  const nodes = visit(component);
  const links = nodes.filter(node => node.type === 'ExternalLink');
  assert.equal(links.length, 4);
  assert.ok(links.some(link => link.props.href === productUrl));
  const text = nodes.filter(node => node.type === 'Text').map(node => [node.props.children].flat(Infinity).join('')).join('\n');
  assert.match(text, /Adicionado: Leite · \+2 un./);
  assert.match(text, /Removido: Arroz · linha completa/);
  assert.match(text, /Quantidade alterada: Massa · total: 4 un./);
  assert.match(text, /Carrinho esvaziado/);
});
