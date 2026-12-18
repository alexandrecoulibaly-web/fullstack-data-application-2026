from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.api.deps import CurrentUser, DbSession
from app.repositories.favorite import FavoriteRepository
from app.schemas.item import ItemRead
from app.services.favorite import FavoriteService

router = APIRouter(prefix="/favorites", tags=["favorites"])


def get_favorite_service(db: DbSession) -> FavoriteService:
    return FavoriteService(FavoriteRepository(db))


FavoriteServiceDependency = Annotated[
    FavoriteService, Depends(get_favorite_service)
]


@router.get("", response_model=list[ItemRead])
def list_favorites(
    service: FavoriteServiceDependency,
    user: CurrentUser,
) -> list[ItemRead]:
    return service.list_for_user(user.id)


@router.post(
    "/{item_id}",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
)
def add_favorite(
    service: FavoriteServiceDependency,
    user: CurrentUser,
    item_id: int = Path(ge=1),
) -> ItemRead:
    return service.add(item_id, user_id=user.id)


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_favorite(
    service: FavoriteServiceDependency,
    user: CurrentUser,
    item_id: int = Path(ge=1),
) -> None:
    service.remove(item_id, user_id=user.id)
