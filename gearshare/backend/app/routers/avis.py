from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.api.deps import CurrentUser, DbSession
from app.repositories.avis import AvisRepository
from app.schemas.avis import AvisCreate, AvisRead, ItemAvisRead
from app.services.avis import AvisService

router = APIRouter(tags=["avis"])


def get_avis_service(db: DbSession) -> AvisService:
    return AvisService(AvisRepository(db))


AvisServiceDependency = Annotated[AvisService, Depends(get_avis_service)]


@router.post(
    "/reservations/{reservation_id}/reviews",
    response_model=AvisRead,
    status_code=status.HTTP_201_CREATED,
)
def create_review(
    payload: AvisCreate,
    service: AvisServiceDependency,
    user: CurrentUser,
    reservation_id: int = Path(ge=1),
) -> AvisRead:
    return service.create(reservation_id, payload, borrower_id=user.id)


@router.get("/items/{item_id}/reviews", response_model=ItemAvisRead)
def list_item_reviews(
    service: AvisServiceDependency,
    item_id: int = Path(ge=1),
) -> ItemAvisRead:
    return service.list_for_item(item_id)
