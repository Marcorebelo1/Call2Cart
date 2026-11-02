# Mechanicall mobile

Expo SDK 58, React Native, TypeScript, and React Native StyleSheet styling.
Call sends real text queries to the local backend and shows its final answer or error.
Summary retains the latest result in memory; History uses demo data. TTS via expo-speech is implemented with mute, stop, and replay controls; reading, mute, stop, and replay were confirmed on the physical iPhone. Voice input records M4A with expo-audio in Expo Go, sends it to local faster-whisper, and fills the editable draft without sending it to the agent. Physical iPhone STT validation is pending.
See the root README for IP/token setup and the confirmed text and TTS integration, including the remaining interruption checks.

## Development

Run these commands from this directory:

```bash
npm ci
npm start
```

Use an Expo Go version that supports SDK 58. The scripts `npm run android`,
`npm run ios`, and `npm run web` start the corresponding development target.

## Validation

```bash
npm run lint
npx tsc --noEmit
npx expo install --check
npx expo-doctor
```

## Structure

- `src/app/`: Expo Router screens and the root layout.
- `src/components/tabNavigation/`: native iOS/Android tabs and their web implementation.
- `src/components/theme/`: reusable themed text and views.
- `src/components/ui/`: reusable interface components.
- `src/constants/` and `src/hooks/`: theme colors, fonts, spacing, and theme hooks.
- `src/global.css`: existing web font variables.
- `assets/`: application icons, splash screen, and tab icons.
- `metro.config.js`: Expo's default Metro configuration.

Install dependencies using `npx expo install` so native package versions match
this project's Expo SDK. Keep native tabs and their system appearance when
extending navigation.

Voice recording setup, backend model preparation, privacy limits, and manual iPhone STT checks are documented in the root README. Restart Expo after installing dependencies.
