import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import esp_client
from app import (
    Store,
    add_member_fingerprint_id,
    date_to_str,
    format_member_fingerprints,
    get_member_fingerprint_ids,
    member_has_fingerprint,
    remove_member_fingerprint_id,
    set_member_fingerprint_ids,
)


class TestMultiFingerprintRenewAndDuplicates(unittest.TestCase):
    def setUp(self):
        self.store = Store.__new__(Store)
        self.store.settings = {
            "esp_enabled": False,
            "esp_ip": "192.168.1.254",
            "esp_port": 80,
            "payment_methods": ["نقدي"],
        }
        self.store.esp_connected = False
        self.store.esp_status_checked_at = 0.0
        self.store.esp_enrollment_active = False
        self.store.members = []
        self.store.payments = []
        self.store.expenses = []
        self.store.whatsapp_messages = []
        self.store.whatsapp_sent_history = {}
        self.store.google_contacts_queue = []
        self.store.google_contacts_synced_numbers = []
        self.store.save_members = lambda *args, **kwargs: None
        self.store.save_payments = lambda *args, **kwargs: None
        self.store.save_whatsapp = lambda *args, **kwargs: None
        self.store.save_settings = lambda *args, **kwargs: None
        self.store.save_expenses = lambda *args, **kwargs: None
        self.store.save_member_permissions = lambda *args, **kwargs: None

    def test_multi_fingerprint_helpers_and_invalid_values(self):
        for bad_val in ("", "0", 0, -1, None, "None", False, True, 1001):
            member = {"member_id": "MEM-00001", "fingerprint_id": bad_val}
            self.assertFalse(member_has_fingerprint(member), f"Expected False for {bad_val!r}")
            self.assertEqual(get_member_fingerprint_ids(member), [])

        m = {"member_id": "MEM-00001", "fingerprint_id": 12}
        self.assertTrue(member_has_fingerprint(m))
        self.assertEqual(get_member_fingerprint_ids(m), [12])

        add_member_fingerprint_id(m, 45)
        add_member_fingerprint_id(m, 45)  # duplicate ignored
        self.assertEqual(get_member_fingerprint_ids(m), [12, 45])
        self.assertEqual(m["fingerprint_ids"], [12, 45])
        self.assertEqual(m["fingerprint_id"], 12)
        self.assertEqual(format_member_fingerprints(m), "12, 45")

        remove_member_fingerprint_id(m, 12)
        self.assertEqual(get_member_fingerprint_ids(m), [45])
        self.assertEqual(m["fingerprint_id"], 45)

        set_member_fingerprint_ids(m, [])
        self.assertFalse(member_has_fingerprint(m))
        self.assertEqual(m["fingerprint_id"], "")
        self.assertEqual(m["fingerprint_ids"], [])

    def test_esp_members_payload_encodes_multiple_fingerprints_validly(self):
        self.store.members = [
            {
                "member_id": "MEM-00001",
                "current_status": "active",
                "fingerprint_id": 5,
                "fingerprint_ids": [5, 18],
            },
            {
                "member_id": "MEM-00002",
                "current_status": "expired",
                "fingerprint_id": 0,
            },
        ]
        payload = self.store.esp_members_payload()
        self.assertEqual(
            payload,
            {
                "MEM-00001": {"fingerprint_id": 5, "allowed": True},
                "MEM-00001#2": {"fingerprint_id": 18, "allowed": True},
            },
        )
        self.assertIsNone(esp_client.validate_members_payload(payload))

    def test_reconcile_payments_with_members_repairs_missing_history_and_status(self):
        future_end = date_to_str(date.today() + timedelta(days=20))
        today_str = date_to_str(date.today())
        self.store.members = [
            {
                "member_id": "MEM-00010",
                "name": "أحمد علي",
                "mobile": "01011112222",
                "current_status": "expired",
                "last_subscription_start": "2026-01-01",
                "last_subscription_end": "2026-01-31",
                "last_subscription_type": "شهري شامل",
                "last_payment_date": "2026-01-01 10:00:00",
                "total_paid": 400.0,
                "subscriptions_history": [],
            }
        ]
        self.store.payments = [
            {
                "payment_id": "PAY-00050",
                "invoice_no": "INV-00050",
                "operation_type": "renewal",
                "member_id": "MEM-00010",
                "name": "أحمد علي",
                "mobile": "01011112222",
                "subscription_start": today_str,
                "subscription_end": future_end,
                "subscription_type": "شهري شامل",
                "plan_price": 400.0,
                "paid_amount": 400.0,
                "remaining_amount": 0.0,
                "payment_method": "نقدي",
                "created_at": f"{today_str} 12:30:00",
                "updated_at": f"{today_str} 12:30:00",
            }
        ]

        repaired = self.store.reconcile_payments_with_members(save=False)
        self.assertEqual(repaired, 1)
        m = self.store.members[0]
        self.assertEqual(m["current_status"], "active")
        self.assertEqual(m["last_subscription_end"], future_end)
        self.assertEqual(len(m["subscriptions_history"]), 1)
        self.assertEqual(m["subscriptions_history"][0]["invoice_no"], "INV-00050")
        self.assertEqual(m["total_paid"], 400.0)

    def test_find_and_merge_remove_duplicate_members(self):
        future_end = date_to_str(date.today() + timedelta(days=25))
        self.store.members = [
            {
                "member_id": "MEM-00001",
                "name": "محمد محمود السيد",
                "mobile": "01022223333",
                "current_status": "expired",
                "last_subscription_start": "2026-09-01",
                "last_subscription_end": "2026-09-30",
                "last_subscription_type": "شهري حديد",
                "fingerprint_id": 10,
                "fingerprint_ids": [10],
                "subscriptions_history": [
                    {"invoice_no": "INV-00001", "paid_amount": 300.0, "created_at": "2026-09-01 10:00:00"}
                ],
                "total_paid": 300.0,
            },
            {
                "member_id": "MEM-00002",
                "name": "محمد محمود السبد",
                "mobile": "01022223333",
                "current_status": "active",
                "last_subscription_start": date_to_str(date.today()),
                "last_subscription_end": future_end,
                "last_subscription_type": "شهري شامل",
                "fingerprint_id": 22,
                "fingerprint_ids": [22],
                "subscriptions_history": [
                    {"invoice_no": "INV-00002", "paid_amount": 400.0, "created_at": f"{date_to_str(date.today())} 11:00:00"}
                ],
                "total_paid": 400.0,
            },
            {
                "member_id": "MEM-00003",
                "name": "كريم طارق",
                "mobile": "01299998888",
                "current_status": "active",
                "last_subscription_end": future_end,
                "fingerprint_id": 33,
                "subscriptions_history": [],
            },
        ]
        self.store.payments = [
            {"payment_id": "PAY-00001", "invoice_no": "INV-00001", "member_id": "MEM-00001", "paid_amount": 300.0},
            {"payment_id": "PAY-00002", "invoice_no": "INV-00002", "member_id": "MEM-00002", "paid_amount": 400.0},
        ]

        groups = self.store.find_duplicate_member_groups()
        self.assertEqual(len(groups), 1)
        group_ids = {m["member_id"] for m in groups[0]["members"]}
        self.assertEqual(group_ids, {"MEM-00001", "MEM-00002"})
        self.assertIn("نفس رقم الموبايل", groups[0]["reasons"])

        res = self.store.remove_duplicate_members(
            ["MEM-00001"],
            merge_map={"MEM-00001": "MEM-00002"},
        )
        self.assertEqual(res, {"removed": 1, "merged": 1})
        self.assertEqual([m["member_id"] for m in self.store.members], ["MEM-00002", "MEM-00003"])
        kept = self.store.find_member_by_id("MEM-00002")
        self.assertEqual(get_member_fingerprint_ids(kept), [22, 10])
        self.assertEqual(len(kept["subscriptions_history"]), 2)
        self.assertEqual(kept["total_paid"], 700.0)
        self.assertTrue(all(p["member_id"] == "MEM-00002" for p in self.store.payments))

    def test_receipt_message_and_queue_include_payment_start_and_end_dates(self):
        self.store.members = [
            {"member_id": "MEM-00001", "name": "خالد حسن", "mobile": "01055556666"}
        ]
        self.store.google_contacts_synced_numbers = ["01055556666"]
        payment = {
            "invoice_no": "INV-00099",
            "operation_type": "renewal",
            "name": "خالد حسن",
            "mobile": "01055556666",
            "subscription_type": "شهري شامل - كل يوم",
            "paid_amount": 400.0,
            "remaining_amount": 0.0,
            "payment_method": "نقدي",
            "created_at": "2026-12-02 15:30:00",
            "subscription_start": "2026-12-05",
            "subscription_end": "2027-01-04",
        }

        msg_text = self.store.build_receipt_message(payment)
        self.assertIn("تاريخ الدفع: 02/12/2026", msg_text)
        self.assertIn("بداية الاشتراك: 05/12/2026", msg_text)
        self.assertIn("نهاية الاشتراك: 04/01/2027", msg_text)

        queued = self.store.queue_receipt(payment, save=False)
        self.assertIsNotNone(queued)
        self.assertEqual(queued["subscription_start"], "2026-12-05")
        self.assertEqual(queued["subscription_end"], "2027-01-04")
        self.assertIn("تاريخ الدفع: 02/12/2026", queued["message"])


if __name__ == "__main__":
    unittest.main()
