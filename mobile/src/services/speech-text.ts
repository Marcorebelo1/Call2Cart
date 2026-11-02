/** Mantém o conteúdo da resposta, retirando marcação e URLs da leitura. */
export function speechText(answer: string): string {
  return answer
    .replace(/\[([^\]]+)\]\(https?:\/\/[^\s)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/^\s*[-*+]\s+/gm, '')
    .replace(/[*_`]/g, '')
    .replace(/\n{2,}/g, '\n')
    .trim();
}
