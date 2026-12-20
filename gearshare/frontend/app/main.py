# app/main.py
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api_client import ApiError
from app.auth import COOKIE_JETON, COOKIE_SECURE
from app.redirects import safe_local_path
from app.routers import auth, favorites, items, reservations
from app.templating import BASE_DIR, templates

app = FastAPI(title="GearShare — frontend")
app.mount("/static", StaticFiles(directory=BASE_DIR.parent / "static"), name="static")
app.include_router(auth.router)
app.include_router(items.router)
app.include_router(favorites.router)
app.include_router(reservations.router)


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/items", status_code=303)


@app.exception_handler(ApiError)
def api_error_page(request: Request, exc: ApiError) -> Response:
    if exc.status_code == 401:
        destination = request.url.path if request.method == "GET" else None
        response_url = "/connexion"
        query: dict[str, str] = {}
        if COOKIE_JETON not in request.cookies:
            query["auth_required"] = "true"
        if destination:
            query["suivant"] = safe_local_path(destination)
        if query:
            response_url += "?" + urlencode(query)
        response = RedirectResponse(response_url, status_code=303)
        response.delete_cookie(
            COOKIE_JETON,
            path="/",
            httponly=True,
            secure=COOKIE_SECURE,
            samesite="lax",
        )
        return response

    messages = {
        404: "Cette page n'existe pas ou plus.",
        403: "Vous n'avez pas le droit de faire cette action.",
        503: "Le service est momentanément indisponible. Réessayez dans un instant.",
    }
    message = messages.get(exc.status_code, "Une erreur est survenue.")
    return templates.TemplateResponse(
        request, "erreur.html", {"message": message}, status_code=exc.status_code
    )