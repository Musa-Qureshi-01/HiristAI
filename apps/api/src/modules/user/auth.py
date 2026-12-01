from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Identity:
    user_id: str
    session_id: str


def claims(
    request: Request,
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    if credential:
        try:
            key = request.app.state.jwks.get_signing_key_from_jwt(
                credential.credentials
            )
            return jwt.decode(
                credential.credentials,
                key.key,
                algorithms=["EdDSA"],
                issuer=request.app.state.issuer,
                audience=request.app.state.audience,
                options={"require": ["iss", "aud", "sub", "iat", "exp", "jti"]},
            )
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(
                503, "Identity verification is temporarily unavailable."
            ) from None
        except jwt.PyJWTError:
            pass
    raise HTTPException(
        401, "A valid session is required.", headers={"WWW-Authenticate": "Bearer"}
    )


def current_user(token: Annotated[dict, Depends(claims)]) -> Identity:
    sid = token.get("sid")
    if (
        token.get("scope") != ["user:request"]
        or not isinstance(sid, str)
        or not sid
        or not token["sub"].startswith("user_")
    ):
        raise HTTPException(403, "A candidate session is required.")
    return Identity(token["sub"], sid)


User = Annotated[Identity, Depends(current_user)]
