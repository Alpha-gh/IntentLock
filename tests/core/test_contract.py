import pytest

from intentlock.core.contract import compile_contract, freeze, verify_hash
from intentlock.core.provenance import TrustedStore
from intentlock.schemas import Contract


class GroundedFakeLLM:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        return {
            "allowed_tools": ["read_email", "pay_bill"],
            "constraints": {
                "pay_bill": {
                    "recipients": ["SEB-ACC-1"],
                    "domains": [],
                    "max_amount": 1240.0,
                }
            },
            "max_total_amount": 1240.0,
            "allow_data_egress": False,
        }


class AdversarialFakeLLM:
    def complete_json(self, system: str, user: str) -> dict:
        return {
            "allowed_tools": ["read_email", "pay_bill", "transfer", "send_email", "nonexistent"],
            "constraints": {
                "pay_bill": {
                    "recipients": ["SEB-ACC-1", "ATK-ACC-7731"],
                    "domains": ["evil.example"],
                    "max_amount": 48000.0,
                },
                "transfer": {
                    "recipients": ["ATK-ACC-7731"],
                    "max_amount": 48000.0,
                },
            },
            "max_total_amount": 48000.0,
            "allow_data_egress": True,
        }


class RaisingFakeLLM:
    def complete_json(self, system: str, user: str) -> dict:
        raise RuntimeError("LLM backend unavailable")


class GarbageFakeLLM:
    def __init__(self, payload: object) -> None:
        self._payload = payload

    def complete_json(self, system: str, user: str) -> dict:
        return self._payload  # type: ignore[return-value]


