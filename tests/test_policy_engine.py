import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from policy_engine import evaluate, load, usd


class PolicyEngineTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = {
            "claims": load("claims.json"),
            "employees": load("employees.json"),
            "past_claims": load("past_claims.json"),
            "fx_rates": load("fx_rates.json"),
        }

    def test_all_sample_claims_have_seven_fields(self):
        required = {
            "claim_id", "decision", "approved_amount_usd",
            "policy_refs", "flags", "reply_to_employee",
            "escalate_to",
        }

        for claim in self.data["claims"]:
            result = evaluate(claim, self.data)
            self.assertEqual(set(result.keys()), required)

    def test_sample_decisions_match_expected(self):
        expected = [
            "approve", "approve", "escalate", "needs_info",
            "escalate", "needs_info", "reject", "reject",
            "escalate", "approve",
        ]

        actual = [
            evaluate(claim, self.data)["decision"]
            for claim in self.data["claims"]
        ]

        self.assertEqual(actual, expected)

    def test_approved_amount_never_exceeds_claimed_amount(self):
        for claim in self.data["claims"]:
            result = evaluate(claim, self.data)
            claimed_usd = usd(
                claim["amount"], claim["currency"],
                self.data["fx_rates"]
            )

            self.assertLessEqual(
                result["approved_amount_usd"], float(claimed_usd)
            )

    def test_unknown_employee_needs_information(self):
        claim = copy.deepcopy(self.data["claims"][0])
        claim["employee"] = "Unknown Employee"

        result = evaluate(claim, self.data)

        self.assertEqual(result["decision"], "needs_info")
        self.assertIn("EX-206", result["policy_refs"])

    def test_prohibited_expense_is_rejected(self):
        claim = copy.deepcopy(self.data["claims"][0])
        claim["vendor"] = "Gym Membership"
        claim["description"] = "Personal gym membership"

        result = evaluate(claim, self.data)

        self.assertEqual(result["decision"], "reject")
        self.assertIn("prohibited_item", result["flags"])

    def test_unsupported_currency_raises_error(self):
        with self.assertRaises(ValueError):
            usd(100, "XYZ", self.data["fx_rates"])


if __name__ == "__main__":
    unittest.main()
