# Mechanicall

University project for an AI voice receptionist for an automotive workshop.

## Repository structure

```text
MechaniCall/
  mobile/   Expo application (SDK 58, React Native, TypeScript, Uniwind)
  backend/  Reserved for the backend; currently empty
```

The Git repository is kept at this root. The mobile application has its own
package.json, lockfile, dependencies, Expo configuration, and Metro configuration.
The backend directory is intentionally empty; Git does not track it until files
are added.

## Run the mobile application

```bash
cd mobile
npm ci
npm start
```

Use an Expo Go version compatible with SDK 58. See mobile/README.md for the
available scripts, checks, and source structure.

## Validate

From mobile/:

```bash
npm run lint
npx tsc --noEmit
npx expo install --check
npx expo-doctor
```

## Fresh project origin

The mobile foundation was generated with the official command below, followed
by a fresh dependency installation and the reapplication of the existing
Home/History placeholders, native tabs, themes, and Uniwind integration:

```bash
npx create-expo-app@latest mobile --template default@sdk-58 --no-install --yes
```

It uses the SDK 58 native-tabs API and retains the native iOS appearance.
No backend features have been implemented.
