# App móvel

[English](README.md) · [Projeto](../README.pt.md) · [O que a app faz](../docs/pt/mobile-app.md) · [Instalação](../docs/pt/setup.md)

React Native, Expo SDK 58, TypeScript e Expo Router. A interface está em português.

## Correr

```powershell
npm ci
npx expo start --lan
```

Abre com o Expo Go num iPhone na mesma rede do PC. O endereço do backend e o token são introduzidos nas **Definições**. A variável `EXPO_PUBLIC_CALL2CART_BACKEND_URL`, em `.env.development.local`, pode preencher o endereço. Nunca ponhas lá o token, porque estas variáveis são públicas dentro da app.

## Estrutura

```text
src/app/          ecrãs; call.tsx fica fora de (tabs), para a chamada não ter barra inferior
src/components/   painel de aprovação, resultados, escolha do modelo, voz, secção de login
src/hooks/        provider da sessão, entrada de voz, leitura em voz alta
src/services/     cliente HTTP, controlador CodexSession, histórico, credenciais
src/constants/    tema
tests/            testes sem dispositivo
```

- O `CodexSession` acompanha a sessão ativa de qualquer dos agentes, um pedido de cada vez, e nunca repete um POST sozinho.
- A lista de modelos vem sempre do backend.
- As credenciais da loja usam o `expo-secure-store`, só neste dispositivo.

## Verificar

```powershell
node --test tests/*.test.cjs
npx tsc --noEmit
npm run lint
npx expo-doctor
```

Estas verificações não substituem um teste num iPhone real.
