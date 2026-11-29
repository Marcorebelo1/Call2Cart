import { File, Paths } from 'expo-file-system';
import { Platform } from 'react-native';

import type { AgentModel } from '@/services/agent-api';

// Only the chosen model id is stored; the list always comes from the backend.
const choiceKey = 'call2cart-model-v1';

export function loadModelChoice(): string | null {
  const stored = Platform.OS === 'web'
    ? globalThis.localStorage?.getItem(choiceKey)
    : (() => { const file = new File(Paths.document, choiceKey + '.json'); return file.exists ? file.textSync() : null; })();
  if (!stored) return null;
  const value = JSON.parse(stored);
  return typeof value?.model === 'string' && value.model ? value.model : null;
}

export async function saveModelChoice(model: string) {
  const data = JSON.stringify({ model });
  if (Platform.OS === 'web') {
    globalThis.localStorage.setItem(choiceKey, data);
    return;
  }
  const file = new File(Paths.document, choiceKey + '.json');
  const temporary = new File(Paths.document, choiceKey + '.tmp');
  temporary.create({ overwrite: true });
  temporary.write(data);
  await temporary.move(file, { overwrite: true });
}

/** The model a new request uses: the saved one if the backend offers it, else the backend's first. */
export function effectiveModel(models: AgentModel[] | null, saved: string | null): AgentModel | null {
  if (!models?.length) return null;
  if (saved === null) return models[0];
  return models.find(model => model.id === saved) ?? null;
}

export const modelGroups = [
  { kind: 'codex', title: 'Harness externo' },
  { kind: 'ollama', title: 'Agente local' },
] as const;
