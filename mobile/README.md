# Call2Cart mobile

React Native + Expo SDK 58 + TypeScript, com Expo Router. Texto/voz, progresso, aprovações, resumo e histórico persistente; o agente Codex corre no backend do PC.

Instalação, IP/token, voz local, testes e limitações: [README principal](../README.md). A validação final num iPhone físico está no [roteiro de entrega](../PHASE4_DELIVERY.md).

```powershell
npm ci
npx expo start --lan
```

Mantém `src/app/call.tsx` fora de `(tabs)`. Consulta [AGENTS.md](AGENTS.md) antes de alterar APIs Expo/React Native.
