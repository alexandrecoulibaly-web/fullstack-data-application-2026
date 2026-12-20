import json
import unittest
from urllib.parse import parse_qs, urlsplit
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


class FavoritesFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def _authenticate(self) -> None:
        self.client.cookies.set(COOKIE_JETON, "signed-token")

    def _detail_mocks(self, favorites: list[dict[str, object]]):
        return (
            patch("app.routers.items.api_client.get_item", return_value=ITEM),
            patch(
                "app.routers.items.api_client.get_item_reviews",
                return_value=EMPTY_REVIEWS,
            ),
            patch(
                "app.routers.items.api_client.get_me",
                return_value={"id": 2, "display_name": "Bob"},
            ),
            patch(
                "app.routers.items.api_client.list_reservations",
                return_value=[],
            ),
            patch(
                "app.routers.items.api_client.list_favorites",
                return_value=favorites,
            ),
        )

    def test_api_client_uses_token_for_favorite_operations_without_user_id(
        self,
    ) -> None:
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if request.method == "GET":
                return httpx.Response(200, json=[ITEM], request=request)
            if request.method == "POST":
                return httpx.Response(201, json=ITEM, request=request)
            return httpx.Response(204, request=request)

        api = ApiClient("http://backend")
        api._http.close()
        api._http = httpx.Client(
            base_url="http://backend",
            transport=httpx.MockTransport(respond),
        )
        try:
            api.list_favorites(access_token="alice-token")
            api.add_favorite(7, access_token="alice-token")
            api.remove_favorite(7, access_token="alice-token")
        finally:
            api._http.close()

        self.assertEqual(
            [(request.method, request.url.path) for request in requests],
            [
                ("GET", "/favorites"),
                ("POST", "/favorites/7"),
                ("DELETE", "/favorites/7"),
            ],
        )
        for request in requests:
            self.assertEqual(
                request.headers["Authorization"], "Bearer alice-token"
            )
            self.assertNotIn("user_id", request.url.params)
            if request.content:
                self.assertNotIn("user_id", json.loads(request.content))

    def test_item_list_shows_favorite_actions_only_for_authenticated_user(
        self,
    ) -> None:
        with (
            patch(
                "app.routers.items.api_client.list_items",
                return_value=[ITEM],
            ),
            patch(
                "app.routers.items.api_client.list_favorites",
                return_value=[ITEM],
            ) as list_favorites,
        ):
            anonymous_response = self.client.get("/items")
            list_favorites.assert_not_called()

            self._authenticate()
            authenticated_response = self.client.get("/items")

        self.assertEqual(anonymous_response.status_code, 200)
        self.assertNotIn('action="/favorites/7"', anonymous_response.text)
        self.assertNotIn('href="/favorites"', anonymous_response.text)
        self.assertEqual(authenticated_response.status_code, 200)
        self.assertIn("Dans vos favoris", authenticated_response.text)
        self.assertIn('action="/favorites/7/remove"', authenticated_response.text)
        list_favorites.assert_called_once_with(access_token="signed-token")

    def test_item_detail_renders_add_or_remove_action_from_favorite_state(
        self,
    ) -> None:
        self._authenticate()
        for favorites, expected_action in (
            ([], 'action="/favorites/7"'),
            ([ITEM], 'action="/favorites/7/remove"'),
        ):
            with self.subTest(favorites=bool(favorites)):
                mocks = self._detail_mocks(favorites)
                with mocks[0], mocks[1], mocks[2], mocks[3], mocks[4]:
                    response = self.client.get("/items/7")

                self.assertEqual(response.status_code, 200)
                self.assertIn(expected_action, response.text)

    def test_favorites_page_renders_items_and_empty_state(self) -> None:
        self._authenticate()
        with patch(
            "app.routers.favorites.api_client.list_favorites",
            side_effect=[[ITEM], []],
        ):
            populated_response = self.client.get("/favorites")
            empty_response = self.client.get("/favorites")

        self.assertEqual(populated_response.status_code, 200)
        self.assertIn("Vélo", populated_response.text)
        self.assertIn("Disponible", populated_response.text)
        self.assertIn('action="/favorites/7/remove"', populated_response.text)
        self.assertEqual(empty_response.status_code, 200)
        self.assertIn("Vous n'avez encore aucun favori.", empty_response.text)

    def test_favorite_posts_redirect_to_safe_local_page_and_show_api_errors(
        self,
    ) -> None:
        self._authenticate()
        with patch(
            "app.routers.favorites.api_client.add_favorite",
            return_value=ITEM,
        ) as add_favorite:
            response = self.client.post(
                "/favorites/7",
                data={"return_to": "/items/7"},
                follow_redirects=False,
            )
            unsafe_response = self.client.post(
                "/favorites/7",
                data={"return_to": "https://example.com"},
                follow_redirects=False,
            )

        with patch(
            "app.routers.favorites.api_client.remove_favorite",
            return_value=None,
        ) as remove_favorite:
            remove_response = self.client.post(
                "/favorites/7/remove",
                data={"return_to": "/favorites"},
                follow_redirects=False,
            )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/items/7?favori=ajoute")
        self.assertEqual(
            unsafe_response.headers["location"], "/items?favori=ajoute"
        )
        self.assertEqual(remove_response.status_code, 303)
        self.assertEqual(
            remove_response.headers["location"], "/favorites?favori=retire"
        )
        remove_favorite.assert_called_once_with(7, access_token="signed-token")
        self.assertEqual(
            add_favorite.call_args_list[0].args,
            (7,),
        )
        self.assertEqual(
            add_favorite.call_args_list[0].kwargs,
            {"access_token": "signed-token"},
        )

        detail_mocks = self._detail_mocks([])
        with (
            patch(
                "app.routers.favorites.api_client.add_favorite",
                side_effect=ApiError(409, "Cette annonce est déjà en favoris."),
            ),
            detail_mocks[0],
            detail_mocks[1],
            detail_mocks[2],
            detail_mocks[3],
            detail_mocks[4],
        ):
            error_response = self.client.post(
                "/favorites/7",
                data={"return_to": "/items/7"},
            )

        self.assertEqual(error_response.status_code, 409)
        self.assertIn("Cette annonce est déjà en favoris.", error_response.text)
        self.assertNotIn("Cette annonce a été ajoutée à vos favoris.", error_response.text)

    def test_anonymous_favorites_page_redirects_to_login(self) -> None:
        with patch(
            "app.routers.favorites.api_client.list_favorites",
            side_effect=ApiError(401, "unauthorized"),
        ) as list_favorites:
            response = self.client.get("/favorites", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(
            parse_qs(urlsplit(response.headers["location"]).query),
            {"auth_required": ["true"], "suivant": ["/favorites"]},
        )
        login_page = self.client.get(response.headers["location"])
        self.assertIn(
            "Connectez-vous d'abord avant toute action sur Gearshare.",
            login_page.text,
        )
        list_favorites.assert_called_once_with(access_token=None)


if __name__ == "__main__":
    unittest.main()
