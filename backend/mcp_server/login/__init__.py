"""Servidor MCP só para o caso de uso de login, separado do servidor das compras.

The shopping server (mcp_server.server) is frozen for the benchmarks and stays
untouched. This entry point reuses its proxy and guards and adds two tools:
login_fill writes a credential the model never sees, and login_ask_person
waits for the person (a verification code, or a CAPTCHA solved by hand).
"""
