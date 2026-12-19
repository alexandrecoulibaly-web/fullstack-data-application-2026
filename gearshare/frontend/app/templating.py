# app/templating.py
from pathlib import Path
from unicodedata import normalize

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.api_client import ApiError, api_client
from app.auth import COOKIE_JETON

BASE_DIR = Path(__file__).parent


RESERVATION_STATUS_LABELS = {
    "en_attente": "En attente",
    "active": "Confirmée",
    "refusee": "Refusée",
    "annulee": "Annulée",
    "terminee": "Terminée",
}


def profile_initial(display_name: str | None) -> str:
    normalized_name = normalize("NFC", display_name or "").strip()
    return normalized_name[0].upper() if normalized_name else "?"


def reservation_status_label(status: str) -> str:
    return RESERVATION_STATUS_LABELS[status]


def profile_context(request: Request) -> dict[str, object]:
    token = request.cookies.get(COOKIE_JETON)
    if token is None:
        return {"current_user": None, "profile_error": None}

    try:
        current_user = api_client.get_me(access_token=token)
    except ApiError as exc:
        if exc.status_code == 401:
            message = "Votre session a expiré. Reconnectez-vous."
        else:
            message = "Votre profil est momentanément indisponible."
        return {"current_user": None, "profile_error": message}

    return {"current_user": current_user, "profile_error": None}


templates = Jinja2Templates(
    directory=BASE_DIR / "templates",
    context_processors=[profile_context],
)
templates.env.filters["profile_initial"] = profile_initial
templates.env.filters["reservation_status_label"] = reservation_status_label