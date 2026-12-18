from sqlalchemy.exc import IntegrityError

from app.core.exceptions import BusinessConflict, ResourceNotFound
from app.models.favorite import Favorite
from app.models.item import Item
from app.repositories.favorite import FavoriteRepository


FAVORITE_UNIQUE_CONSTRAINT = "uq_favorites_user_id_item_id"


class FavoriteService:
    def __init__(self, favorites: FavoriteRepository) -> None:
        self.favorites = favorites

    def add(self, item_id: int, user_id: int) -> Item:
        item = self.favorites.get_item(item_id)
        if item is None:
            raise ResourceNotFound(f"Item {item_id} introuvable")
        if self.favorites.exists(user_id, item_id):
            raise BusinessConflict("Cette annonce est déjà dans vos favoris")

        try:
            self.favorites.add(Favorite(user_id=user_id, item_id=item_id))
        except IntegrityError as error:
            diagnostic = getattr(error.orig, "diag", None)
            if (
                getattr(diagnostic, "constraint_name", None)
                != FAVORITE_UNIQUE_CONSTRAINT
            ):
                raise
            raise BusinessConflict(
                "Cette annonce est déjà dans vos favoris"
            ) from error

        return item

    def list_for_user(self, user_id: int) -> list[Item]:
        return self.favorites.list_for_user(user_id)

    def remove(self, item_id: int, user_id: int) -> None:
        if not self.favorites.delete_for_user(user_id, item_id):
            raise ResourceNotFound("Ce favori est introuvable")
