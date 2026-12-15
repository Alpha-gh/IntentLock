from intentlock.schemas import (
    REASON_CODES,
    TOOL_NAMES,
    Contract,
    Decision,
    ToolConstraint,
)


def test_tool_names_count() -> None:
    assert len(TOOL_NAMES) == 7


def test_reason_codes_count_and_ok_first() -> None:
    assert len(REASON_CODES) == 8
    assert REASON_CODES[0] == "OK"


def test_contract_default_allow_data_egress() -> None:
    contract = Contract(request_text="Pay electricity bill", allowed_tools=["pay_bill"])
    assert contract.allow_data_egress is False


def test_contract_roundtrip() -> None:
    original = Contract(
        request_text="Pay State Electricity Board up to 5000",
        allowed_tools=["read_email", "pay_bill"],
        constraints={
            "pay_bill": ToolConstraint(
                recipients=["SEB-ACC-1"],
                max_amount=5000.0,
            )
        },
        max_total_amount=5000.0,
        allow_data_egress=False,
        contract_hash="abc123",
    )
    dumped = original.model_dump()
    restored = Contract.model_validate(dumped)
    assert restored == original


def test_decision_defaults() -> None:
    decision = Decision(verdict="allow", reason_code="OK")
    assert decision.evidence == []
    assert decision.detail == {}
