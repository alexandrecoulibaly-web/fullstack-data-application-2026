import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.api_client import ApiClient, ApiError
from app.auth import COOKIE_JETON, COOKIE_SECURE
from app.main import app


class AuthFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_api_client_uses_token_per_request_without_sending_owner_id(self) -> None:
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            body = {"id": 7} if request.method == "POST" else []
            return httpx.Response(200, json=body, request=request)

        api = ApiClient("http://backend")
        api._http.close()
        api._http = httpx.Client(
            base_url="http://backend",
            transport=httpx.MockTransport(respond),
        )
        try:
            api.create_item(
                "Vélo",
                None,
                8.5,
                access_token="alice-token",
            )
            api.list_items()
            api.create_reservation(
                7,
                date(2027, 1, 1),
                date(2027, 1, 2),
                access_token="bob-token",
            )
            api.list_items()
        finally:
            api._http.close()

        self.assertEqual(requests[0].headers["Authorization"], "Bearer alice-token")
        self.assertNotIn("Authorization", requests[1].headers)
        self.assertNotIn("owner_id", json.loads(requests[0].content))
        self.assertEqual(requests[2].headers["Authorization"], "Bearer bob-token")
        self.assertNotIn("borrower_id", json.loads(requests[2].content))
        self.assertNotIn("Authorization", requests[3].headers)

    def test_api_client_uses_form_login_and_json_registration(self) -> None:
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                json={"access_token": "token"} if request.url.path == "/auth/login" else {},
                request=request,
            )

        api = ApiClient("http://backend")
        api._http.close()
        api._http = httpx.Client(
            base_url="http://backend",
            transport=httpx.MockTransport(respond),
        )
        try:
            api.login("alice@example.com", "test-password")
            api.register("alice@example.com", "test-password", "Alice")
        finally:
            api._http.close()

        self.assertIn(
            "application/x-www-form-urlencoded",
            requests[0].headers["Content-Type"],
        )
        self.assertEqual(
            parse_qs(requests[0].content.decode()),
            {"username": ["alice@example.com"], "password": ["test-password"]},
        )
        self.assertIn("application/json", requests[1].headers["Content-Type"])
        self.assertEqual(
            json.loads(requests[1].content),
            {
                "email": "alice@example.com",
                "password": "test-password",
                "display_name": "Alice",
            },
        )

    def test_login_sets_cookie_and_only_redirects_to_local_path(self) -> None:
        with patch(
            "app.routers.auth.api_client.login",
            return_value={"access_token": "signed-token", "expires_in": 120},
        ):
            response = self.client.post(
                "/connexion",
                data={
                    "email": "alice@example.com",
                    "password": "dont-render-this",
                    "suivant": "https://example.com",
                },
                follow_redirects=False,
            )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/items")
        self.assertEqual(self.client.cookies.get(COOKIE_JETON), "signed-token")
        cookie = response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=lax", cookie)
        self.assertIn("max-age=120", cookie)
        self.assertEqual("secure" in cookie, COOKIE_SECURE)

    def test_login_failure_keeps_email_but_never_renders_password(self) -> None:
        with patch(
            "app.routers.auth.api_client.login",
            side_effect=ApiError(401, "backend detail"),
        ):
            response = self.client.post(
                "/connexion",
                data={
                    "email": "alice@example.com",
                    "password": "dont-render-this",
                    "suivant": "/items",
                },
            )

        self.assertEqual(response.status_code, 401)
        self.assertIn("alice@example.com", response.text)
        self.assertNotIn("dont-render-this", response.text)
        self.assertIn("Email ou mot de passe incorrect.", response.text)

    def test_registration_redirects_to_login_after_success(self) -> None:
        with patch("app.routers.auth.api_client.register", return_value={"id": 3}):
            response = self.client.post(
                "/inscription",
                data={
                    "email": "alice@example.com",
                    "display_name": "Alice",
                    "password": "dont-render-this",
                },
                follow_redirects=False,
            )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/connexion?inscription=true")

    def test_registration_error_does_not_render_password(self) -> None:
        with patch(
            "app.routers.auth.api_client.register",
            side_effect=ApiError(409, "Cette adresse email est déjà utilisée"),
        ):
            response = self.client.post(
                "/inscription",
                data={
                    "email": "alice@example.com",
                    "display_name": "Alice",
                    "password": "dont-render-this",
                },
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("alice@example.com", response.text)
        self.assertNotIn("dont-render-this", response.text)

    def test_backend_401_clears_cookie_and_redirects_to_login(self) -> None:
        self.client.cookies.set(COOKIE_JETON, "expired-token")
        with patch(
            "app.routers.items.api_client.list_items",
            side_effect=ApiError(401, "unauthorized"),
        ):
            response = self.client.get("/items", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(
            parse_qs(urlsplit(response.headers["location"]).query),
            {"suivant": ["/items"]},
        )
        self.assertIn("max-age=0", response.headers["set-cookie"].lower())

    def test_anonymous_can_view_item_but_reservation_submission_returns_to_login(
        self,
    ) -> None:
        item = {
            "id": 7,
            "titre": "Vélo",
            "description": None,
            "tarif_jour": "8.50",
            "disponible": True,
            "owner": {"id": 1, "display_name": "Alice"},
        }
        with (
            patch("app.routers.items.api_client.get_item", return_value=item),
            patch("app.routers.items.api_client.get_item_reviews", return_value=[]),
        ):
            response = self.client.get("/items/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Réserver", response.text)

        with patch(
            "app.routers.reservations.api_client.create_reservation",
            side_effect=ApiError(401, "unauthorized"),
        ):
            response = self.client.post(
                "/items/7/reservations",
                data={"date_debut": "2027-01-01", "date_fin": "2027-01-02"},
                follow_redirects=False,
            )

        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["location"].startswith("/connexion"))
        self.assertEqual(
            parse_qs(urlsplit(response.headers["location"]).query),
            {"auth_required": ["true"]},
        )
        login_page = self.client.get(response.headers["location"])
        self.assertIn(
            "Connectez-vous d'abord avant toute action sur Gearshare.",
            login_page.text,
        )

    def test_logout_is_post_only_and_deletes_cookie(self) -> None:
        self.assertEqual(self.client.get("/deconnexion").status_code, 405)
        self.client.cookies.set(COOKIE_JETON, "signed-token")

        response = self.client.post("/deconnexion", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/items")
        self.assertIn("max-age=0", response.headers["set-cookie"].lower())


if __name__ == "__main__":
    unittest.main()
