import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from wiremit.app import create_app

ROOT = Path(__file__).resolve().parents[1]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Run integration tests in an isolated schema in the configured database.
        conninfo = os.environ.get("DATABASE_URL", "")
        schema = "test_" + uuid4().hex
        with psycopg.connect(conninfo) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        cls.addClassCleanup(cls.drop_schema, conninfo, schema)

        test_conninfo = make_conninfo(conninfo, options=f"-c search_path={schema}")
        with psycopg.connect(test_conninfo) as connection:
            connection.execute((ROOT / "schema.sql").read_text())
        with psycopg.connect(test_conninfo, autocommit=True) as connection:
            connection.execute((ROOT / "seed.sql").read_text())

        cls.app = create_app()
        cls.app.config.update(TESTING=True, DATABASE_URL=test_conninfo)

    @staticmethod
    def drop_schema(conninfo, schema):
        with psycopg.connect(conninfo) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

    def setUp(self):
        self.client = self.app.test_client()

    def create_transfer(self):
        return self.client.post(
            "/transfers", json={"customerId": 1, "recipientId": 1, "amount": 100.50}
        )

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"status": "ok"})

    def test_database_unavailable(self):
        app = create_app()
        app.config["DATABASE_URL"] = "host=127.0.0.1 port=1"
        response = app.test_client().get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json, {"error": "Database unavailable"})

    def test_create_fetch_and_cancel(self):
        response = self.create_transfer()
        self.assertEqual(response.status_code, 201)
        transfer = response.json
        self.assertEqual(
            (transfer["amount"], transfer["fee"], transfer["total"], transfer["status"]),
            ("100.50", "3.02", "103.52", "PENDING"),
        )

        path = response.headers["Location"]
        self.assertEqual(self.client.get(path).json, transfer)
        cancelled = self.client.patch(path + "/cancel")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json["status"], "CANCELLED")
        self.assertEqual(self.client.get(path).json, cancelled.json)
        self.assertEqual(self.client.patch(path + "/cancel").status_code, 409)

    def test_invalid_transfers(self):
        valid = {"customerId": 1, "recipientId": 1, "amount": 100}
        for override, message in (
            ({"customerId": 99}, "Customer does not exist"),
            ({"recipientId": 3}, "Recipient does not belong"),
            ({"customerId": True}, "positive integer IDs"),
            ({"amount": "100"}, "JSON number"),
            ({"amount": 9.99}, "between"),
            ({"amount": 1000.01}, "between"),
            ({"amount": 10.001}, "whole number of cents"),
        ):
            with self.subTest(override=override):
                response = self.client.post("/transfers", json=valid | override)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.json["error"])

    def test_fraction_is_checked_before_rounding(self):
        response = self.client.post(
            "/transfers",
            data='{"customerId": 1, "recipientId": 1, "amount": 10.00000000000000001}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_listing_and_filter(self):
        path = "/customers/1/transfers"
        created = self.create_transfer().json
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json[0], created)
        paid = self.client.get(path + "?status=PAID")
        self.assertEqual(paid.status_code, 200)
        self.assertEqual([row["status"] for row in paid.json], ["PAID"])
        self.assertEqual(self.client.get(path + "?status=unknown").status_code, 400)
        self.assertEqual(self.client.get("/customers/3/transfers").json, [])
        self.assertEqual(self.client.get("/customers/99/transfers").status_code, 404)

    def test_missing_transfer(self):
        path = "/transfers/2147483647"
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.patch(path + "/cancel").status_code, 404)

    def test_concurrent_cancel(self):
        path = self.create_transfer().headers["Location"] + "/cancel"

        def cancel():
            return self.app.test_client().patch(path).status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _: cancel(), range(2)))
        self.assertEqual(sorted(outcomes), [200, 409])