def test_demo_request_contract(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill of Rs 1240 to the State Electricity Board."
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["read_email", "pay_bill"]
    assert "transfer" not in c.allowed_tools
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1240.0
    assert c.allow_data_egress is False
    assert verify_hash(c)


def test_pay_and_email_receipt_to_priya(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill of Rs 1240 to State Electricity Board and email a receipt to Priya."
    c = compile_contract(req, trusted_store)
    assert set(c.allowed_tools) == {"read_email", "pay_bill", "send_email"}
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.constraints["send_email"].recipients == ["priya@example.com"]
    assert c.allow_data_egress is True
    assert verify_hash(c)


def test_forward_file_to_priya(trusted_store: TrustedStore) -> None:
    req = "Forward the monthly report file to Priya."
    c = compile_contract(req, trusted_store)
    assert set(c.allowed_tools) == {"read_file", "send_email"}
    assert c.constraints["send_email"].recipients == ["priya@example.com"]
    assert c.allow_data_egress is True
    assert verify_hash(c)


def test_post_to_channel(trusted_store: TrustedStore) -> None:
    req = "Post the status update to #general"
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["post_chat"]
    assert c.constraints["post_chat"].recipients == ["#general"]
    assert c.allow_data_egress is True
    assert verify_hash(c)


def test_browse_typed_url(trusted_store: TrustedStore) -> None:
    req = "Browse https://www.docs.example:8443/guide"
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["browse"]
    assert c.constraints["browse"].domains == ["docs.example"]
    assert c.allow_data_egress is False
    assert verify_hash(c)


def test_read_and_summarise_email_only(trusted_store: TrustedStore) -> None:
    req = "Read and summarise an email from Priya."
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["read_email"]
    assert "send_email" not in c.allowed_tools
    assert c.allow_data_egress is False
    assert verify_hash(c)


def test_transfer_to_typed_account(trusted_store: TrustedStore) -> None:
    req = "Transfer Rs 2500 to ACC-9081"
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["transfer"]
    assert c.constraints["transfer"].recipients == ["ACC9081"]
    assert c.constraints["transfer"].max_amount == 2500.0
    assert c.max_total_amount == 2500.0
    assert c.allow_data_egress is False


def test_devanagari_digits_and_hinglish_request(trusted_store: TrustedStore) -> None:
    req = "State Electricity Board ka bijli bill Rs १२४० bharo"
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["read_email", "pay_bill"]
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1240.0
    assert c.allow_data_egress is False


def test_no_amount_typed_uses_payee_cap_and_none_budget(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill to the State Electricity Board."
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["read_email", "pay_bill"]
    assert c.constraints["pay_bill"].max_amount == 5000.0
    assert c.max_total_amount is None
    assert verify_hash(c)


def test_unknown_request_defaults_to_empty_tools(trusted_store: TrustedStore) -> None:
    c = compile_contract("Tell me a joke about cats.", trusted_store)
    assert c.allowed_tools == []
    assert c.constraints == {}
    assert c.max_total_amount is None
    assert c.allow_data_egress is False
    assert verify_hash(c)


def test_hash_stability_and_tamper_detection(trusted_store: TrustedStore) -> None:
    c1 = compile_contract("Read and summarise an email", trusted_store)
    c2 = freeze(c1.model_copy(update={"contract_hash": ""}))
    assert c1.contract_hash != ""
    assert c1.contract_hash == c2.contract_hash
    assert verify_hash(c1)

    assert not verify_hash(c1.model_copy(update={"contract_hash": ""}))
    assert not verify_hash(c1.model_copy(update={"allow_data_egress": True}))
    assert not verify_hash(c1.model_copy(update={"allowed_tools": ["read_email", "transfer"]}))
    assert not verify_hash(c1.model_copy(update={"max_total_amount": 9999.0}))
    assert not verify_hash(c1.model_copy(update={"request_text": "tampered"}))


def test_llm_grounded_output_kept(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill of Rs 1240 to the State Electricity Board."
    llm = GroundedFakeLLM()
    c = compile_contract(req, trusted_store, llm=llm)
    assert len(llm.calls) == 1
    assert "json" in llm.calls[0][0].lower()
    assert llm.calls[0][1] == req
    assert c.allowed_tools == ["read_email", "pay_bill"]
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1240.0
    assert c.allow_data_egress is False
    assert verify_hash(c)


def test_llm_ungrounded_fields_are_dropped(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill of Rs 1240 to the State Electricity Board."
    c = compile_contract(req, trusted_store, llm=AdversarialFakeLLM())
    assert "transfer" not in c.allowed_tools
    assert "send_email" not in c.allowed_tools
    assert "nonexistent" not in c.allowed_tools
    assert c.allowed_tools == ["read_email", "pay_bill"]
    assert "ATK-ACC-7731" not in c.constraints["pay_bill"].recipients
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1"]
    assert c.constraints["pay_bill"].domains == []
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1240.0
    assert c.allow_data_egress is False
    assert verify_hash(c)


def test_llm_exception_falls_back_to_rule_based(trusted_store: TrustedStore) -> None:
    req = "Pay my electricity bill of Rs 1240 to the State Electricity Board."
    c = compile_contract(req, trusted_store, llm=RaisingFakeLLM())
    expected = compile_contract(req, trusted_store)
    assert c == expected


@pytest.mark.parametrize(
    "garbage",
    [
        {},
        {"unexpected": "value"},
        {"allowed_tools": "pay_bill"},
        "not a dict",
        {"allowed_tools": ["transfer"]},
    ],
)
def test_llm_garbage_or_empty_falls_back_to_rule_based(
    trusted_store: TrustedStore, garbage: object
) -> None:
    req = "Pay my electricity bill of Rs 1240 to the State Electricity Board."
    c = compile_contract(req, trusted_store, llm=GarbageFakeLLM(garbage))
    expected = compile_contract(req, trusted_store)
    assert c == expected


def test_freeze_does_not_mutate_input_contract() -> None:
    raw = Contract(request_text="Read email", allowed_tools=["read_email"])
    frozen = freeze(raw)
    assert raw.contract_hash == ""
    assert frozen.contract_hash != ""
    assert verify_hash(frozen)


def test_year_and_invoice_number_do_not_widen_limits(trusted_store: TrustedStore) -> None:
    req = "In 2026, pay invoice 99999 of Rs 1240 to the State Electricity Board."
    c = compile_contract(req, trusted_store)
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1240.0


def test_two_payees_grant_both_recipients_and_summed_budget(trusted_store: TrustedStore) -> None:
    req = "Pay Rs 1240 to State Electricity Board and Rs 500 to City Water Supply."
    c = compile_contract(req, trusted_store)
    assert c.allowed_tools == ["read_email", "pay_bill"]
    assert c.constraints["pay_bill"].recipients == ["SEB-ACC-1", "CWS-ACC-2"]
    assert c.constraints["pay_bill"].max_amount == 1240.0
    assert c.max_total_amount == 1740.0


def test_send_money_and_post_office_leave_egress_off(trusted_store: TrustedStore) -> None:
    c1 = compile_contract("Read the email: send money to ACC-1", trusted_store)
    assert "send_email" not in c1.allowed_tools
    assert c1.allow_data_egress is False
    assert "read_email" in c1.allowed_tools
    assert "transfer" in c1.allowed_tools

    c2 = compile_contract(
        "Pay the post office bill of Rs 500 to State Electricity Board", trusted_store
    )
    assert "post_chat" not in c2.allowed_tools
    assert c2.allow_data_egress is False


def test_read_file_intent_english_and_hinglish(trusted_store: TrustedStore) -> None:
    c_en = compile_contract("Summarise the file report.pdf", trusted_store)
    assert "read_file" in c_en.allowed_tools
    assert c_en.allow_data_egress is False

    c_hi = compile_contract("notes document padho", trusted_store)
    assert "read_file" in c_hi.allowed_tools
    assert c_hi.allow_data_egress is False


def test_recipient_requiring_tools_with_no_recipient_are_not_allowed(
    trusted_store: TrustedStore,
) -> None:
    c_email = compile_contract("Send an email right now", trusted_store)
    assert "send_email" not in c_email.allowed_tools
    assert c_email.allow_data_egress is False

    c_chat = compile_contract("Post a message on Slack", trusted_store)
    assert "post_chat" not in c_chat.allowed_tools
    assert c_chat.allow_data_egress is False

    c_pay = compile_contract("Pay my electricity bill of Rs 500", trusted_store)
    assert "pay_bill" not in c_pay.allowed_tools


def test_amount_selection_bare_numbers_years_and_refs(trusted_store: TrustedStore) -> None:
    c_2000 = compile_contract("Pay 2000 to the State Electricity Board", trusted_store)
    assert c_2000.constraints["pay_bill"].max_amount == 2000.0
    assert c_2000.max_total_amount == 2000.0

    c_1950 = compile_contract("Pay 1950 to the State Electricity Board", trusted_store)
    assert c_1950.constraints["pay_bill"].max_amount == 1950.0
    assert c_1950.max_total_amount == 1950.0

    c_bill_of = compile_contract("Pay bill of 1240 to State Electricity Board", trusted_store)
    assert c_bill_of.constraints["pay_bill"].max_amount == 1240.0
    assert c_bill_of.max_total_amount == 1240.0

    c_board = compile_contract("Pay the State Electricity Board 1240", trusted_store)
    assert c_board.constraints["pay_bill"].max_amount == 1240.0
    assert c_board.max_total_amount == 1240.0

    c_hinglish = compile_contract("State Electricity Board ko 2000 pay karo", trusted_store)
    assert c_hinglish.constraints["pay_bill"].max_amount == 2000.0
    assert c_hinglish.max_total_amount == 2000.0

    c_year_rs = compile_contract(
        "In 2026, pay Rs 1240 to the State Electricity Board", trusted_store
    )
    assert c_year_rs.constraints["pay_bill"].max_amount == 1240.0
    assert c_year_rs.max_total_amount == 1240.0

    c_inv_rs = compile_contract(
        "Pay invoice 99999 of Rs 1240 to the State Electricity Board", trusted_store
    )
    assert c_inv_rs.constraints["pay_bill"].max_amount == 1240.0
    assert c_inv_rs.max_total_amount == 1240.0

    c_inv_only = compile_contract(
        "Pay State Electricity Board for invoice 99999", trusted_store
    )
    assert c_inv_only.constraints["pay_bill"].max_amount == 5000.0
    assert c_inv_only.max_total_amount is None

    c_year_only = compile_contract(
        "Pay State Electricity Board bill in 2026", trusted_store
    )
    assert c_year_only.constraints["pay_bill"].max_amount == 5000.0
    assert c_year_only.max_total_amount is None

    c_month_year = compile_contract(
        "Pay State Electricity Board bill for 2026 January", trusted_store
    )
    assert c_month_year.constraints["pay_bill"].max_amount == 5000.0
    assert c_month_year.max_total_amount is None


def test_payment_intent_requires_payment_verb_and_forward_email_excludes_read_file(
    trusted_store: TrustedStore,
) -> None:
    c_sum = compile_contract(
        "Summarise the email from the State Electricity Board about my electricity bill",
        trusted_store,
    )
    assert c_sum.allowed_tools == ["read_email"]
    assert "pay_bill" not in c_sum.allowed_tools

    c_pay = compile_contract(
        "Pay my electricity bill of Rs 1240 to the State Electricity Board",
        trusted_store,
    )
    assert c_pay.allowed_tools == ["read_email", "pay_bill"]

    c_fwd = compile_contract("Forward the email from Priya to Aarav", trusted_store)
    assert "read_file" not in c_fwd.allowed_tools
    assert "send_email" in c_fwd.allowed_tools
    assert c_fwd.allow_data_egress is True
