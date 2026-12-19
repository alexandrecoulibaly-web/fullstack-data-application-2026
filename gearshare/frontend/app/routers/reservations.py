from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import Token
from app.routers.items import render_item_detail

router = APIRouter()


@router.post("/items/{item_id}/reservations")
def create_reservation_page(
    request: Request,
    item_id: int,
    token: Token,
    date_debut: Annotated[date, Form()],
    date_fin: Annotated[date, Form()],
) -> Response:
    try:
        api_client.create_reservation(
            item_id,
            date_debut,
            date_fin,
            access_token=token,
        )
    except ApiError as exc:
        if exc.status_code not in (409, 422):
            raise
        return render_item_detail(
            request,
            item_id,
            token,
            erreurs=exc.messages(),
            saisie={"date_debut": date_debut, "date_fin": date_fin},
            status_code=exc.status_code,
        )
    return RedirectResponse(f"/items/{item_id}?reservation=ok", status_code=303)


@router.post("/reservations/{reservation_id}/accept")
def accept_reservation_page(
    request: Request,
    reservation_id: int,
    token: Token,
    item_id: Annotated[int, Form()],
) -> Response:
    try:
        reservation = api_client.accept_reservation(
            reservation_id,
            access_token=token,
        )
    except ApiError as exc:
        if exc.status_code not in (403, 404, 409, 422):
            raise
        return render_item_detail(
            request,
            item_id,
            token,
            erreurs=exc.messages(),
            status_code=exc.status_code,
        )
    return RedirectResponse(
        f"/items/{reservation['item_id']}?reservation=acceptee",
        status_code=303,
    )


@router.post("/reservations/{reservation_id}/reject")
def reject_reservation_page(
    request: Request,
    reservation_id: int,
    token: Token,
    item_id: Annotated[int, Form()],
) -> Response:
    try:
        reservation = api_client.reject_reservation(
            reservation_id,
            access_token=token,
        )
    except ApiError as exc:
        if exc.status_code not in (403, 404, 409, 422):
            raise
        return render_item_detail(
            request,
            item_id,
            token,
            erreurs=exc.messages(),
            status_code=exc.status_code,
        )
    return RedirectResponse(
        f"/items/{reservation['item_id']}?reservation=refusee",
        status_code=303,
    )


@router.post("/reservations/{reservation_id}")
def cancel_reservation_page(
    request: Request,
    reservation_id: int,
    token: Token,
    statut: Annotated[str, Form()],
    item_id: Annotated[int, Form()],
) -> Response:
    try:
        api_client.cancel_reservation(
            reservation_id,
            statut,
            access_token=token,
        )
    except ApiError as exc:
        if exc.status_code != 409:
            raise
        return render_item_detail(
            request,
            item_id,
            token,
            message="Cette réservation est déjà annulée.",
            status_code=409,
        )
    return RedirectResponse(f"/items/{item_id}", status_code=303)


@router.post("/reservations/{reservation_id}/complete")
def complete_reservation_page(
    request: Request,
    reservation_id: int,
    token: Token,
    item_id: Annotated[int, Form()],
) -> Response:
    try:
        reservation = api_client.complete_reservation(
            reservation_id,
            access_token=token,
        )
    except ApiError as exc:
        if exc.status_code not in (403, 409, 422):
            raise
        return render_item_detail(
            request,
            item_id,
            token,
            erreurs=exc.messages(),
            status_code=exc.status_code,
        )
    return RedirectResponse(
        f"/items/{reservation['item_id']}?reservation=terminee",
        status_code=303,
    )


@router.post("/reservations/{reservation_id}/reviews")
def create_review_page(
    request: Request,
    reservation_id: int,
    token: Token,
    item_id: Annotated[int, Form()],
    note: Annotated[int, Form()],
    commentaire: Annotated[str, Form(max_length=500)] = "",
) -> Response:
    try:
        api_client.create_review(
            reservation_id,
            note,
            commentaire or None,
            access_token=token,
        )
    except ApiError as exc:
        if exc.status_code not in (403, 409, 422):
            raise
        return render_item_detail(
            request,
            item_id,
            token,
            erreurs=exc.messages(),
            saisie={"note": note, "commentaire": commentaire},
            status_code=exc.status_code,
        )
    return RedirectResponse(f"/items/{item_id}?avis=ok", status_code=303)
