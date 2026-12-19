from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    AccessDenied,
    BusinessConflict,
    BusinessError,
    EmailAlreadyUsed,
    ResourceNotFound,
)
from app.routers.avis import router as avis_router
from app.routers.auth import router as auth_router
from app.routers.favorites import router as favorites_router
from app.routers.items import router as items_router
from app.routers.reservations import router as reservations_router

app = FastAPI(title="GearShare")

BUSINESS_ERROR_STATUS_CODES = {
    AccessDenied: 403,
    ResourceNotFound: 404,
    BusinessConflict: 409,
    EmailAlreadyUsed: 409,
}


@app.exception_handler(BusinessError)
async def business_error_handler(
    request: Request, exc: BusinessError
) -> JSONResponse:
    status_code = BUSINESS_ERROR_STATUS_CODES.get(type(exc), 400)
    return JSONResponse(status_code=status_code, content={"detail": exc.message})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(items_router)
app.include_router(reservations_router)
app.include_router(avis_router)
app.include_router(favorites_router)
app.include_router(auth_router)