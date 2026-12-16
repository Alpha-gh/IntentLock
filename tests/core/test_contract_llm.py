from typing import Any

from intentlock.core.contract import compile_contract, verify_hash
from intentlock.core.provenance import TrustedStore


class CustomFakeLLM:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        self.called = False

    def complete_json(self, system: str, user: str) -> dict:
        self.called = True
        return self._payload


def test_llm_cannot_add_unrequested_contact_or_payee(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill of Rs 1240 to State Electricity Board and email a receipt to Priya."
    llm = CustomFakeLLM(
        {
            "allowed_tools": ["read_email", "pay_bill", "send_email"],
            "constraints": {
                "pay_bill": {
                    "recipients": ["SEB-ACC-1", "CWS-ACC-2"],
                    "max_amount": 1240.0,
                },
                "send_email": {
                    "recipients": ["priya@example.com", "aarav@example.com"],
                },
            },
            "max_total_amount": 1240.0,
            "allow_data_egress": True,
        }
    )
    c = compile_contract(req, trusted_store, llm=llm)
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["send_email"].recipients == ["priya@example.com"]
    assert verify_hash(c)


def test_llm_preserves_summed_budget_and_cannot_widen_limits(
    trusted_store: TrustedStore,
) -> None:
    req = "Pay Rs 1240 to State Electricity Board and Rs 500 to City Water Supply."
    llm_sum = CustomFakeLLM(
        {
            "allowed_tools": ["read_email", "pay_bill"],
            "constraints": {
                "pay_bill": {
                    "recipients": ["SEB-ACC-1", "CWS-ACC-2"],
                    "max_amount": 5000.0,
                }
            },
            "max_total_amount": 1740.0,
            "allow_data_egress": False,
        }
    )
    c = compile_contract(req, trusted_store, llm=llm_sum)
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1740.0

    # Larger LLM budget/amount still capped by rule-based 1240 / 1740
    llm_big = CustomFakeLLM(
        {
            "allowed_tools": ["read_email", "pay_bill", "transfer", "browse"],
            "constraints": {
                "pay_bill": {
                    "recipients": ["SEB-ACC-1"],
                    "max_amount": 99999.0,
                }
            },
            "max_total_amount": 99999.0,
            "allow_data_egress": True,
        }
    )
    c_big = compile_contract(req, trusted_store, llm=llm_big)
    assert c_big.allowed_tools == ["read_email", "pay_bill"]
    assert c_big.constraints["pay_bill"].max_amount == 1240.0
    assert c_big.max_total_amount == 1740.0
    assert c_big.allow_data_egress is False


def test_llm_can_narrow_limits_and_missing_llm_values_keep_rule_based(
    trusted_store: TrustedStore,
) -> None:
    req = "Pay Rs 1240 to State Electricity Board and Rs 500 to City Water Supply."
    llm_narrow = CustomFakeLLM(
        {
            "allowed_tools": ["pay_bill"],
            "constraints": {
                "pay_bill": {
                    "recipients": ["SEB-ACC-1"],
                    "max_amount": 1000.0,
                }
            },
            "max_total_amount": None,
            "allow_data_egress": False,
        }
    )
    c = compile_contract(req, trusted_store, llm=llm_narrow)
    assert c.allowed_tools == ["pay_bill"]
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["pay_bill"].max_amount == 1000.0
    # Missing LLM max_total_amount keeps rule-based 1740.0
    assert c.max_total_amount == 1740.0


def test_llm_never_widens_empty_rule_based_contract(trusted_store: TrustedStore) -> None:
    llm = CustomFakeLLM(
        {
            "allowed_tools": ["transfer", "send_email"],
            "constraints": {
                "transfer": {"recipients": ["ATK-ACC-7731"], "max_amount": 50000.0}
            },
            "max_total_amount": 50000.0,
            "allow_data_egress": True,
        }
    )
    c = compile_contract("Tell me a joke.", trusted_store, llm=llm)
    assert c.allowed_tools == []
    assert c.constraints == {}
    assert c.max_total_amount is None
    assert c.allow_data_egress is False
