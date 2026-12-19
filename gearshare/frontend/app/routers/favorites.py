import re
from typing import Annotated
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import Token
from app.redirects import safe_local_path
from app.routers.items import render_item_detail, render_item_list
from app.templating import templates

router = APIRouter()


def render_favorites_page(
    request: Request,
    token: str | None,
    *,
    erreurs: list[str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    favorites = api_client.list_favorites(access_token=token)
    return templates.TemplateResponse(
        request,
        "items/favorites.html",
        {"favorites": favorites, "erreurs": erreurs or []},
        status_code=status_code,
    )


def _render_return_page(
    request: Request,
    token: str | None,
    return_to: str,
    errors: list[str],
    status_code: int,
) -> Response:
    destination = safe_local_path(return_to)
    path = urlsplit(destination).path
    if path == "/favorites":
        return render_favorites_page(
            request, token, erreurs=errors, status_code=status_code
        )
    if path == "/items":
        return render_item_list(
            request, token, erreurs=errors, status_code=status_code
        )
    item_match = re.fullmatch(r"/items/([1-9][0-9]*)", path)
    if item_match:
        return render_item_detail(
            request,
            int(item_match.group(1)),
            token,
            erreurs=errors,
            status_code=status_code,
        )
    return render_item_list(request, token, erreurs=errors, status_code=status_code)


def _redirect_to_return_page(return_to: str, favori: str) -> RedirectResponse:
    destination = safe_local_path(return_to)
    parsed = urlsplit(destination)
    query = parse_qsl(parsed.query, keep_blank_values=True)
    query.append(("favori", favori))
    location = urlunsplit(
        ("", "", parsed.path, urlencode(query), "")
    )
    return RedirectResponse(location, status_code=303)


@router.get("/favorites", response_class=HTMLResponse)
def favorites_page(request: Request, token: Token) -> HTMLResponse:
    return render_favorites_page(request, token)


@router.post("/favorites/{item_id}")
def add_favorite_page(
    request: Request,
    item_id: int,
    token: Token,
    return_to: Annotated[str, Form()],
) -> Response:
    try:
        api_client.add_favorite(item_id, access_token=token)
    except ApiError as exc:
        if exc.status_code not in (404, 409):
            raise
        return _render_return_page(
            request, token, return_to, exc.messages(), exc.status_code
        )
    return _redirect_to_return_page(return_to, "ajoute")


@router.post("/favorites/{item_id}/remove")
def remove_favorite_page(
    request: Request,
    item_id: int,
    token: Token,
    return_to: Annotated[str, Form()],
) -> Response:
    try:
        api_client.remove_favorite(item_id, access_token=token)
    except ApiError as exc:
        if exc.status_code != 404:
            raise
        return _render_return_page(
            request, token, return_to, exc.messages(), exc.status_code
        )
    return _redirect_to_return_page(return_to, "retire")
