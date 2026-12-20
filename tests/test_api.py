import unittest

from httpx import ASGITransport, AsyncClient

from d2d.api import app


class WebTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost")
        self.addAsyncCleanup(self.client.aclose)

    async def test_example(self):
        for file in ("/", "/app.js", "/style.css"):
            self.assertEqual((await self.client.get(file)).status_code, 200)
        example = await self.client.get("/api/example")
        response = await self.client.post("/api/check", json=example.json())
        self.assertEqual(response.json()["pairs_checked"], 6)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("text", response.json())

    async def test_validation(self):
        for payload in ({"text": "a" * 5001}, {"text": "", "max_edits": 4}, {}):
            response = await self.client.post("/api/check", json=payload)
            self.assertEqual(response.status_code, 422)
        self.assertEqual((await self.client.get("/words.txt")).status_code, 404)
        external = await self.client.get("/", headers={"host": "example.com"})
        self.assertEqual(external.status_code, 400)
