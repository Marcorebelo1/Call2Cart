import type { CartApproval } from '@/services/agent-api';

export function approvalSeconds(approval: CartApproval, now = Date.now()) {
  return Math.max(0, Math.ceil((Date.parse(approval.expires_at) - now) / 1000));
}

export function approvalRows(approval: CartApproval): { label: string; value: string }[] {
  const p = approval.proposal;
  const operations = { add: 'Adicionar', remove: 'Remover', set_quantity: 'Alterar quantidade', clear: 'Esvaziar todo o carrinho' };
  const rows = [{ label: 'Loja', value: p.shop }, { label: 'Operação', value: operations[p.operation] }];
  if (p.product_name) rows.push({ label: 'Produto', value: p.product_name });
  if (p.quantity != null) rows.push({ label: p.operation === 'set_quantity' ? 'Quantidade final' : p.operation === 'remove' ? 'Unidades a retirar' : 'Unidades a acrescentar', value: String(p.quantity) });
  else if (p.operation === 'remove') rows.push({ label: 'Quantidade', value: 'Linha completa' });
  if (p.package) rows.push({ label: 'Embalagem', value: p.package });
  const price = (value: string | number) => String(value).replace('.', ',') + (p.currency ? ` ${p.currency}` : '');
  if (p.total_price != null) rows.push({ label: 'Preço total proposto', value: price(p.total_price) });
  if (p.unit_price != null) rows.push({ label: p.unit ? `Preço por ${p.unit}` : 'Preço por unidade de medida', value: price(p.unit_price) });
  if (p.substitution) rows.push({ label: 'Substituição proposta', value: p.substitution });
  return rows;
}
