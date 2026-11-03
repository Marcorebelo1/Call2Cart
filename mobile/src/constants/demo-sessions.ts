export type DemoSession = {
  id: string; title: string; date: string; duration: string;
  status: 'Concluída' | 'Cancelada' | 'Interrompida';
  request: string; products: string[];
  cart: { name: string; quantity: number }[];
  operations: { time: string; description: string }[];
  note: string;
};

// Fictitious fixtures for validating the mobile flow.
export const demoSessions: DemoSession[] = [
  {
    id: 'demo-leite', title: 'Leite para a semana', date: '2026-10-29T10:42:00Z', duration: '2 min 18 s', status: 'Concluída',
    request: 'Procura leite meio-gordo no Continente e adiciona dois pacotes ao carrinho.',
    products: ['Leite meio-gordo · 1 L · 0,99 €', 'Leite meio-gordo sem lactose · 1 L · 1,29 €'],
    cart: [{ name: 'Leite meio-gordo · 1 L · 0,99 €', quantity: 2 }],
    operations: [
      { time: '00:08', description: 'Pesquisou leite meio-gordo no Continente.' },
      { time: '00:35', description: 'Consultou duas opções de produto.' },
      { time: '01:12', description: 'Pediu confirmação para adicionar duas unidades.' },
      { time: '01:40', description: 'Recebeu a confirmação do utilizador.' },
      { time: '02:05', description: 'Adicionou os artigos e verificou o carrinho.' },
    ], note: 'Pedido concluído neste exemplo. Não foi efetuada nenhuma compra.',
  },
  {
    id: 'demo-cafe', title: 'Comparar cafés', date: '2026-10-29T09:15:00Z', duration: '1 min 46 s', status: 'Cancelada',
    request: 'Compara duas opções de café moído e ajuda-me a escolher.',
    products: ['Café moído suave · 250 g · 3,49 €', 'Café moído intenso · 250 g · 3,79 €'], cart: [],
    operations: [
      { time: '00:10', description: 'Pesquisou café moído.' },
      { time: '00:44', description: 'Consultou as características de duas opções.' },
      { time: '01:46', description: 'O utilizador terminou a sessão antes de escolher.' },
    ], note: 'Sessão cancelada pelo utilizador. O carrinho não foi alterado.',
  },
  {
    id: 'demo-arroz', title: 'Procurar arroz', date: '2026-10-28T18:30:00Z', duration: '38 s', status: 'Interrompida',
    request: 'Encontra arroz agulha de um quilo.', products: [], cart: [],
    operations: [
      { time: '00:05', description: 'Tentou abrir a página de pesquisa.' },
      { time: '00:38', description: 'A ligação foi interrompida antes de obter resultados.' },
    ], note: 'Não foi possível concluir a pesquisa. O carrinho não foi alterado.',
  },
];
