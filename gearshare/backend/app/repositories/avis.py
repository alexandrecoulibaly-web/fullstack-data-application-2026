from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.avis import Avis
from app.models.item import Item
from app.models.reservation import Reservation
from app.models.user import User


class AvisRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_item(self, item_id: int) -> Item | None:
        return self.db.scalar(select(Item).where(Item.id == item_id))

    def list_for_item(self, item_id: int) -> list[tuple[Avis, str]]:
        statement = (
            select(Avis, User.display_name)
            .join(Reservation, Avis.reservation_id == Reservation.id)
            .join(User, Reservation.borrower_id == User.id)
            .where(Reservation.item_id == item_id)
            .order_by(Avis.created_at.desc(), Avis.id.desc())
        )
        return [
            (avis, display_name)
            for avis, display_name in self.db.execute(statement).all()
        ]

    def get_reservation_for_update(self, reservation_id: int) -> Reservation | None:
        statement = (
            select(Reservation)
            .where(Reservation.id == reservation_id)
            .with_for_update(of=Reservation)
        )
        return self.db.scalar(statement)

    def exists_for_reservation(self, reservation_id: int) -> bool:
        statement = (
            select(Avis.id)
            .where(Avis.reservation_id == reservation_id)
            .limit(1)
        )
        return self.db.scalar(statement) is not None

    def get_item_for_update(self, item_id: int) -> Item | None:
        statement = (
            select(Item)
            .where(Item.id == item_id)
            .with_for_update(of=Item)
        )
        return self.db.scalar(statement)

    def add(self, avis: Avis) -> Avis:
        self.db.add(avis)
        self.db.flush()
        self.db.refresh(avis)
        return avis
