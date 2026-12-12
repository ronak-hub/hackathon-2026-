import os
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config

backend_dir = Path(__file__).resolve().parents[1]
test_database = backend_dir / "tests" / f"smoke-{uuid4().hex}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{test_database.as_posix()}"
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("ADMIN_PHONES", "9000000008,9000000009")
sys.path.insert(0, str(backend_dir))

command.upgrade(Config(str(backend_dir / "alembic.ini")), "head")

from app.db import SessionLocal, engine
from app.main import RATE_BUCKETS, app
from app.models import BankingGlossary, BankingGuide, TrainingResource, User
from app.worker import dispatch_due_notifications
from fastapi.testclient import TestClient


class ApiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.supplier = cls._login("9000000002", "shop_owner")
        cls.buyer = cls._login("9000000007", "customer")

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cleanup_test_database()

    @classmethod
    def _login(cls, phone: str, role: str) -> dict[str, str]:
        RATE_BUCKETS.clear()
        request = cls.client.post("/api/v1/auth/otp/request", json={"phone": phone})
        request.raise_for_status()
        response = cls.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": role})
        response.raise_for_status()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def set_session_cookies(self, refresh: str, csrf: str):
        self.client.cookies.set("refresh_token", refresh)
        self.client.cookies.set("csrf_token", csrf)

    def test_refresh_rotation_reuse_and_logout(self):
        phone = f"90000{uuid4().int % 100000:05d}"
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        login = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "customer"})
        login.raise_for_status()
        first_refresh = login.cookies["refresh_token"]
        first_csrf = login.json()["csrf_token"]
        first_access = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self.set_session_cookies(first_refresh, first_csrf)
        rotated = self.client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": first_csrf})
        rotated.raise_for_status()
        second_refresh = rotated.cookies["refresh_token"]
        second_csrf = rotated.json()["csrf_token"]
        self.assertNotEqual(first_refresh, second_refresh)
        self.set_session_cookies(first_refresh, first_csrf)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": first_csrf}).status_code, 401)
        self.set_session_cookies(second_refresh, second_csrf)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": second_csrf}).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/me", headers=first_access).status_code, 401)

    def test_logout_revokes_current_access_and_refresh(self):
        phone = f"90002{uuid4().int % 100000:05d}"
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        login = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "customer"})
        login.raise_for_status()
        csrf = login.json()["csrf_token"]
        refresh = login.cookies["refresh_token"]
        headers = {"Authorization": f"Bearer {login.json()['access_token']}", "X-CSRF-Token": csrf}
        self.set_session_cookies(refresh, csrf)
        logout = self.client.post("/api/v1/auth/logout", headers=headers)
        logout.raise_for_status()
        self.assertEqual(self.client.get("/api/v1/me", headers=headers).status_code, 401)
        self.set_session_cookies(refresh, csrf)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code, 401)

    def test_logout_all_revokes_all_sessions(self):
        phone = f"90003{uuid4().int % 100000:05d}"
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        login = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "customer"})
        login.raise_for_status()
        csrf = login.json()["csrf_token"]
        refresh = login.cookies["refresh_token"]
        headers = {"Authorization": f"Bearer {login.json()['access_token']}", "X-CSRF-Token": csrf}
        self.client.cookies.set("csrf_token", csrf)
        logout = self.client.post("/api/v1/auth/logout-all", headers=headers)
        logout.raise_for_status()
        self.assertEqual(self.client.get("/api/v1/me", headers=headers).status_code, 401)
        self.set_session_cookies(refresh, csrf)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code, 401)

    def test_role_cannot_be_changed_during_login(self):
        RATE_BUCKETS.clear()
        phone = f"90001{uuid4().int % 100000:05d}"
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        first = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "shop_owner"})
        first.raise_for_status()
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        denied = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "admin"})
        self.assertEqual(denied.status_code, 403)
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        denied = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "customer"})
        self.assertEqual(denied.status_code, 403)

    def test_admin_routes_reject_non_admins(self):
        requests = [
            ("patch", "/api/v1/admin/orgs/not-a-user/verify", None),
            ("get", "/api/v1/admin/waste/reports", None),
            ("patch", "/api/v1/admin/waste/reports/not-a-report", {"status": "reviewed"}),
            ("get", "/api/v1/admin/scam/reports", None),
            ("patch", "/api/v1/admin/scam/reports/not-a-report", {"status": "rejected"}),
            ("post", "/api/v1/admin/scam/alerts", {"title": "Scam warning", "body": "Never share a one-time passcode.", "region": "Pune"}),
            ("patch", "/api/v1/admin/vendors/not-a-vendor/verify", None),
        ]
        for method, path, payload in requests:
            response = self.client.request(method, path, headers=self.supplier, json=payload)
            self.assertEqual(response.status_code, 403, path)

    def test_otp_and_public_checker_rate_limits(self):
        RATE_BUCKETS.clear()
        phone = f"90005{uuid4().int % 100000:05d}"
        for _ in range(3):
            self.assertEqual(self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).status_code, 429)

        RATE_BUCKETS.clear()
        for _ in range(20):
            self.assertEqual(self.client.post("/api/v1/public/scam/check", json={"text": "urgent OTP request"}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/public/scam/check", json={"text": "urgent OTP request"}).status_code, 429)

    def test_otp_verification_locks_after_five_incorrect_codes(self):
        RATE_BUCKETS.clear()
        phone = f"90006{uuid4().int % 100000:05d}"
        self.client.post("/api/v1/auth/otp/request", json={"phone": phone}).raise_for_status()
        for _ in range(5):
            response = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000", "role": "customer"})
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["detail"], "Incorrect code")
        locked = self.client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "123456", "role": "customer"})
        self.assertEqual(locked.status_code, 400)
        self.assertEqual(locked.json()["detail"], "Code expired. Request a new one.")

    def test_worker_delivers_due_invoice_reminders_once_and_skips_paid_invoices(self):
        client = self.client.post(
            "/api/v1/invoices/clients",
            headers=self.supplier,
            json={"name": "Reminder customer"},
        )
        client.raise_for_status()
        invoice = self.client.post(
            "/api/v1/invoices",
            headers=self.supplier,
            json={
                "client_id": client.json()["id"],
                "number": f"REM-{uuid4().hex[:8]}",
                "due_date": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
                "subtotal": 100,
                "items": [{"description": "Order", "quantity": 1, "unit_price": 100}],
            },
        )
        invoice.raise_for_status()
        self.assertEqual(self.client.post(f"/api/v1/invoices/{invoice.json()['id']}/payments?amount=1", headers=self.supplier).status_code, 409)
        self.assertEqual(
            self.client.post(
                f"/api/v1/invoices/{invoice.json()['id']}/reminders",
                headers=self.supplier,
                json={
                    "scheduled_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
                    "message": "Draft invoices should not send reminders.",
                },
            ).status_code,
            409,
        )
        self.client.patch(
            f"/api/v1/invoices/{invoice.json()['id']}/status",
            headers=self.supplier,
            json={"status": "sent"},
        ).raise_for_status()
        reminder = self.client.post(
            f"/api/v1/invoices/{invoice.json()['id']}/reminders",
            headers=self.supplier,
            json={
                "scheduled_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
                "message": "Please review this invoice reminder.",
            },
        )
        reminder.raise_for_status()

        group = self.client.post(
            "/api/v1/groups",
            headers=self.supplier,
            json={"name": "Worker reminders", "area": "Deccan"},
        )
        group.raise_for_status()
        self.client.post(
            "/api/v1/groups/join",
            headers=self.buyer,
            json={"join_code": group.json()["join_code"]},
        ).raise_for_status()
        group_order = self.client.post(
            f"/api/v1/groups/{group.json()['id']}/orders",
            headers=self.supplier,
            json={
                "title": "Closing soon order",
                "min_total_qty": 5,
                "cutoff_at": (datetime.now(UTC) + timedelta(hours=12)).isoformat(),
            },
        )
        group_order.raise_for_status()
        job = self.client.post(
            "/api/v1/jobs",
            headers=self.supplier,
            json={
                "title": "Deadline soon job",
                "skills": ["packing"],
                "wage_min": 100,
                "wage_max": 200,
                "deadline": (datetime.now(UTC) + timedelta(hours=12)).isoformat(),
            },
        )
        self.assertEqual(job.status_code, 201, job.text)
        expiry_product = self.client.post(
            "/api/v1/inventory/products",
            headers=self.supplier,
            json={
                "name": f"Expiry digest test {uuid4().hex[:6]}",
                "category": "Dairy",
                "unit": "packs",
                "quantity": 2,
                "expiry_date": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                "is_food": True,
            },
        )
        expiry_product.raise_for_status()

        dispatched = dispatch_due_notifications()
        self.assertEqual(dispatched["invoice_reminders"], 1)
        self.assertEqual(dispatched["group_order_reminders"], 2)
        self.assertEqual(dispatched["job_deadline_reminders"], 1)
        self.assertGreaterEqual(dispatched["expiry_digests"], 1)
        again = dispatch_due_notifications()
        self.assertEqual(again["invoice_reminders"], 0)
        self.assertEqual(again["group_order_reminders"], 0)
        self.assertEqual(again["job_deadline_reminders"], 0)
        self.assertEqual(again["expiry_digests"], 0)
        reminders = self.client.get(
            f"/api/v1/invoices/{invoice.json()['id']}/reminders",
            headers=self.supplier,
        )
        reminders.raise_for_status()
        self.assertEqual(reminders.json()["items"][0]["status"], "sent")
        notifications = self.client.get("/api/v1/notifications", headers=self.supplier)
        notifications.raise_for_status()
        matching = [item for item in notifications.json()["items"] if item["data"].get("reminder_id") == reminder.json()["id"]]
        self.assertEqual(len(matching), 1)

        paid_invoice = self.client.post(
            "/api/v1/invoices",
            headers=self.supplier,
            json={
                "client_id": client.json()["id"],
                "number": f"PAID-{uuid4().hex[:8]}",
                "due_date": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
                "subtotal": 100,
                "items": [{"description": "Paid order", "quantity": 1, "unit_price": 100}],
            },
        )
        paid_invoice.raise_for_status()
        self.client.patch(
            f"/api/v1/invoices/{paid_invoice.json()['id']}/status",
            headers=self.supplier,
            json={"status": "sent"},
        ).raise_for_status()
        paid_reminder = self.client.post(
            f"/api/v1/invoices/{paid_invoice.json()['id']}/reminders",
            headers=self.supplier,
            json={
                "scheduled_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
                "message": "This reminder should be skipped after payment.",
            },
        )
        paid_reminder.raise_for_status()
        self.client.patch(
            f"/api/v1/invoices/{paid_invoice.json()['id']}/status",
            headers=self.supplier,
            json={"status": "sent"},
        ).raise_for_status()
        partial_payment = self.client.post(
            f"/api/v1/invoices/{paid_invoice.json()['id']}/payments?amount=40",
            headers=self.supplier,
        )
        partial_payment.raise_for_status()
        self.assertEqual(partial_payment.json()["invoice_status"], "partially_paid")
        invoice_balance = self.client.get(f"/api/v1/invoices/{paid_invoice.json()['id']}", headers=self.supplier)
        invoice_balance.raise_for_status()
        self.assertEqual(invoice_balance.json()["paid_amount"], 40)
        self.assertEqual(invoice_balance.json()["amount_due"], 60)
        self.assertEqual(self.client.post(f"/api/v1/invoices/{paid_invoice.json()['id']}/payments?amount=61", headers=self.supplier).status_code, 409)
        final_payment = self.client.post(
            f"/api/v1/invoices/{paid_invoice.json()['id']}/payments?amount=60",
            headers=self.supplier,
        )
        final_payment.raise_for_status()
        self.assertEqual(final_payment.json()["invoice_status"], "paid")
        self.assertEqual(self.client.post(f"/api/v1/invoices/{paid_invoice.json()['id']}/payments?amount=1", headers=self.supplier).status_code, 409)
        self.assertEqual(self.client.patch(f"/api/v1/invoices/{paid_invoice.json()['id']}/status", headers=self.supplier, json={"status": "sent"}).status_code, 409)
        self.assertEqual(
            self.client.post(
                f"/api/v1/invoices/{paid_invoice.json()['id']}/reminders",
                headers=self.supplier,
                json={
                    "scheduled_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                    "message": "Paid invoices should not accept reminders.",
                },
            ).status_code,
            409,
        )
        dispatch_due_notifications()
        paid_reminders = self.client.get(
            f"/api/v1/invoices/{paid_invoice.json()['id']}/reminders",
            headers=self.supplier,
        )
        paid_reminders.raise_for_status()
        self.assertEqual(paid_reminders.json()["items"][0]["status"], "cancelled")

    def test_health_and_inventory_sale(self):
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
        created = self.client.post(
            "/api/v1/inventory/products",
            headers=self.supplier,
            json={"name": "Test flour", "category": "Staples", "unit": "kg", "quantity": 4, "expiry_date": (datetime.now(UTC) + timedelta(days=30)).isoformat(), "reorder_level": 2, "cost_price": 20, "selling_price": 30},
        )
        created.raise_for_status()
        product_id = created.json()["id"]
        self.assertEqual(self.client.patch(f"/api/v1/inventory/products/{product_id}", headers=self.buyer, json={"name": "Stolen flour"}).status_code, 404)
        other_shop_owner = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.patch(f"/api/v1/inventory/products/{product_id}", headers=other_shop_owner, json={"name": "Stolen flour"}).status_code, 404)
        updated = self.client.patch(
            f"/api/v1/inventory/products/{product_id}",
            headers=self.supplier,
            json={"barcode": "123456789", "cost_price": 25},
        )
        updated.raise_for_status()
        self.assertEqual(updated.json()["barcode"], "123456789")
        self.assertEqual(updated.json()["cost_price"], 25)
        sale = self.client.post(
            "/api/v1/inventory/sales",
            headers=self.supplier,
            json={"items": [{"product_id": product_id, "quantity": 1}], "payment_mode": "cash"},
        )
        sale.raise_for_status()
        products = self.client.get("/api/v1/inventory/products", headers=self.supplier).json()["items"]
        product = next(item for item in products if item["id"] == product_id)
        self.assertEqual(product["quantity"], 3)
        summary = self.client.get("/api/v1/inventory/reports/summary", headers=self.supplier)
        summary.raise_for_status()
        self.assertGreaterEqual(summary.json()["product_count"], 1)
        self.assertGreaterEqual(summary.json()["stock_value"], 75)
        imported = self.client.post(
            "/api/v1/inventory/import/csv",
            headers=self.supplier,
            json={"rows": [{"name": "Imported rice", "category": "Staples", "unit": "kg", "quantity": 5, "reorder_level": 1, "cost_price": 40, "selling_price": 50}]},
        )
        imported.raise_for_status()
        self.assertEqual(imported.json()["total"], 1)
        delete = self.client.delete(f"/api/v1/inventory/products/{imported.json()['items'][0]['id']}", headers=self.supplier)
        self.assertEqual(delete.status_code, 204)
        bill = self.client.post(
            "/api/v1/inventory/bill-scan",
            headers=self.supplier,
            json={"ocr_text": "Fresh rice 5 kg 250"},
        )
        bill.raise_for_status()
        self.assertEqual(bill.json()["parsed_items"][0]["cost_price"], 50)
        confirmed = self.client.post(
            f"/api/v1/inventory/bill-scan/{bill.json()['id']}/confirm",
            headers=self.supplier,
            json={"items": [{"name": "Fresh rice", "quantity": 5, "unit": "kg", "cost_price": 50}]},
        )
        confirmed.raise_for_status()
        self.assertEqual(confirmed.json()["total"], 1)

    def test_cors_allows_frontend_csrf_headers(self):
        response = self.client.options(
            "/api/v1/auth/refresh",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type,x-csrf-token",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:3000")
        self.assertIn("x-csrf-token", response.headers["access-control-allow-headers"].lower())

    def test_notifications_are_persistent_and_user_scoped(self):
        created = self.client.post(
            "/api/v1/inventory/products",
            headers=self.supplier,
            json={
                "name": "Notification test dairy",
                "category": "Dairy",
                "unit": "packs",
                "quantity": 1,
                "reorder_level": 2,
                "expiry_date": (datetime.now(UTC) + timedelta(hours=12)).isoformat(),
            },
        )
        created.raise_for_status()
        product_id = created.json()["id"]

        first = self.client.get("/api/v1/notifications", headers=self.supplier)
        first.raise_for_status()
        product_notifications = [item for item in first.json()["items"] if item["data"].get("product_id") == product_id]
        self.assertEqual({item["type"] for item in product_notifications}, {"low_stock", "expiry_warning"})
        unread_before = first.json()["unread_count"]
        buyer_notifications = self.client.get("/api/v1/notifications", headers=self.buyer)
        buyer_notifications.raise_for_status()
        self.assertNotIn(product_id, [item["data"].get("product_id") for item in buyer_notifications.json()["items"]])

        again = self.client.get("/api/v1/notifications", headers=self.supplier)
        again.raise_for_status()
        repeated_notifications = [item for item in again.json()["items"] if item["data"].get("product_id") == product_id]
        self.assertEqual({item["id"] for item in repeated_notifications}, {item["id"] for item in product_notifications})

        low_stock = next(item for item in product_notifications if item["type"] == "low_stock")
        marked = self.client.patch(f"/api/v1/notifications/{low_stock['id']}/read", headers=self.supplier)
        marked.raise_for_status()
        self.assertIsNotNone(marked.json()["read_at"])
        self.assertEqual(self.client.patch(f"/api/v1/notifications/{low_stock['id']}/read", headers=self.buyer).status_code, 404)
        after = self.client.get("/api/v1/notifications", headers=self.supplier)
        after.raise_for_status()
        self.assertEqual(after.json()["unread_count"], unread_before - 1)
        unread = self.client.get("/api/v1/notifications", headers=self.supplier, params={"unread_only": True})
        unread.raise_for_status()
        self.assertNotIn(low_stock["id"], [item["id"] for item in unread.json()["items"]])

    def test_inventory_expiry_wastage_and_listing_handoff(self):
        now = datetime.now(UTC)
        created = self.client.post(
            "/api/v1/inventory/products",
            headers=self.supplier,
            json={"name": "Fresh yogurt", "category": "Dairy", "unit": "tubs", "quantity": 2, "expiry_date": (now + timedelta(days=10)).isoformat(), "reorder_level": 3, "is_food": True},
        )
        created.raise_for_status()
        product = created.json()
        later_batch_id = product["batches"][0]["id"]
        received = self.client.post(
            f"/api/v1/inventory/products/{product['id']}/batches",
            headers=self.supplier,
            json={"quantity": 2, "expiry_date": (now + timedelta(days=2)).isoformat()},
        )
        received.raise_for_status()
        first_batch_id = received.json()["batches"][0]["id"]
        self.client.post("/api/v1/inventory/sales", headers=self.supplier, json={"items": [{"product_id": product["id"], "quantity": 1}]}).raise_for_status()
        products = self.client.get("/api/v1/inventory/products", headers=self.supplier).json()["items"]
        product_after_sale = next(item for item in products if item["id"] == product["id"])
        batches = {batch["id"]: batch for batch in product_after_sale["batches"]}
        self.assertEqual(batches[first_batch_id]["quantity"], 1)
        self.assertEqual(batches[later_batch_id]["quantity"], 2)
        opened = self.client.post(
            "/api/v1/inventory/products",
            headers=self.supplier,
            json={
                "name": "Opened milk",
                "category": "Dairy",
                "unit": "litres",
                "quantity": 1,
                "expiry_date": (now + timedelta(days=10)).isoformat(),
                "storage_type": "chilled",
                "opened_on": (now - timedelta(days=4)).isoformat(),
                "opened_shelf_life_days": 3,
            },
        )
        opened.raise_for_status()
        dashboard = self.client.get("/api/v1/expiry/dashboard", headers=self.supplier)
        dashboard.raise_for_status()
        opened_row = next(item for item in dashboard.json()["items"] if item["product"] == "Opened milk")
        self.assertEqual(opened_row["priority"], "red")
        self.assertEqual(opened_row["storage_type"], "chilled")
        rule = self.client.put(
            "/api/v1/expiry/rules/Dairy",
            headers=self.supplier,
            json={"warning_days": 5, "use_today_days": 1, "opened_shelf_life_days": 3},
        )
        rule.raise_for_status()
        self.assertEqual(rule.json()["warning_days"], 5)
        first_digest = self.client.get("/api/v1/expiry/digest", headers=self.supplier)
        first_digest.raise_for_status()
        second_digest = self.client.get("/api/v1/expiry/digest", headers=self.supplier)
        second_digest.raise_for_status()
        self.assertEqual(first_digest.json()["items"], second_digest.json()["items"])
        self.client.post("/api/v1/inventory/wastage", headers=self.supplier, json={"product_id": product["id"], "quantity": 0.5, "reason": "spoiled", "value_lost": 20}).raise_for_status()
        suggestions = self.client.get(f"/api/v1/expiry/suggestions/{first_batch_id}", headers=self.supplier)
        suggestions.raise_for_status()
        self.assertIn("suggestions", suggestions.json())
        self.assertEqual(self.client.get(f"/api/v1/expiry/suggestions/{first_batch_id}", headers=self.buyer).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/expiry/batches/{first_batch_id}/to-listing", headers=self.buyer).status_code, 404)
        other_shop_owner = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.get(f"/api/v1/expiry/suggestions/{first_batch_id}", headers=other_shop_owner).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/expiry/batches/{first_batch_id}/to-listing", headers=other_shop_owner).status_code, 404)
        report = self.client.get("/api/v1/expiry/reports/waste", headers=self.supplier, params={"month": now.strftime("%Y-%m")})
        report.raise_for_status()
        self.assertEqual(report.json()["log_count"], 1)
        self.assertEqual(report.json()["value_lost"], 20)
        alerts = self.client.get("/api/v1/inventory/alerts", headers=self.supplier).json()["items"]
        self.assertTrue(any(alert["type"] == "low_stock" and alert["product_id"] == product["id"] for alert in alerts))
        expiry = self.client.get("/api/v1/expiry/dashboard", headers=self.supplier).json()["items"]
        self.assertTrue(any(row["batch_id"] == first_batch_id and row["priority"] == "orange" for row in expiry))
        draft = self.client.post(f"/api/v1/expiry/batches/{first_batch_id}/to-listing", headers=self.supplier)
        draft.raise_for_status()
        self.assertEqual(draft.json()["status"], "draft")
        self.assertEqual(draft.json()["source_ref_id"], first_batch_id)
        published = self.client.patch(f"/api/v1/waste/listings/{draft.json()['id']}?status=active", headers=self.supplier)
        published.raise_for_status()
        self.assertEqual(published.json()["status"], "active")
        self.assertEqual(self.client.patch(f"/api/v1/waste/listings/{draft.json()['id']}?status=unknown", headers=self.supplier).status_code, 422)
        products = self.client.get("/api/v1/inventory/products", headers=self.supplier).json()["items"]
        product_after_publish = next(item for item in products if item["id"] == product["id"])
        self.assertEqual(product_after_publish["quantity"], 2)
        cancelled = self.client.patch(f"/api/v1/waste/listings/{draft.json()['id']}?status=cancelled", headers=self.supplier)
        cancelled.raise_for_status()
        products = self.client.get("/api/v1/inventory/products", headers=self.supplier).json()["items"]
        product_after_cancel = next(item for item in products if item["id"] == product["id"])
        self.assertEqual(product_after_cancel["quantity"], 2.5)

    def test_sales_reject_expired_stock(self):
        expired = self.client.post(
            "/api/v1/inventory/products",
            headers=self.supplier,
            json={"name": "Expired cream", "category": "Dairy", "unit": "tubs", "quantity": 2, "expiry_date": (datetime.now(UTC) - timedelta(days=1)).isoformat(), "is_food": True},
        )
        expired.raise_for_status()
        response = self.client.post("/api/v1/inventory/sales", headers=self.supplier, json={"items": [{"product_id": expired.json()["id"], "quantity": 1}]})
        self.assertEqual(response.status_code, 409)

    def test_marketplace_lifecycle_and_impact(self):
        org_phone = f"90004{uuid4().int % 100000:05d}"
        org_headers = self._login(org_phone, "org_buyer")
        with SessionLocal() as db:
            supplier_user = db.query(User).filter(User.phone == "9000000002").one()
            supplier_user.is_verified = True
            db.commit()
        with SessionLocal() as db:
            org_user = db.query(User).filter(User.phone == org_phone).one()
            org_user.is_verified = True
            db.commit()
        empty_org_workspace = self.client.get("/api/v1/waste/org/me", headers=org_headers)
        empty_org_workspace.raise_for_status()
        self.assertIsNone(empty_org_workspace.json()["profile"])
        self.assertIsNone(empty_org_workspace.json()["preferences"])
        self.client.put("/api/v1/waste/org/profile", headers=org_headers, json={"org_name": "Pune Food Reuse", "org_type": "food_bank", "lat": 18.5204, "lng": 73.8567, "pickup_radius_km": 5}).raise_for_status()
        self.client.put("/api/v1/waste/org/preferences", headers=org_headers, json={"categories": ["Food surplus"], "min_quantity": 1, "max_quantity": 10, "vehicle_capacity_kg": 8, "pickup_days": ["Friday"]}).raise_for_status()
        org_workspace = self.client.get("/api/v1/waste/org/me", headers=org_headers)
        org_workspace.raise_for_status()
        self.assertEqual(org_workspace.json()["profile"]["org_name"], "Pune Food Reuse")
        self.assertEqual(org_workspace.json()["preferences"]["pickup_days"], ["Friday"])
        self.assertEqual(self.client.get("/api/v1/waste/org/me", headers=self.buyer).status_code, 403)
        created = self.client.post(
            "/api/v1/waste/listings",
            headers=self.supplier,
            json={"title": "Test fresh bakery surplus", "category": "Food surplus", "quantity": 2.5, "unit": "kg", "available_until": (datetime.now(UTC) + timedelta(days=1)).isoformat(), "lat": 18.5205, "lng": 73.8568, "recurrence": "weekly", "next_publish_at": (datetime.now(UTC) + timedelta(days=2)).isoformat()},
        )
        created.raise_for_status()
        listing_id = created.json()["id"]
        other_supplier = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        other_org = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "org_buyer")
        repeated = self.client.post(f"/api/v1/waste/listings/{listing_id}/repeat", headers=self.supplier)
        repeated.raise_for_status()
        self.assertEqual(repeated.json()["recurrence"], "weekly")
        self.assertEqual(repeated.json()["status"], "draft")
        self.assertEqual(self.client.patch(f"/api/v1/waste/listings/{listing_id}", headers=other_supplier, params={"status": "cancelled"}).status_code, 403)
        matches = self.client.get("/api/v1/waste/matches/me", headers=org_headers)
        matches.raise_for_status()
        matching_listing = next(item for item in matches.json()["items"] if item["id"] == listing_id)
        self.assertGreaterEqual(matching_listing["score"], 90)
        self.assertTrue(any("Within" in reason for reason in matching_listing["reasons"]))
        far = self.client.post("/api/v1/waste/listings", headers=self.supplier, json={"title": "Far bakery surplus", "category": "Food surplus", "quantity": 3, "unit": "kg", "available_until": (datetime.now(UTC) + timedelta(days=1)).isoformat(), "lat": 19.076, "lng": 72.8777})
        far.raise_for_status()
        nearby = self.client.get("/api/v1/waste/listings?lat=18.5204&lng=73.8567&radius_km=5")
        nearby.raise_for_status()
        self.assertIn(listing_id, [item["id"] for item in nearby.json()["items"]])
        self.assertNotIn(far.json()["id"], [item["id"] for item in nearby.json()["items"]])
        verified = self.client.get("/api/v1/waste/listings?verified_only=true")
        verified.raise_for_status()
        self.assertIn(listing_id, [item["id"] for item in verified.json()["items"]])
        self.assertEqual(self.client.post(f"/api/v1/waste/listings/{listing_id}/requests", headers=self.buyer, json={"quantity": 1}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/waste/listings/{listing_id}", headers=self.buyer, params={"status": "cancelled"}).status_code, 403)
        requested = self.client.post(
            f"/api/v1/waste/listings/{listing_id}/requests",
            headers=org_headers,
            json={"quantity": 2, "message": "Available for pickup"},
        )
        requested.raise_for_status()
        request_id = requested.json()["id"]
        pickup_code = requested.json()["pickup_code"]
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=other_org, json={"status": "withdrawn"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=self.supplier, json={"status": "picked_up"}).status_code, 409)
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=org_headers, json={"status": "accepted"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=self.supplier, json={"status": "withdrawn"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=self.supplier, json={"status": "accepted"}).status_code, 200)
        self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=self.supplier, json={"status": "pickup_scheduled", "pickup_slot": (datetime.now(UTC) + timedelta(hours=2)).isoformat()}).raise_for_status()
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=org_headers, json={"status": "picked_up", "pickup_code": "0000"}).status_code, 422)
        buyer_pickup = self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=org_headers, json={"status": "picked_up", "pickup_code": pickup_code})
        buyer_pickup.raise_for_status()
        self.assertEqual(buyer_pickup.json()["status"], "picked_up")
        supplier_pickup = self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=self.supplier, json={"status": "picked_up", "pickup_code": pickup_code})
        supplier_pickup.raise_for_status()
        self.assertEqual(supplier_pickup.json()["status"], "completed")
        self.assertEqual(self.client.patch(f"/api/v1/waste/requests/{request_id}", headers=org_headers, json={"status": "withdrawn"}).status_code, 409)
        self.client.post(f"/api/v1/waste/requests/{request_id}/messages", headers=org_headers, json={"body": "We are on our way"}).raise_for_status()
        self.assertEqual(self.client.get(f"/api/v1/waste/requests/{request_id}/messages", headers=self.supplier).json()["total"], 1)
        self.client.post(f"/api/v1/waste/requests/{request_id}/rating", headers=org_headers, json={"stars": 5, "tags": ["on-time"]}).raise_for_status()
        self.client.post(f"/api/v1/waste/requests/{request_id}/rating", headers=self.supplier, json={"stars": 5, "tags": ["quantity-accurate"]}).raise_for_status()
        impact = self.client.get("/api/v1/waste/impact/me", headers=self.supplier)
        impact.raise_for_status()
        self.assertGreaterEqual(impact.json()["kg_diverted_estimate"], 2)

    def test_p1_and_p2_module_lifecycle(self):
        vendor = self.client.post(
            "/api/v1/vendors",
            headers=self.supplier,
            json={
                "name": "Pune Repair Works",
                "category": "Repair",
                "description": "Mobile repair",
                "phone": "+919000001111",
                "lat": 18.5204,
                "lng": 73.8567,
                "services": ["Mobile repair"],
                "price_min": 100,
                "price_max": 1500,
                "area": "Deccan",
                "radius_km": 5,
                "languages": ["English", "Hindi"],
                "is_open": True,
            },
        )
        vendor.raise_for_status()
        vendor_id = vendor.json()["id"]
        self.assertEqual(vendor.json()["services"], ["Mobile repair"])
        self.assertEqual(self.client.patch(f"/api/v1/vendors/{vendor_id}", headers=self.buyer, json={"name": "Hijacked vendor"}).status_code, 403)
        other_vendor = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.patch(f"/api/v1/vendors/{vendor_id}", headers=other_vendor, json={"name": "Hijacked vendor"}).status_code, 403)
        verify_request = self.client.post(f"/api/v1/vendors/{vendor_id}/verify-request", headers=self.supplier, json={"proof_ref": "local-proof-001"})
        verify_request.raise_for_status()
        admin_headers = self._login("9000000008", "admin")
        verified = self.client.patch(f"/api/v1/admin/vendors/{vendor_id}/verify", headers=admin_headers)
        verified.raise_for_status()
        self.assertEqual(verified.json()["verified_level"], "admin_verified")
        search = self.client.get("/api/v1/vendors", params={"verified_only": "true", "lat": "18.5204", "lng": "73.8567", "radius_km": "5", "sort": "distance"})
        search.raise_for_status()
        self.assertIn(vendor_id, [item["id"] for item in search.json()["items"]])
        favourite = self.client.post(f"/api/v1/vendors/{vendor_id}/favourite", headers=self.buyer)
        favourite.raise_for_status()
        self.assertTrue(favourite.json()["favourited"])
        lead = self.client.post(f"/api/v1/vendors/{vendor_id}/lead", headers=self.buyer, json={"lead_type": "call"})
        lead.raise_for_status()
        dashboard = self.client.get("/api/v1/vendors/mine/dashboard", headers=self.supplier)
        dashboard.raise_for_status()
        self.assertEqual(dashboard.json()["items"][0]["lead_count"], 1)
        self.assertEqual(dashboard.json()["items"][0]["favourite_count"], 1)
        self.assertEqual(self.client.post(f"/api/v1/vendors/{vendor_id}/reviews", headers=self.buyer, json={"stars": 5, "comment": "Quick service"}).status_code, 201)

        cash = self.client.post("/api/v1/cashflow/transactions", headers=self.supplier, json={"type": "income", "amount": 500, "category": "sales", "mode": "upi"})
        cash.raise_for_status()
        cash_list = self.client.get("/api/v1/cashflow/transactions", headers=self.supplier)
        cash_list.raise_for_status()
        self.assertGreaterEqual(cash_list.json()["income"], 500)
        other_cash = self.client.get("/api/v1/cashflow/transactions", headers=self.buyer)
        other_cash.raise_for_status()
        self.assertEqual(other_cash.json()["items"], [])
        other_cash_owner = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        private_cash = self.client.get("/api/v1/cashflow/transactions", headers=other_cash_owner)
        private_cash.raise_for_status()
        self.assertEqual(private_cash.json()["items"], [])
        account = self.client.post("/api/v1/cashflow/accounts", headers=self.supplier, json={"name": "Main bank", "type": "bank", "opening_balance": 1000})
        account.raise_for_status()
        other_accounts = self.client.get("/api/v1/cashflow/accounts", headers=other_cash_owner)
        other_accounts.raise_for_status()
        self.assertEqual(other_accounts.json()["items"], [])
        recurring = self.client.post(
            "/api/v1/cashflow/recurring",
            headers=self.supplier,
            json={"name": "Shop rent", "type": "expense", "amount": 100, "category": "rent", "next_due": (datetime.now(UTC) + timedelta(days=2)).isoformat(), "frequency_days": 30},
        )
        recurring.raise_for_status()
        forecast = self.client.get("/api/v1/cashflow/forecast", headers=self.supplier, params={"days": 30})
        forecast.raise_for_status()
        self.assertEqual(forecast.json()["days"], 30)
        self.assertGreaterEqual(forecast.json()["opening_balance"], 1500)
        summary = self.client.get("/api/v1/cashflow/summary", headers=self.supplier)
        summary.raise_for_status()
        self.assertEqual(summary.json()["recurring_count"], 1)

        client = self.client.post("/api/v1/invoices/clients", headers=self.supplier, json={"name": "Local Cafe", "phone": "+919000002222", "address": "Deccan", "gstin": "27ABCDE1234F1Z5"})
        client.raise_for_status()
        invoice = self.client.post(
            "/api/v1/invoices",
            headers=self.supplier,
            json={
                "client_id": client.json()["id"],
                "number": "INV-001",
                "due_date": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
                "subtotal": 1000,
                "tax": 100,
                "discount": 50,
                "notes": "Thank you for your business.",
                "items": [{"description": "Rice bags", "quantity": 2, "unit": "bags", "unit_price": 500}],
            },
        )
        invoice.raise_for_status()
        self.assertEqual(self.client.patch(f"/api/v1/invoices/{invoice.json()['id']}/status", headers=self.supplier, json={"status": "unknown"}).status_code, 422)
        self.assertEqual(self.client.patch(f"/api/v1/invoices/{invoice.json()['id']}/status", headers=self.supplier, json={"status": "paid"}).status_code, 409)
        self.assertEqual(self.client.get(f"/api/v1/invoices/{invoice.json()['id']}", headers=self.buyer).status_code, 404)
        self.assertEqual(self.client.patch(f"/api/v1/invoices/{invoice.json()['id']}/status", headers=self.buyer, json={"status": "paid"}).status_code, 404)
        other_invoice_owner = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.get(f"/api/v1/invoices/{invoice.json()['id']}", headers=other_invoice_owner).status_code, 404)
        self.assertEqual(self.client.patch(f"/api/v1/invoices/{invoice.json()['id']}/status", headers=other_invoice_owner, json={"status": "paid"}).status_code, 404)
        self.assertEqual(invoice.json()["items"][0]["line_total"], 1000)
        public_invoice = self.client.get(f"/api/v1/public/invoices/{invoice.json()['public_token']}")
        public_invoice.raise_for_status()
        self.assertEqual(public_invoice.json()["number"], "INV-001")
        status = self.client.patch(f"/api/v1/invoices/{invoice.json()['id']}/status", headers=self.supplier, json={"status": "sent"})
        status.raise_for_status()
        reminder = self.client.post(
            f"/api/v1/invoices/{invoice.json()['id']}/reminders",
            headers=self.supplier,
            json={"scheduled_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(), "tone": "friendly", "message": "Friendly payment reminder"},
        )
        reminder.raise_for_status()
        aging = self.client.get("/api/v1/invoices/aging/summary", headers=self.supplier)
        aging.raise_for_status()
        paid = self.client.post(f"/api/v1/invoices/{invoice.json()['id']}/payments?amount=1050", headers=self.supplier)
        paid.raise_for_status()
        self.assertTrue(paid.json()["mock"])

        high_pack = self.client.post("/api/v1/prices", headers=self.supplier, json={"item_name": "Test atta", "pack_size": 5, "pack_unit": "kg", "price": 250, "seller_name": "North Shop"})
        high_pack.raise_for_status()
        low_pack = self.client.post("/api/v1/prices", headers=self.supplier, json={"item_name": "Test atta", "pack_size": 1, "pack_unit": "kg", "price": 48, "seller_name": "South Shop"})
        low_pack.raise_for_status()
        prices = self.client.get("/api/v1/prices/search?q=Test atta&sort=unit_price")
        prices.raise_for_status()
        self.assertLess(prices.json()["items"][0]["unit_price"], prices.json()["items"][-1]["unit_price"])
        history = self.client.get(f"/api/v1/prices/items/{prices.json()['items'][0]['item_id']}/history")
        history.raise_for_status()
        self.assertEqual(history.json()["total"], 2)
        basket = self.client.post("/api/v1/prices/basket/compare", json={"items": [{"item_name": "Test atta", "quantity": 1}]})
        basket.raise_for_status()
        self.assertEqual(basket.json()["split_shop_total"], 48)
        self.assertEqual(basket.json()["single_shop"]["seller"], "South Shop")

        group = self.client.post("/api/v1/groups", headers=self.supplier, json={"name": "Lane 14 Cooperative", "area": "Deccan"})
        group.raise_for_status()
        join = self.client.post("/api/v1/groups/join", headers=self.buyer, json={"join_code": group.json()["join_code"]})
        join.raise_for_status()
        member_two = self._login("9000000010", "customer")
        member_three = self._login("9000000011", "customer")
        self.client.post("/api/v1/groups/join", headers=member_two, json={"join_code": group.json()["join_code"]}).raise_for_status()
        self.client.post("/api/v1/groups/join", headers=member_three, json={"join_code": group.json()["join_code"]}).raise_for_status()
        order = self.client.post(
            f"/api/v1/groups/{group.json()['id']}/orders",
            headers=self.supplier,
            json={
                "title": "Staples pool",
                "min_total_qty": 5,
                "cutoff_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
                "delivery_fee": 30,
                "tiers": [{"min_qty": 5, "unit_price": 48}, {"min_qty": 10, "unit_price": 45}],
            },
        )
        order.raise_for_status()
        item = self.client.post(f"/api/v1/group-orders/{order.json()['id']}/items", headers=self.buyer, json={"item_name": "Rice", "quantity": 6, "unit_price": 48})
        item.raise_for_status()
        self.assertEqual(item.json()["order_status"], "open")
        self.client.post(f"/api/v1/group-orders/{order.json()['id']}/items", headers=member_two, json={"item_name": "Rice", "quantity": 2, "unit_price": 48}).raise_for_status()
        self.client.post(f"/api/v1/group-orders/{order.json()['id']}/items", headers=member_three, json={"item_name": "Rice", "quantity": 2, "unit_price": 48}).raise_for_status()
        summary = self.client.get(f"/api/v1/group-orders/{order.json()['id']}/summary", headers=self.buyer)
        summary.raise_for_status()
        self.assertEqual(summary.json()["total_quantity"], 10)
        self.assertEqual(summary.json()["effective_unit_price"], 45)
        self.assertEqual(len(summary.json()["members"]), 3)
        order_detail = self.client.get(f"/api/v1/group-orders/{order.json()['id']}", headers=self.supplier)
        order_detail.raise_for_status()
        self.assertTrue(order_detail.json()["can_manage"])
        outsider = self._login("9000000013", "customer")
        self.assertEqual(self.client.get(f"/api/v1/group-orders/{order.json()['id']}", headers=outsider).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.buyer, json={"status": "locked"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "unknown"}).status_code, 422)
        self.assertEqual(self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "ordered"}).status_code, 409)
        below_moq = self.client.post(
            f"/api/v1/groups/{group.json()['id']}/orders",
            headers=self.supplier,
            json={
                "title": "MOQ edge case",
                "min_total_qty": 100,
                "cutoff_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            },
        )
        below_moq.raise_for_status()
        self.client.patch(f"/api/v1/group-orders/{below_moq.json()['id']}/status", headers=self.supplier, json={"status": "locked"}).raise_for_status()
        self.assertEqual(self.client.patch(f"/api/v1/group-orders/{below_moq.json()['id']}/status", headers=self.supplier, json={"status": "confirmed"}).status_code, 409)
        cancelled_order = self.client.patch(f"/api/v1/group-orders/{below_moq.json()['id']}/status", headers=self.supplier, json={"status": "cancelled"})
        cancelled_order.raise_for_status()
        self.assertEqual(cancelled_order.json()["status"], "cancelled")
        self.assertEqual(self.client.patch(f"/api/v1/group-orders/{below_moq.json()['id']}/status", headers=self.supplier, json={"status": "confirmed"}).status_code, 409)
        locked_order = self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "locked"})
        locked_order.raise_for_status()
        self.assertEqual(locked_order.json()["status"], "locked")
        confirmed_order = self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "confirmed"})
        confirmed_order.raise_for_status()
        self.assertEqual(confirmed_order.json()["status"], "confirmed")
        payment = self.client.post(f"/api/v1/group-orders/{order.json()['id']}/payments/mock", headers=self.buyer, json={"amount": 280})
        payment.raise_for_status()
        self.assertTrue(payment.json()["mock"])
        ordered_order = self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "ordered"})
        ordered_order.raise_for_status()
        self.assertEqual(ordered_order.json()["status"], "ordered")
        delivered_order = self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "delivered"})
        delivered_order.raise_for_status()
        self.assertEqual(delivered_order.json()["status"], "delivered")
        closed_order = self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "closed"})
        closed_order.raise_for_status()
        self.assertEqual(closed_order.json()["status"], "closed")
        self.assertEqual(self.client.patch(f"/api/v1/group-orders/{order.json()['id']}/status", headers=self.supplier, json={"status": "locked"}).status_code, 409)

        job = self.client.post(
            "/api/v1/jobs",
            headers=self.supplier,
            json={"title": "Bakery helper", "skills": ["packing", "hygiene"], "wage_min": 14000, "wage_max": 18000, "languages": ["Hindi"], "hours": "Full time"},
        )
        job.raise_for_status()
        seeker_headers = self._login("9000000012", "job_seeker")
        profile = self.client.put(
            "/api/v1/jobs/profile",
            headers=seeker_headers,
            json={"skills": ["packing"], "languages": ["Hindi"], "education": "10th", "availability": "full_time", "expected_wage": 15000, "radius_km": 10},
        )
        profile.raise_for_status()
        with SessionLocal() as db:
            db.add(TrainingResource(title="Packing basics", provider="Local NGO", skills=["hygiene"], url="https://example.test/packing"))
            db.commit()
        matches = self.client.get("/api/v1/jobs/matches", headers=seeker_headers)
        matches.raise_for_status()
        self.assertGreaterEqual(matches.json()["items"][0]["score"], 50)
        blocked = self.client.post(
            "/api/v1/jobs",
            headers=self.supplier,
            json={"title": "Pay registration fee", "skills": ["packing"], "wage_min": 12000, "wage_max": 15000},
        )
        self.assertEqual(blocked.status_code, 422)
        application = self.client.post(f"/api/v1/jobs/{job.json()['id']}/apply", headers=self.buyer)
        application.raise_for_status()
        self.assertEqual(self.client.patch(f"/api/v1/jobs/applications/{application.json()['id']}", headers=self.buyer, json={"status": "shortlisted"}).status_code, 404)
        other_employer = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.patch(f"/api/v1/jobs/applications/{application.json()['id']}", headers=other_employer, json={"status": "shortlisted"}).status_code, 404)
        self.assertEqual(self.client.patch(f"/api/v1/jobs/applications/{application.json()['id']}", headers=self.supplier, json={"status": "applied"}).status_code, 422)
        status = self.client.patch(
            f"/api/v1/jobs/applications/{application.json()['id']}",
            headers=self.supplier,
            json={"status": "shortlisted"},
        )
        status.raise_for_status()
        self.assertEqual(status.json()["status"], "shortlisted")
        hired = self.client.patch(
            f"/api/v1/jobs/applications/{application.json()['id']}",
            headers=self.supplier,
            json={"status": "hired"},
        )
        hired.raise_for_status()
        self.assertEqual(hired.json()["status"], "hired")
        self.assertEqual(self.client.patch(f"/api/v1/jobs/applications/{application.json()['id']}", headers=self.supplier, json={"status": "rejected"}).status_code, 409)

        service = self.client.post(
            "/api/v1/tourism/services",
            headers=self.supplier,
            json={
                "title": "Old City Food Walk",
                "category": "Food tour",
                "base_price": 650,
                "taxes_pct": 5,
                "fees": 20,
                "capacity": 6,
                "duration": "2.5 hours",
                "inclusions": ["Guide", "Tasting"],
                "languages": ["Hindi", "Marathi"],
            },
        )
        service.raise_for_status()
        tour_date = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        availability = self.client.put(
            f"/api/v1/tourism/services/{service.json()['id']}/availability",
            headers=self.supplier,
            json={"date": tour_date, "capacity": 6, "blackout": False},
        )
        availability.raise_for_status()
        booking = self.client.post(f"/api/v1/tourism/services/{service.json()['id']}/bookings", headers=self.buyer, json={"date": tour_date, "participants": 2})
        booking.raise_for_status()
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=seeker_headers, json={"status": "completed"}).status_code, 404)
        other_tourist = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "customer")
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=other_tourist, json={"status": "cancelled"}).status_code, 404)
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=self.buyer, json={"status": "unknown"}).status_code, 422)
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=self.buyer, json={"status": "confirmed"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=self.supplier, json={"status": "completed"}).status_code, 409)
        my_bookings = self.client.get("/api/v1/tourism/bookings/mine", headers=self.buyer)
        my_bookings.raise_for_status()
        self.assertEqual(my_bookings.json()["items"][0]["id"], booking.json()["id"])
        self.assertTrue(my_bookings.json()["items"][0]["is_tourist"])
        operator_bookings = self.client.get("/api/v1/tourism/bookings/mine", headers=self.supplier)
        operator_bookings.raise_for_status()
        self.assertTrue(operator_bookings.json()["items"][0]["can_manage"])
        self.assertEqual(self.client.get("/api/v1/tourism/bookings/mine", headers=other_tourist).json()["items"], [])
        self.assertEqual(self.client.post(f"/api/v1/tourism/services/{service.json()['id']}/bookings", headers=self.supplier, json={"date": tour_date, "participants": 1}).status_code, 409)
        self.assertFalse(booking.json()["is_mock_paid"])
        self.assertEqual(booking.json()["base_total"], 1300)
        self.assertEqual(booking.json()["taxes"], 65)
        self.assertEqual(booking.json()["fees"], 20)
        search = self.client.get("/api/v1/tourism/search", params={"category": "Food tour", "lang": "Hindi"})
        search.raise_for_status()
        self.assertIn(service.json()["id"], [item["id"] for item in search.json()["items"]])
        double_booking = self.client.post(f"/api/v1/tourism/services/{service.json()['id']}/bookings", headers=self.buyer, json={"date": tour_date, "participants": 5})
        self.assertEqual(double_booking.status_code, 409)
        confirmed_booking = self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=self.supplier, json={"status": "confirmed"})
        confirmed_booking.raise_for_status()
        self.assertEqual(confirmed_booking.json()["status"], "confirmed")
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=self.buyer, json={"status": "completed"}).status_code, 403)
        completed = self.client.patch(
            f"/api/v1/tourism/bookings/{booking.json()['id']}",
            headers=self.supplier,
            json={"status": "completed"},
        )
        completed.raise_for_status()
        self.assertEqual(self.client.patch(f"/api/v1/tourism/bookings/{booking.json()['id']}", headers=self.buyer, json={"status": "cancelled"}).status_code, 409)
        review = self.client.post(
            f"/api/v1/tourism/bookings/{booking.json()['id']}/reviews",
            headers=self.buyer,
            json={"stars": 5, "comment": "Excellent guide"},
        )
        review.raise_for_status()

        guides = self.client.get("/api/v1/banking/guides?lang=en")
        guides.raise_for_status()
        with SessionLocal() as db:
            db.add(BankingGuide(slug="upi-safety", title="UPI payments safely", language="en", steps=["Never share OTP or PIN"]))
            db.add(BankingGlossary(term="UPI", definition="Instant bank-to-bank payment system.", language="en"))
            db.commit()
        glossary = self.client.get("/api/v1/banking/glossary?lang=en")
        glossary.raise_for_status()
        self.assertGreaterEqual(glossary.json()["total"], 1)
        ask = self.client.post("/api/v1/banking/ask", json={"question": "What should I do with OTP?", "slug": "upi-safety"})
        ask.raise_for_status()
        self.assertTrue(ask.json()["grounded"])
        progress = self.client.post("/api/v1/banking/progress", headers=self.supplier, json={"slug": "upi-safety", "completed": True})
        progress.raise_for_status()
        saved = self.client.get("/api/v1/banking/progress", headers=self.supplier)
        saved.raise_for_status()
        self.assertEqual(saved.json()["items"][0]["slug"], "upi-safety")
        self.assertEqual(self.client.get("/api/v1/banking/progress", headers=self.buyer).json()["items"], [])
        other_guide_user = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.get("/api/v1/banking/progress", headers=other_guide_user).json()["items"], [])

    def test_public_scam_check(self):
        response = self.client.post("/api/v1/public/scam/check", json={"text": "KYC blocked, verify OTP urgently"})
        response.raise_for_status()
        self.assertEqual(response.json()["level"], "high")

    def test_scam_learning_reporting_and_identifier_risk(self):
        lessons = self.client.get("/api/v1/scam/lessons")
        lessons.raise_for_status()
        lesson = next(item for item in lessons.json()["items"] if item["slug"] == "upi-collect-request")
        self.assertNotIn("answer", lesson)
        quiz = self.client.post(
            "/api/v1/scam/lessons/upi-collect-request/quiz",
            headers=self.supplier,
            json={"answers": [1]},
        )
        quiz.raise_for_status()
        self.assertTrue(quiz.json()["correct"])
        progress = self.client.get("/api/v1/scam/progress", headers=self.supplier)
        progress.raise_for_status()
        self.assertEqual(progress.json()["attempts"], 1)

        report = self.client.post(
            "/api/v1/scam/reports",
            headers=self.supplier,
            json={
                "category": "upi",
                "description": "A caller sent a collect request and demanded my PIN.",
                "identifier_type": "upi",
                "identifier": "fraud@example",
            },
        )
        self.assertEqual(report.status_code, 201)
        self.assertEqual(report.json()["status"], "pending")
        self.assertTrue(report.json()["identifier_recorded"])
        job_check = self.client.post(
            "/api/v1/public/scam/job-check",
            json={"text": "Pay a registration fee, WhatsApp only, guaranteed job"},
        )
        job_check.raise_for_status()
        self.assertEqual(job_check.json()["level"], "high")
        admin_headers = self._login("9000000008", "admin")
        pending = self.client.get("/api/v1/admin/scam/reports", headers=admin_headers, params={"status": "pending"})
        pending.raise_for_status()
        self.assertIn(report.json()["id"], [item["id"] for item in pending.json()["items"]])
        accepted = self.client.patch(
            f"/api/v1/admin/scam/reports/{report.json()['id']}",
            headers=admin_headers,
            json={"status": "accepted"},
        )
        accepted.raise_for_status()
        self.assertEqual(accepted.json()["status"], "accepted")
        risk = self.client.get(
            "/api/v1/scam/identifier",
            params={"value": "fraud@example", "identifier_type": "upi"},
        )
        risk.raise_for_status()
        self.assertEqual(risk.json()["report_count"], 1)
        mine = self.client.get("/api/v1/scam/reports/mine", headers=self.supplier)
        mine.raise_for_status()
        self.assertEqual(len(mine.json()["items"]), 1)
        self.assertEqual(mine.json()["items"][0]["status"], "accepted")
        self.assertEqual(self.client.get("/api/v1/scam/reports/mine", headers=self.buyer).json()["items"], [])
        other_reporter = self._login(f"9{uuid4().int % 1_000_000_000:09d}", "shop_owner")
        self.assertEqual(self.client.get("/api/v1/scam/reports/mine", headers=other_reporter).json()["items"], [])
        self.assertEqual(self.client.get("/api/v1/scam/alerts").json()["items"], [])
        denied = self.client.post(
            "/api/v1/admin/scam/alerts",
            headers=self.buyer,
            json={"title": "Local payment warning", "body": "Verify payment requests only in your bank app.", "region": "Pune"},
        )
        self.assertEqual(denied.status_code, 403)


def cleanup_test_database():
    engine.dispose()
    test_database.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        cleanup_test_database()
