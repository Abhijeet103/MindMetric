from django.test import TestCase
from django.urls import reverse


class CatalogTests(TestCase):
    def test_public_catalog_agrees_with_visible_practice_cards(self):
        response = self.client.get(reverse("pages:practice-catalog"))
        self.assertEqual(response.status_code, 200)
        cards = self.client.get("/practice/").context["assessments"]
        titles = [card["title"] for card in cards if card["can_open"]]
        self.assertIn("CCAT", titles)
        self.assertEqual(response.json(), {"tracks": titles, "count": len(titles)})
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.client.post(reverse("pages:practice-catalog")).status_code, 405)

    def test_public_read_declaration(self):
        response = self.client.get("/.well-known/harness-apis.json")
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")
        operation, = response.json()
        self.assertEqual(operation["path"], reverse("pages:practice-catalog"))
        self.assertEqual(operation["method"], "GET")
        self.assertFalse(operation["enabled"])
