"""Loop auxiliar de login: mínimo, genérico e separado do agente das compras.

It reuses the local agent's pieces (conversation, guardrails, Ollama client)
without changing them, with its own prompt, tools and result. The login values
live here, in memory, and reach the browser only through the login MCP server.
"""
