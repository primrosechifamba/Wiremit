import json
import os
from datetime import timezone
from decimal import Decimal

import psycopg
from flask import Flask, g, request
from flask.json.provider import DefaultJSONProvider
from psycopg.rows import dict_row

from .money import CENT, calculate_fee

STATUSES = {"PENDING", "PAID", "FAILED", "CANCELLED"}
MAX_ID = 2_147_483_647


class DecimalJSONProvider(DefaultJSONProvider):
    def loads(self, value, **kwargs):
        # Read fractions directly from JSON without passing through float.
        kwargs.setdefault("parse_float", Decimal)
        return json.loads(value, **kwargs)


def create_app():
    app = Flask(__name__)
    app.json = DecimalJSONProvider(app)
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

    def db():
        if "db" not in g:
            g.db = psycopg.connect(
                app.config.get("DATABASE_URL", os.environ.get("DATABASE_URL", "")),
                connect_timeout=3,
                row_factory=dict_row,
            )
        return g.db

    @app.teardown_appcontext
    def close_connection(_error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    @app.errorhandler(psycopg.OperationalError)
    def database_unavailable(error):
        app.logger.warning("Database operation unavailable (%s)", type(error).__name__)
        return {"error": "Database unavailable"}, 503

    @app.get("/health")
    def health():
        db().execute("SELECT 1").fetchone()
        return {"status": "ok"}

    @app.post("/transfers")
    def create_transfer():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return {"error": "Send a JSON object"}, 400

        customer_id = body.get("customerId")
        recipient_id = body.get("recipientId")
        if not all(valid_id(value) for value in (customer_id, recipient_id)):
            return {"error": "customerId and recipientId must be positive integer IDs"}, 400

        amount = body.get("amount")
        if type(amount) not in (Decimal, int):
            return {"error": "amount must be a JSON number between 10.00 and 1000.00"}, 400
        amount = Decimal(amount)
        if not amount.is_finite() or not 10 <= amount <= 1000:
            return {"error": "amount must be between 10.00 and 1000.00 USD"}, 400
        if amount != amount.quantize(CENT):
            return {"error": "amount must be a whole number of cents"}, 400

        fee = calculate_fee(amount)
        connection = db()
        with connection.transaction():
            if connection.execute(
                "SELECT id FROM customers WHERE id = %s FOR KEY SHARE", (customer_id,)
            ).fetchone() is None:
                return {"error": "Customer does not exist"}, 400
            if connection.execute(
                """SELECT id FROM recipients WHERE customer_id = %s AND id = %s
                   FOR KEY SHARE""",
                (customer_id, recipient_id),
            ).fetchone() is None:
                return {"error": "Recipient does not belong to the customer"}, 400
            transfer = connection.execute(
                """INSERT INTO transfers (customer_id, recipient_id, amount, fee, total)
                   VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                (customer_id, recipient_id, amount, fee, amount + fee),
            ).fetchone()
        return serialize_transfer(transfer), 201, {"Location": f"/transfers/{transfer['id']}"}

    @app.get("/transfers/<int:transfer_id>")
    def get_transfer(transfer_id):
        transfer = None
        if valid_id(transfer_id):
            transfer = db().execute(
                "SELECT * FROM transfers WHERE id = %s", (transfer_id,)
            ).fetchone()
        if transfer is None:
            return {"error": "Transfer not found"}, 404
        return serialize_transfer(transfer)

    @app.patch("/transfers/<int:transfer_id>/cancel")
    def cancel_transfer(transfer_id):
        if not valid_id(transfer_id):
            return {"error": "Transfer not found"}, 404

        connection = db()
        with connection.transaction():
            transfer = connection.execute(
                """UPDATE transfers SET status = 'CANCELLED'
                   WHERE id = %s AND status = 'PENDING' RETURNING *""",
                (transfer_id,),
            ).fetchone()
            if transfer is None:
                if connection.execute(
                    "SELECT id FROM transfers WHERE id = %s", (transfer_id,)
                ).fetchone() is None:
                    return {"error": "Transfer not found"}, 404
                return {"error": "Only PENDING transfers can be cancelled"}, 409
        return serialize_transfer(transfer)

    @app.get("/customers/<int:customer_id>/transfers")
    def list_transfers(customer_id):
        status = request.args.get("status")
        if status is not None and status not in STATUSES:
            return {"error": "status must be PENDING, PAID, FAILED or CANCELLED"}, 400

        if not valid_id(customer_id) or db().execute(
            "SELECT id FROM customers WHERE id = %s", (customer_id,)
        ).fetchone() is None:
            return {"error": "Customer not found"}, 404

        query = "SELECT * FROM transfers WHERE customer_id = %s"
        params = (customer_id,)
        if status is not None:
            query += " AND status = %s"
            params += (status,)
        query += " ORDER BY created_at DESC, id DESC"
        return [serialize_transfer(row) for row in db().execute(query, params)]

    return app


def valid_id(value):
    return type(value) is int and 0 < value <= MAX_ID


def serialize_transfer(row):
    return {
        "id": row["id"],
        "customerId": row["customer_id"],
        "recipientId": row["recipient_id"],
        "amount": format(row["amount"], ".2f"),
        "fee": format(row["fee"], ".2f"),
        "total": format(row["total"], ".2f"),
        "status": row["status"],
        "createdAt": row["created_at"].astimezone(timezone.utc).isoformat(),
    }
