from typing import Annotated, Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import Token
from app.templating import templates

router = APIRouter()


def render_item_list(
    request: Request,
    token: str | None,
    *,
    erreurs: list[str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    items = api_client.list_items()
    favorite_ids = (
        {item["id"] for item in api_client.list_favorites(access_token=token)}
        if token
        else set()
    )
    return templates.TemplateResponse(
        request,
        "items/list.html",
        {
            "items": items,
            "favorite_ids": favorite_ids,
            "authenticated": token is not None,
            "erreurs": erreurs or [],
        },
        status_code=status_code,
    )


def render_item_detail(
    request: Request,
    item_id: int,
    token: str | None,
    *,
    erreurs: list[str] | None = None,
    saisie: dict[str, Any] | None = None,
    message: str | None = None,
    status_code: int = 200,
) -> Response:
    item = api_client.get_item(item_id)
    avis = api_client.get_item_reviews(item_id)
    reservations = (
        api_client.list_reservations(item_id, access_token=token) if token else []
    )
    favorites = api_client.list_favorites(access_token=token) if token else []
    is_favorite = any(favorite["id"] == item_id for favorite in favorites)
    if message is None:
        if request.query_params.get("reservation") == "ok":
            message = (
                f"La réservation est effectué. Attendez que "
                f"{item['owner']['display_name']} valide la réservation."
            )
        elif request.query_params.get("reservation") == "terminee":
            message = "La réservation est clôturée."
        elif request.query_params.get("reservation") == "acceptee":
            message = "La réservation a été acceptée."
        elif request.query_params.get("reservation") == "refusee":
            message = "La demande de réservation a été refusée."
        elif request.query_params.get("avis") == "ok":
            message = "Votre avis est enregistré."
        elif request.query_params.get("favori") == "ajoute":
            message = "Cette annonce a été ajoutée à vos favoris."
        elif request.query_params.get("favori") == "retire":
            message = "Cette annonce a été retirée de vos favoris."

    return templates.TemplateResponse(
        request,
        "items/detail.html",
        {
            "item": item,
            "avis": avis,
            "reservations": reservations,
            "is_favorite": is_favorite,
            "erreurs": erreurs or [],
            "saisie": saisie or {},
            "message": message,
        },
        status_code=status_code,
    )


@router.get("/items", response_class=HTMLResponse)
def list_items_page(request: Request, token: Token) -> HTMLResponse:
    return render_item_list(request, token)


@router.get("/items/new", response_class=HTMLResponse)
def new_item_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "items/form.html",
        {"erreurs": [], "saisie": {}},
    )


@router.get("/items/{item_id}", response_class=HTMLResponse)
def item_detail_page(
    request: Request, item_id: int, token: Token
) -> HTMLResponse:
    return render_item_detail(request, item_id, token)


@router.post("/items")
def create_item_page(
    request: Request,
    token: Token,
    titre: Annotated[str, Form()],
    description: Annotated[str, Form()],
    tarif_jour: Annotated[float, Form()],
    disponible: Annotated[bool, Form()] = False,
) -> Response:
    try:
        item = api_client.create_item(
            titre,
            description or None,
            tarif_jour,
            access_token=token,
            disponible=disponible,
        )
    except ApiError as exc:
        if exc.status_code != 422:
            raise
        return templates.TemplateResponse(
            request,
            "items/form.html",
            {"erreurs": exc.messages(), "saisie": {
                "titre": titre,
                "description": description,
                "tarif_jour": tarif_jour,
                "disponible": disponible,
            }},
            status_code=422,
        )
    return RedirectResponse(f"/items/{item['id']}", status_code=303)
