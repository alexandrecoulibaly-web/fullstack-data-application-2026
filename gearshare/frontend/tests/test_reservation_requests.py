import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.api_client import ApiClient, ApiError
from app.auth import COOKIE_JETON
from app.main import app
from app.templating import profile_initial


ITEM = {
    "id": 7,
    "owner_id": 1,
    "titre": "Vélo",
    "description": "Un vélo",
    "tarif_jour": "8.50",
    "disponible": True,
    "owner": {"id": 1, "display_name": "Alice"},
}

EMPTY_REVIEWS = {
    "avis_count": 0,
    "avis_average": None,
    "avis": [],
}


def _reservation(
    reservation_id: int,
    status: str,
    *,
    borrower_id: int = 2,
    display_name: str = "Bob",
) -> dict[str, object]:
    return {
        "id": reservation_id,
        "item_id": 7,
        "borrower_id": borrower_id,
        "date_debut": "2027-01-01",
        "date_fin": "2027-01-02",
        "statut": status,
        "borrower": {
            "display_name": display_name,
            "email": "bob@example.com",
            "password_hash": "private",
        },
    }


class ReservationRequestsFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def _authenticate(self) -> None:
        self.client.cookies.set(COOKIE_JETON, "signed-token")

    def _detail_mocks(
        self,
        *,
        current_user: dict[str, object],
        reservations: list[dict[str, object]],
    ):
        return (
            patch("app.routers.items.api_client.get_item", return_value=ITEM),
            patch(
                "app.routers.items.api_client.get_item_reviews",
                return_value=EMPTY_REVIEWS,
            ),
            patch(
                "app.templating.api_client.get_me",
                return_value=current_user,
            ),
            patch(
                "app.routers.items.api_client.list_reservations",
                return_value=reservations,
            ),
            patch(
                "app.routers.items.api_client.list_favorites",
                return_value=[],
            ),
        )

    def test_api_client_uses_token_without_sending_user_ids_for_decisions(self) -> None:
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                json=_reservation(41, "active"),
                request=request,
            )

        api = ApiClient("http://backend")
        api._http.close()
        api._http = httpx.Client(
            base_url="http://backend",
            transport=httpx.MockTransport(respond),
        )
        try:
            api.accept_reservation(41, access_token="owner-token")
            api.reject_reservation(42, access_token="owner-token")
        finally:
            api._http.close()

        self.assertEqual(
            [(request.method, request.url.path) for request in requests],
            [
                ("POST", "/reservations/41/accept"),
                ("POST", "/reservations/42/reject"),
            ],
        )
        for request in requests:
            self.assertEqual(
                request.headers["Authorization"], "Bearer owner-token"
            )
            self.assertEqual(request.content, b"")

    def test_ac_03_1_authenticated_navigation_shows_profile_icon_and_display_name(
        self,
    ) -> None:
        self._authenticate()
        with (
            patch("app.routers.items.api_client.list_items", return_value=[]),
            patch("app.routers.items.api_client.list_favorites", return_value=[]),
            patch(
                "app.templating.api_client.get_me",
                return_value={
                    "id": 2,
                    "email": "bob@example.com",
                    "display_name": "Bob Martin",
                },
            ),
        ):
            response = self.client.get("/items")

        self.assertEqual(response.status_code, 200)
        self.assertRegex(
            response.text,
            r'<span class="profile-avatar" aria-hidden="true">\s*B\s*</span>',
        )
        self.assertIn("Bob Martin", response.text)
        self.assertNotIn("bob@example.com", response.text)

    def test_empty_profile_name_uses_generic_icon_and_escapes_profile_text(self):
        self._authenticate()
        with (
            patch("app.routers.items.api_client.list_items", return_value=[]),
            patch("app.routers.items.api_client.list_favorites", return_value=[]),
            patch(
                "app.templating.api_client.get_me",
                return_value={
                    "id": 2,
                    "display_name": " \t ",
                },
            ),
        ):
            empty_name_response = self.client.get("/items")

        with (
            patch("app.routers.items.api_client.list_items", return_value=[]),
            patch("app.routers.items.api_client.list_favorites", return_value=[]),
            patch(
                "app.templating.api_client.get_me",
                return_value={
                    "id": 2,
                    "display_name": "<script>alert(1)</script>",
                },
            ),
        ):
            escaped_name_response = self.client.get("/items")

        self.assertEqual(
            profile_initial("e\u0301mile"),
            "É",
        )
        self.assertRegex(
            empty_name_response.text,
            r'<span class="profile-avatar" aria-hidden="true">\s*\?\s*</span>',
        )
        self.assertNotIn(
            "<script>alert(1)</script>",
            escaped_name_response.text,
        )
        self.assertIn("&lt;script&gt;", escaped_name_response.text)

    def test_owner_can_accept_or_reject_pending_request_from_item_detail(self):
        self._authenticate()
        mocks = self._detail_mocks(
            current_user={"id": 1, "display_name": "Alice"},
            reservations=[_reservation(41, "en_attente")],
        )
        with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn("<h2>Prêteur</h2>\n<p>Alice</p>", response.text)
        self.assertLess(
            response.text.index("<h2>Statut</h2>"),
            response.text.index("<h2>Prêteur</h2>"),
        )
        self.assertLess(
            response.text.index("<h2>Prêteur</h2>"),
            response.text.index("<h2>Réservations</h2>"),
        )
        self.assertIn('action="/reservations/41/accept"', response.text)
        self.assertIn('action="/reservations/41/reject"', response.text)
        self.assertIn("En attente", response.text)
        self.assertNotIn("bob@example.com", response.text)
        self.assertNotIn(">en_attente<", response.text)

        with (
            patch(
                "app.routers.reservations.api_client.accept_reservation",
                return_value=_reservation(41, "active"),
            ) as accept,
            patch(
                "app.routers.reservations.api_client.reject_reservation",
                return_value=_reservation(41, "refusee"),
            ) as reject,
        ):
            accepted_response = self.client.post(
                "/reservations/41/accept",
                data={"item_id": 7},
                follow_redirects=False,
            )
            rejected_response = self.client.post(
                "/reservations/41/reject",
                data={"item_id": 7},
                follow_redirects=False,
            )

        self.assertEqual(accepted_response.status_code, 303)
        self.assertEqual(
            accepted_response.headers["location"],
            "/items/7?reservation=acceptee",
        )
        self.assertEqual(rejected_response.status_code, 303)
        self.assertEqual(
            rejected_response.headers["location"],
            "/items/7?reservation=refusee",
        )
        accept.assert_called_once_with(41, access_token="signed-token")
        reject.assert_called_once_with(41, access_token="signed-token")

        accepted_mocks = self._detail_mocks(
            current_user={"id": 1, "display_name": "Alice"},
            reservations=[_reservation(41, "active")],
        )
        with (
            accepted_mocks[0],
            accepted_mocks[1],
            accepted_mocks[2],
            accepted_mocks[3],
            accepted_mocks[4],
        ):
            accepted_page = self.client.get(accepted_response.headers["location"])

        rejected_mocks = self._detail_mocks(
            current_user={"id": 1, "display_name": "Alice"},
            reservations=[_reservation(41, "refusee")],
        )
        with (
            rejected_mocks[0],
            rejected_mocks[1],
            rejected_mocks[2],
            rejected_mocks[3],
            rejected_mocks[4],
        ):
            rejected_page = self.client.get(rejected_response.headers["location"])

        self.assertIn("La réservation a été acceptée.", accepted_page.text)
        self.assertIn("La demande de réservation a été refusée.", rejected_page.text)

    def test_borrower_sees_pending_and_decided_status_without_owner_actions(self):
        self._authenticate()
        reservations = [
            _reservation(41, "en_attente"),
            _reservation(42, "active"),
            _reservation(43, "refusee"),
            _reservation(44, "annulee"),
            _reservation(45, "terminee"),
        ]
        mocks = self._detail_mocks(
            current_user={"id": 2, "display_name": "Bob"},
            reservations=reservations,
        )
        with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        for label in ("En attente", "Confirmée", "Refusée", "Annulée", "Terminée"):
            self.assertIn(f"<td>{label}</td>", response.text)
        self.assertRegex(
            response.text,
            r'<span class="profile-identity">\s*<span class="profile-avatar" aria-hidden="true">\s*B\s*</span>',
        )
        self.assertNotIn('action="/reservations/41/accept"', response.text)
        self.assertNotIn('action="/reservations/41/reject"', response.text)
        self.assertNotIn("<td>en_attente</td>", response.text)
        self.assertNotIn("<td>active</td>", response.text)

    def test_borrower_sees_lender_wait_message_after_pending_request(self):
        self._authenticate()
        mocks = self._detail_mocks(
            current_user={"id": 2, "display_name": "Bob"},
            reservations=[_reservation(41, "en_attente")],
        )
        with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
            response = self.client.get("/items/7?reservation=ok")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "La réservation est effectué. Attendez que Alice valide la réservation.",
            response.text,
        )
        self.assertNotIn("La réservation est confirmée.", response.text)

    def test_unrelated_user_does_not_see_reservation_identity(self):
        self._authenticate()
        mocks = self._detail_mocks(
            current_user={"id": 3, "display_name": "Charlie"},
            reservations=[],
        )
        with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Aucune réservation.", response.text)
        self.assertNotIn("Bob", response.text)
        self.assertNotIn("bob@example.com", response.text)

    def test_ac_02_2_acceptance_conflict_is_shown_without_success_redirect(self):
        self._authenticate()
        mocks = self._detail_mocks(
            current_user={"id": 1, "display_name": "Alice"},
            reservations=[_reservation(41, "en_attente")],
        )
        with (
            patch(
                "app.routers.reservations.api_client.accept_reservation",
                side_effect=ApiError(409, "Ce créneau est déjà réservé."),
            ),
            mocks[0],
            mocks[1],
            mocks[2],
            mocks[3],
            mocks[4],
        ):
            response = self.client.post(
                "/reservations/41/accept",
                data={"item_id": 7},
                follow_redirects=False,
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("Ce créneau est déjà réservé.", response.text)
        self.assertIn("<td>En attente</td>", response.text)
        self.assertNotIn("La réservation est confirmée.", response.text)


if __name__ == "__main__":
    unittest.main()
