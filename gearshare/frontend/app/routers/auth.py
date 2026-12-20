from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import COOKIE_JETON, COOKIE_SECURE
from app.redirects import safe_local_path
from app.templating import templates

router = APIRouter()


@router.get("/connexion", response_class=HTMLResponse)
def login_page(
    request: Request,
    suivant: str | None = None,
    inscription: bool = False,
    auth_required: bool = False,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "auth/connexion.html",
        {
            "suivant": safe_local_path(suivant),
            "inscription": inscription,
            "auth_required": auth_required,
            "erreurs": [],
            "saisie": {},
        },
    )


@router.post("/connexion")
def login(
    request: Request,
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    suivant: Annotated[str | None, Form()] = None,
) -> Response:
    destination = safe_local_path(suivant)
    try:
        token = api_client.login(email, password)
    except ApiError as exc:
        if exc.status_code != 401:
            raise
        return templates.TemplateResponse(
            request,
            "auth/connexion.html",
            {
                "suivant": destination,
                "inscription": False,
                "erreurs": ["Email ou mot de passe incorrect."],
                "saisie": {"email": email},
            },
            status_code=401,
        )

    response = RedirectResponse(destination, status_code=303)
    response.set_cookie(
        COOKIE_JETON,
        token["access_token"],
        max_age=token["expires_in"],
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return response


@router.get("/inscription", response_class=HTMLResponse)
def registration_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "auth/inscription.html",
        {"erreurs": [], "saisie": {}},
    )


@router.post("/inscription")
def register(
    request: Request,
    email: Annotated[str, Form()],
    display_name: Annotated[str, Form()],
    password: Annotated[str, Form()],
) -> Response:
    try:
        api_client.register(email, password, display_name)
    except ApiError as exc:
        if exc.status_code not in (409, 422):
            raise
        return templates.TemplateResponse(
            request,
            "auth/inscription.html",
            {
                "erreurs": exc.messages(),
                "saisie": {"email": email, "display_name": display_name},
            },
            status_code=exc.status_code,
        )
    return RedirectResponse("/connexion?inscription=true", status_code=303)


@router.post("/deconnexion")
def logout() -> Response:
    response = RedirectResponse("/items", status_code=303)
    response.delete_cookie(
        COOKIE_JETON,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
    )
    return response
