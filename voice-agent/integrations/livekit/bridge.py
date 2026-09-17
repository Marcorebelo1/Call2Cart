"""LiveKit bridge — Iteration 1 placeholder.

ONLY module allowed to `import livekit.agents` / `livekit.api`.
Job (built in Phase 3): join room, subscribe to mic track, forward
16kHz PCM to STTProvider, send TTSProvider audio back, handle
turns/barge-in via LiveKit runtime — while exposing ONLY our
contracts/types upward. No domain file may import livekit.*.

Nothing runs yet. This file exists so the boundary is visible from day one.
"""

# Phase 3 will implement: async def run(...): ...
BRIDGE_OWNS_LIVEKIT_IMPORTS = True
