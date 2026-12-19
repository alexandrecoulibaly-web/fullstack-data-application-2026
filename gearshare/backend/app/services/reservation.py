from datetime import datetime, timezone

from app.core.exceptions import AccessDenied, BusinessConflict, ResourceNotFound
from app.models.reservation import Reservation
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.schemas.reservation import ReservationCreate


class ReservationService:
    def __init__(
        self,
        reservations: ReservationRepository,
        items: ItemRepository,
    ) -> None:
        self.reservations = reservations
        self.items = items

    def create(self, payload: ReservationCreate, borrower_id: int) -> Reservation:
        item = self.items.get(payload.item_id)
        if item is None:
            raise ResourceNotFound(f"Item {payload.item_id} introuvable")
        if not item.disponible:
            raise BusinessConflict("Cet item n'est pas disponible")
        if self.reservations.has_active_overlap(
            item_id=payload.item_id,
            date_debut=payload.date_debut,
            date_fin=payload.date_fin,
        ):
            raise BusinessConflict("Le créneau demandé est déjà réservé")

        return self.reservations.add(
            Reservation(
                **payload.model_dump(),
                borrower_id=borrower_id,
                statut="en_attente",
            )
        )

    def list(
        self,
        *,
        user_id: int,
        item_id: int | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> list[Reservation]:
        return self.reservations.list(
            user_id=user_id,
            item_id=item_id,
            skip=skip,
            limit=limit,
        )

    def get(self, reservation_id: int, user_id: int) -> Reservation:
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise ResourceNotFound(f"Réservation {reservation_id} introuvable")
        if (
            reservation.borrower_id != user_id
            and reservation.item.owner_id != user_id
        ):
            raise AccessDenied("Vous ne pouvez pas consulter cette réservation")
        return reservation

    def cancel(self, reservation_id: int, user_id: int) -> Reservation:
        reservation = self.get(reservation_id, user_id=user_id)
        if (
            reservation.borrower_id != user_id
            and reservation.item.owner_id != user_id
        ):
            raise AccessDenied("Vous ne pouvez pas annuler cette réservation")
        if reservation.statut != "active":
            raise BusinessConflict("Cette réservation n'est plus active")
        reservation.statut = "annulee"
        return reservation

    def accept(self, reservation_id: int, user_id: int) -> Reservation:
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise ResourceNotFound(f"Réservation {reservation_id} introuvable")

        item = self.items.get_for_update(reservation.item_id)
        if item is None:
            raise ResourceNotFound(f"Item {reservation.item_id} introuvable")
        if item.owner_id != user_id:
            raise AccessDenied("Seul le propriétaire de l'item peut accepter la réservation")

        reservation = self.reservations.get_for_update(reservation_id)
        if reservation is None:
            raise ResourceNotFound(f"Réservation {reservation_id} introuvable")
        if reservation.statut != "en_attente":
            raise BusinessConflict("Cette demande n'est plus en attente")
        if self.reservations.has_active_overlap(
            item_id=reservation.item_id,
            date_debut=reservation.date_debut,
            date_fin=reservation.date_fin,
        ):
            raise BusinessConflict("Le créneau demandé est déjà réservé")

        reservation.statut = "active"
        return reservation

    def reject(self, reservation_id: int, user_id: int) -> Reservation:
        reservation = self.reservations.get_for_update(reservation_id)
        if reservation is None:
            raise ResourceNotFound(f"Réservation {reservation_id} introuvable")
        if reservation.item.owner_id != user_id:
            raise AccessDenied("Seul le propriétaire de l'item peut refuser la réservation")
        if reservation.statut != "en_attente":
            raise BusinessConflict("Cette demande n'est plus en attente")

        reservation.statut = "refusee"
        return reservation

    def complete(self, reservation_id: int, user_id: int) -> Reservation:
        reservation = self.reservations.get_for_update(reservation_id)
        if reservation is None:
            raise ResourceNotFound(f"Réservation {reservation_id} introuvable")
        if reservation.item.owner_id != user_id:
            raise AccessDenied("Seul le propriétaire de l'item peut clôturer la réservation")
        if reservation.statut != "active":
            raise BusinessConflict("Cette réservation n'est plus active")

        reservation.statut = "terminee"
        reservation.closed_at = datetime.now(timezone.utc)
        return reservation
