import os
from typing import Annotated

from fastapi import Depends, Request

COOKIE_JETON = "access_token"
_cookie_secure = os.environ.get("COOKIE_SECURE", "true").strip().lower()
if _cookie_secure not in {"true", "false"}:
    raise ValueError("COOKIE_SECURE doit valoir 'true' ou 'false'")
COOKIE_SECURE = _cookie_secure == "true"


def get_token(request: Request) -> str | None:
    return request.cookies.get(COOKIE_JETON)


Token = Annotated[str | None, Depends(get_token)]
