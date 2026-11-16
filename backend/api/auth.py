"""Autenticação comum das rotas públicas do backend local."""

import os
from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
    token = os.environ.get("CALL2CART_API_TOKEN", "")
    if not token:
        raise HTTPException(503, detail={"code": "not_configured", "message": "Configura CALL2CART_API_TOKEN no backend."})
    if credentials is None or not compare_digest(credentials.credentials.encode(), token.encode()):
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Token de acesso inválido ou ausente."},
                            headers={"WWW-Authenticate": "Bearer"})
