import { fetch } from 'expo/fetch';
import { File } from 'expo-file-system';

import { AgentApiError, backendAddress } from '@/services/agent-api';

const TRANSCRIBE_PATH = '/speech/transcribe/parakeet';

export async function transcribeAudio(address: string, token: string, uri: string, signal: AbortSignal): Promise<string> {
  const base = backendAddress(address);
  const file = new File(uri);
  if (!file.exists || !file.size || file.size > 2 * 1024 * 1024) {
    throw new AgentApiError('A gravação está vazia ou excede 2 MB. Grava novamente.');
  }
  if (!token.trim()) throw new AgentApiError('Introduz o token do backend antes de gravar.');
  try {
    // Ficheiro binário direto: evita base64 e não precisa de multipart no backend.
    const response = await fetch(`${base}${TRANSCRIBE_PATH}`, {
      method: 'POST', body: file, signal, redirect: 'error',
      headers: { 'Content-Type': 'audio/mp4', Authorization: `Bearer ${token.trim()}` },
    });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      const messages: Record<number, string> = {
        401: 'Token inválido. Confirma o token do backend.',
        404: `Reinicia o backend com o código atual: falta ${TRANSCRIBE_PATH}.`,
        408: 'O envio do áudio demorou demasiado. Verifica o Wi-Fi e grava novamente.',
        409: 'Já existe uma transcrição em curso no PC. Espera antes de repetir.',
        413: 'A gravação excede 2 MB. Grava um pedido mais curto.',
        415: 'O backend não aceitou o formato de áudio.',
        422: 'Não foi possível reconhecer fala válida. Grava novamente.',
        502: 'A transcrição falhou no PC. Tenta novamente.',
        503: 'Verifica o token e prepara o modelo Parakeet no PC seguindo o README.',
        504: 'A transcrição excedeu o tempo disponível. Pode ainda estar a terminar no PC.',
      };
      throw new AgentApiError(messages[response.status] ?? `Erro HTTP ${response.status} ao transcrever.`);
    }
    if (typeof body?.text !== 'string' || !body.text.trim()) throw new AgentApiError('O backend não devolveu uma transcrição válida.');
    return body.text.trim();
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    if (signal.aborted) throw new AgentApiError('A transcrição foi interrompida. O trabalho pode ainda estar a terminar no PC.');
    throw new AgentApiError('Não foi possível receber a transcrição. Verifica o backend e a ligação Wi-Fi.');
  }
}

export function deleteRecording(uri: string | null) {
  if (!uri) return;
  const file = new File(uri);
  if (file.exists) file.delete();
}
