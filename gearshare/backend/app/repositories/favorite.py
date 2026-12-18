from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.favorite import Favorite
from app.models.item import Item


class FavoriteRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_item(self, item_id: int) -> Item | None:
        statement = (
            select(Item)
            .options(joinedload(Item.owner))
            .where(Item.id == item_id)
        )
        return self.db.scalar(statement)

    def exists(self, user_id: int, item_id: int) -> bool:
        statement = (
            select(Favorite.id)
            .where(Favorite.user_id == user_id, Favorite.item_id == item_id)
            .limit(1)
        )
        return self.db.scalar(statement) is not None

    def add(self, favorite: Favorite) -> Favorite:
        with self.db.begin_nested():
            self.db.add(favorite)
            self.db.flush()
        self.db.refresh(favorite)
        return favorite

    def list_for_user(self, user_id: int) -> list[Item]:
        statement = (
            select(Item)
            .join(Favorite, Favorite.item_id == Item.id)
            .options(joinedload(Item.owner))
            .where(Favorite.user_id == user_id)
            .order_by(Favorite.created_at.desc(), Favorite.id.desc())
        )
        return list(self.db.scalars(statement))

    def delete_for_user(self, user_id: int, item_id: int) -> bool:
        statement = delete(Favorite).where(
            Favorite.user_id == user_id,
            Favorite.item_id == item_id,
        )
        result = self.db.execute(statement)
        return result.rowcount == 1
