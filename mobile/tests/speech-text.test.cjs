const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { runInNewContext } = require('node:vm');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');

const context = { exports: {} };
runInNewContext(ts.transpileModule(readFileSync(resolve(__dirname, '../src/services/speech-text.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, context);
const { speechText } = context.exports;

test('lê nomes, quantidades e preços sem pronunciar Markdown ou URLs', () => {
  const answer = '### Opção 1\n- **Nome:** Leite meio-gordo\n- **Quantidade:** 6 x 1 lt\n- **Preço:** 5,34 €\n- **Link:** [Ver produto](https://www.continente.pt/produto/leite-123.html)';
  assert.equal(speechText(answer), 'Opção 1\nNome: Leite meio-gordo\nQuantidade: 6 x 1 lt\nPreço: 5,34 €\nLink: Ver produto');
  assert.ok(answer.includes('https://'), 'A transformação não modifica a resposta original');
});

test('preserva frases e preços observados, incluindo texto português', () => {
  const answer = 'Não encontrei o produto. A outra opção custa 1,29 €/litro.';
  assert.equal(speechText(answer), answer);
});

test('omite URLs isolados e trata respostas vazias', () => {
  assert.equal(speechText('Consulta https://www.continente.pt/produto/exemplo\nObrigado.'), 'Consulta \nObrigado.');
  assert.equal(speechText('   '), '');
});
