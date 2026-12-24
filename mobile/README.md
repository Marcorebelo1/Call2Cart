# Mobile app

[Português](README.pt.md) · [Project](../README.md) · [What the app does](../docs/en/mobile-app.md) · [Setup](../docs/en/setup.md)

React Native, Expo SDK 58, TypeScript and Expo Router. The interface is in Portuguese.

## Run

```powershell
npm ci
npx expo start --lan
```

Open it with Expo Go on an iPhone in the same network as the PC. The backend address and the token are entered in **Definições** (Settings). `EXPO_PUBLIC_CALL2CART_BACKEND_URL` in `.env.development.local` can fill in the address. Never put the token there, because these variables are public in the bundle.

## Structure

```text
src/app/          screens; call.tsx stays outside (tabs), so the call has no tab bar
src/components/   approval panel, results, model picker, voice, login section
src/hooks/        session provider, voice input, reading aloud
src/services/     HTTP client, CodexSession controller, history, credentials
src/constants/    theme
tests/            tests without a device
```

- `CodexSession` follows the active session of either agent, one request at a time, and never repeats a POST by itself.
- The list of models always comes from the backend.
- Shop credentials use `expo-secure-store`, on this device only.

## Check

```powershell
node --test tests/*.test.cjs
npx tsc --noEmit
npm run lint
npx expo-doctor
```

These checks do not replace a test on a real iPhone.
