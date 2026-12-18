from decimal import Decimal, ROUND_HALF_UP

from app.core.exceptions import AccessDenied, BusinessConflict, ResourceNotFound
from app.models.avis import Avis
from app.repositories.avis import AvisRepository
from app.schemas.avis import AvisCreate, AvisPublicRead, ItemAvisRead


class AvisService:
    def __init__(self, avis: AvisRepository) -> None:
        self.avis = avis

    def list_for_item(self, item_id: int) -> ItemAvisRead:
        item = self.avis.get_item(item_id)
        if item is None:
            raise ResourceNotFound(f"Item {item_id} introuvable")

        reviews = self.avis.list_for_item(item_id)
        return ItemAvisRead(
            avis_count=item.avis_count,
            avis_average=item.avis_average,
            avis=[
                AvisPublicRead(
                    reservation_id=review.reservation_id,
                    note=review.note,
                    commentaire=review.commentaire,
                    created_at=review.created_at,
                    display_name=display_name,
                )
                for review, display_name in reviews
            ],
        )

    def create(
        self, reservation_id: int, payload: AvisCreate, borrower_id: int
    ) -> Avis:
        reservation = self.avis.get_reservation_for_update(reservation_id)
        if reservation is None:
            raise ResourceNotFound(f"Réservation {reservation_id} introuvable")
        if reservation.borrower_id != borrower_id:
            raise AccessDenied("Seul l'emprunteur peut déposer un avis")
        if reservation.statut != "terminee":
            raise BusinessConflict("La réservation doit être terminée pour déposer un avis")
        if self.avis.exists_for_reservation(reservation_id):
            raise BusinessConflict("Un avis existe déjà pour cette réservation")

        item = self.avis.get_item_for_update(reservation.item_id)
        if item is None:
            raise ResourceNotFound(f"Item {reservation.item_id} introuvable")

        review = Avis(
            reservation_id=reservation.id,
            note=payload.note,
            commentaire=payload.commentaire,
        )
        item.avis_count += 1
        item.avis_total_notes += payload.note
        item.avis_average = (
            Decimal(item.avis_total_notes) / Decimal(item.avis_count)
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return self.avis.add(review)
