# Mobile app

[Português](../pt/mobile-app.md) · [Documentation index](README.md)

An iPhone app built with React Native and Expo. It is only the interface: the agent, the browser and the models run on the PC.

## Screens

| Screen | Purpose |
|---|---|
| Home | Start a call or resume the one in progress |
| Call | Write or dictate the request, follow the progress, approve or reject changes, cancel |
| Summary | Result of the last session: answer, products with links, verified cart changes |
| History | Previous sessions, including errors and cancellations, with the model used |
| Settings | PC address, access token, model, automatic reading and shop login |

## Voice

- The recording is sent to the PC, transcribed there and deleted from the phone.
- The text fills an editable draft. **Only Send starts a task.**
- The final answer can be read aloud with the voice of the phone.

## Approvals

The approval panel shows the shop, the operation, the product, the quantity and, when known, the package and the prices. Approving authorises that operation once. The app then says that it is waiting for execution and verification, and does not claim success.

A decision is never repeated automatically after a network error. The app first asks the PC for the current state.

## Network and recovery

- The app asks for progress about every two seconds while in the foreground. Closing or suspending it does not cancel the task on the PC.
- After a restart, the app resumes the active session once the token is entered again.
- If the PC no longer knows the session, the result is shown as unknown.

## What is stored

| Data | Where |
|---|---|
| History, active session, chosen model | On the phone |
| Shop credentials for the agent login | iPhone secure storage, this device only |
| API token | Memory only, entered again after a reload |

Technical details: [`mobile/README.md`](../../mobile/README.md).
