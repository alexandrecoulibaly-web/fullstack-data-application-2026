from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.item import Item
from app.models.reservation import Reservation


class ReservationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, reservation_id: int) -> Reservation | None:
        statement = (
            select(Reservation)
            .options(
                joinedload(Reservation.item),
                joinedload(Reservation.borrower),
            )
            .where(Reservation.id == reservation_id)
        )
        return self.db.scalar(statement)

    def get_for_update(self, reservation_id: int) -> Reservation | None:
        statement = (
            select(Reservation)
            .options(
                joinedload(Reservation.item),
                joinedload(Reservation.borrower),
            )
            .where(Reservation.id == reservation_id)
            .execution_options(populate_existing=True)
            .with_for_update(of=Reservation)
        )
        return self.db.scalar(statement)

    def list(
        self,
        *,
        user_id: int,
        item_id: int | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> list[Reservation]:
        statement = (
            select(Reservation)
            .join(Reservation.item)
            .options(
                joinedload(Reservation.item),
                joinedload(Reservation.borrower),
            )
            .where(
                or_(
                    Reservation.borrower_id == user_id,
                    Item.owner_id == user_id,
                )
            )
        )
        if item_id is not None:
            statement = statement.where(Reservation.item_id == item_id)
        statement = statement.order_by(Reservation.id).offset(skip).limit(limit)
        return list(self.db.scalars(statement))

    def has_active_overlap(
        self,
        *,
        item_id: int,
        date_debut: date,
        date_fin: date,
    ) -> bool:
        statement = (
            select(Reservation.id)
            .where(
                Reservation.item_id == item_id,
                Reservation.statut == "active",
                Reservation.date_debut < date_fin,
                Reservation.date_fin > date_debut,
            )
            .limit(1)
        )
        return self.db.scalar(statement) is not None

    def add(self, reservation: Reservation) -> Reservation:
        self.db.add(reservation)
        self.db.flush()
        return reservation
