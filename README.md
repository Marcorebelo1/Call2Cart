# Mechanicall

A university project built with Expo SDK 57, React Native, and TypeScript.
The current foundation contains minimal Home and History placeholders. Voice
conversations and backend integration are planned for future development.

## Development

```bash
npm ci
npm start
```

Open the project in an Expo Go version compatible with SDK 57. Use `npm run android`,
`npm run ios`, or `npm run web` to start for a specific platform.

## Validation

```bash
npm run lint
npx tsc --noEmit
```

## Structure

- `src/app/`: Expo Router screens and root layout.
- `src/components/app-tabs.tsx`: native iOS/Android tabs, with system navigation appearance.
- `src/components/app-tabs.web.tsx`: the web tab implementation.
- `src/components/`: reusable themed components, external links, and collapsible content.
- `src/constants/` and `src/hooks/`: light/dark themes, spacing, fonts, and theme hooks.
- `assets/`: application icons, splash assets, and tab icons.

Add screens and features incrementally. Install packages through `npx expo install`
to resolve versions compatible with this SDK.
