import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.api_client import ApiClient, ApiError
from app.auth import COOKIE_JETON
from app.main import app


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

ACTIVE_RESERVATION = {
    "id": 41,
    "item_id": 7,
    "borrower_id": 2,
    "date_debut": "2027-01-01",
    "date_fin": "2027-01-02",
    "statut": "active",
}

COMPLETED_RESERVATION = {
    **ACTIVE_RESERVATION,
    "statut": "terminee",
}


class AvisFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def _authenticate(self) -> None:
        self.client.cookies.set(COOKIE_JETON, "signed-token")

    def _detail_mocks(
        self,
        *,
        current_user: dict[str, int],
        reservations: list[dict[str, object]],
        reviews: dict[str, object] = EMPTY_REVIEWS,
    ):
        return (
            patch("app.routers.items.api_client.get_item", return_value=ITEM),
            patch(
                "app.routers.items.api_client.get_item_reviews",
                return_value=reviews,
            ),
            patch(
                "app.routers.items.api_client.get_me",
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

    def test_api_client_uses_tokens_only_for_protected_review_calls(self) -> None:
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if request.url.path == "/items/7/reviews":
                body = EMPTY_REVIEWS
            elif request.url.path == "/auth/me":
                body = {"id": 2, "display_name": "Borrower"}
            elif request.url.path.endswith("/complete"):
                body = {"item_id": 7}
            else:
                body = {"reservation_id": 41}
            return httpx.Response(200, json=body, request=request)

        api = ApiClient("http://backend")
        api._http.close()
        api._http = httpx.Client(
            base_url="http://backend",
            transport=httpx.MockTransport(respond),
        )
        try:
            api.get_item_reviews(7)
            api.get_me(access_token="borrower-token")
            api.complete_reservation(41, access_token="owner-token")
            api.create_review(
                41,
                5,
                "Très bon matériel",
                access_token="borrower-token",
            )
        finally:
            api._http.close()

        self.assertNotIn("Authorization", requests[0].headers)
        self.assertEqual(
            requests[0].url.path,
            "/items/7/reviews",
        )
        self.assertEqual(
            requests[1].headers["Authorization"],
            "Bearer borrower-token",
        )
        self.assertEqual(
            requests[2].headers["Authorization"],
            "Bearer owner-token",
        )
        self.assertEqual(
            requests[3].headers["Authorization"],
            "Bearer borrower-token",
        )
        self.assertEqual(
            json.loads(requests[3].content),
            {"note": 5, "commentaire": "Très bon matériel"},
        )

    def test_ac_01_1_owner_can_complete_from_item_detail(self) -> None:
        self._authenticate()
        mocks = self._detail_mocks(
            current_user={"id": 1},
            reservations=[ACTIVE_RESERVATION],
        )
        with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn('action="/reservations/41/complete"', response.text)

    def test_ac_01_2_non_owner_cannot_complete_from_item_detail(self) -> None:
        self._authenticate()
        mocks = self._detail_mocks(
            current_user={"id": 3},
            reservations=[ACTIVE_RESERVATION],
        )
        with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('action="/reservations/41/complete"', response.text)

    def test_ac_02_1_borrower_can_review_completed_reservation_once(self) -> None:
        self._authenticate()
        reviews_with_reservation = {
            "avis_count": 1,
            "avis_average": 5.0,
            "avis": [
                {
                    "reservation_id": 41,
                    "note": 5,
                    "commentaire": "Très bien",
                    "created_at": "2026-12-17T00:00:00Z",
                    "display_name": "Borrower",
                }
            ],
        }
        with (
            patch("app.routers.items.api_client.get_item", return_value=ITEM),
            patch(
                "app.routers.items.api_client.get_item_reviews",
                side_effect=[EMPTY_REVIEWS, reviews_with_reservation],
            ),
            patch(
                "app.routers.items.api_client.get_me",
                return_value={"id": 2},
            ),
            patch(
                "app.routers.items.api_client.list_reservations",
                return_value=[COMPLETED_RESERVATION],
            ),
            patch(
                "app.routers.items.api_client.list_favorites",
                return_value=[],
            ),
        ):
            eligible_response = self.client.get("/items/7")
            reviewed_response = self.client.get("/items/7")

        self.assertIn('action="/reservations/41/reviews"', eligible_response.text)
        self.assertIn('min="1"', eligible_response.text)
        self.assertIn('max="5"', eligible_response.text)
        self.assertIn('step="1"', eligible_response.text)
        self.assertIn('maxlength="500"', eligible_response.text)
        self.assertNotIn('action="/reservations/41/reviews"', reviewed_response.text)

    def test_ac_03_1_item_detail_renders_review_summary_and_comments(self) -> None:
        reviews = {
            "avis_count": 1,
            "avis_average": 4.0,
            "avis": [
                {
                    "reservation_id": 41,
                    "note": 4,
                    "commentaire": "Très bon matériel",
                    "created_at": "2026-12-17T00:00:00Z",
                    "display_name": "Borrower",
                }
            ],
        }
        with (
            patch("app.routers.items.api_client.get_item", return_value=ITEM),
            patch(
                "app.routers.items.api_client.get_item_reviews",
                return_value=reviews,
            ) as get_reviews,
            patch("app.routers.items.api_client.get_me") as get_me,
            patch(
                "app.routers.items.api_client.list_reservations"
            ) as list_reservations,
        ):
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Moyenne : 4.0 / 5", response.text)
        self.assertIn("1 avis", response.text)
        self.assertIn("Très bon matériel", response.text)
        self.assertIn("Borrower", response.text)
        get_reviews.assert_called_once_with(7)
        get_me.assert_not_called()
        list_reservations.assert_not_called()

    def test_ac_03_2_item_detail_renders_empty_review_state(self) -> None:
        with (
            patch("app.routers.items.api_client.get_item", return_value=ITEM),
            patch(
                "app.routers.items.api_client.get_item_reviews",
                return_value=EMPTY_REVIEWS,
            ),
        ):
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn("0 avis", response.text)
        self.assertIn("Aucun avis pour le moment.", response.text)
        self.assertNotIn("Moyenne :", response.text)

    def test_closure_and_review_posts_redirect_and_use_protected_api_calls(self) -> None:
        self._authenticate()
        with (
            patch(
                "app.routers.reservations.api_client.complete_reservation",
                return_value={"item_id": 7},
            ) as complete,
            patch(
                "app.routers.reservations.api_client.create_review",
                return_value={"reservation_id": 41},
            ) as create_review,
        ):
            closure_response = self.client.post(
                "/reservations/41/complete",
                data={"item_id": 999},
                follow_redirects=False,
            )
            review_response = self.client.post(
                "/reservations/41/reviews",
                data={
                    "item_id": 7,
                    "note": 5,
                    "commentaire": "Très bon matériel",
                },
                follow_redirects=False,
            )

        self.assertEqual(closure_response.status_code, 303)
        self.assertEqual(
            closure_response.headers["location"],
            "/items/7?reservation=terminee",
        )
        complete.assert_called_once_with(41, access_token="signed-token")
        self.assertEqual(review_response.status_code, 303)
        self.assertEqual(review_response.headers["location"], "/items/7?avis=ok")
        create_review.assert_called_once_with(
            41,
            5,
            "Très bon matériel",
            access_token="signed-token",
        )

    def test_review_conflict_is_rendered_on_item_detail(self) -> None:
        self._authenticate()
        detail_mocks = self._detail_mocks(
            current_user={"id": 2},
            reservations=[COMPLETED_RESERVATION],
        )
        with (
            patch(
                "app.routers.reservations.api_client.create_review",
                side_effect=ApiError(409, "Un avis existe déjà"),
            ),
            detail_mocks[0],
            detail_mocks[1],
            detail_mocks[2],
            detail_mocks[3],
            detail_mocks[4],
        ):
            response = self.client.post(
                "/reservations/41/reviews",
                data={"item_id": 7, "note": 4, "commentaire": ""},
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("Un avis existe déjà", response.text)


if __name__ == "__main__":
    unittest.main()
