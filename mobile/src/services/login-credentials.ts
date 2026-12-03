// Credenciais do login no cofre do iPhone (Keychain via expo-secure-store), só neste dispositivo.
// Nunca no histórico, no ficheiro do modelo nem em EXPO_PUBLIC_*.
import * as SecureStore from 'expo-secure-store';

export type LoginSettings = { address: string; storeUrl: string; identifier: string; password: string };

const KEY = 'call2cart-login-v1';
const OPTIONS = { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY };

export async function loadLoginSettings(): Promise<LoginSettings | null> {
  if (!(await SecureStore.isAvailableAsync())) return null;
  const raw = await SecureStore.getItemAsync(KEY, OPTIONS);
  if (!raw) return null;
  const value = JSON.parse(raw) as Partial<LoginSettings>;
  return {
    address: typeof value.address === 'string' ? value.address : '',
    storeUrl: typeof value.storeUrl === 'string' ? value.storeUrl : '',
    identifier: typeof value.identifier === 'string' ? value.identifier : '',
    password: typeof value.password === 'string' ? value.password : '',
  };
}

export async function saveLoginSettings(settings: LoginSettings): Promise<void> {
  if (!(await SecureStore.isAvailableAsync())) throw new Error('O cofre seguro não está disponível neste dispositivo.');
  await SecureStore.setItemAsync(KEY, JSON.stringify(settings), OPTIONS);
}

export async function clearLoginSettings(): Promise<void> {
  if (await SecureStore.isAvailableAsync()) await SecureStore.deleteItemAsync(KEY, OPTIONS);
}
