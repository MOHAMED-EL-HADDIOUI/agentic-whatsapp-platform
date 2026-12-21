import pytest

from predylics.prescriptions.identity import (
    IdentityError,
    normalize_business_id,
    normalize_e164,
    normalize_patient_key,
    whatsapp_sender_id,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+33612345678", "+33612345678"),
        ("+33 6 12 34 56 78", "+33612345678"),
        ("+33-6.12(34)5678", "+33612345678"),
        ("0033 6 12 34 56 78", "+33612345678"),
        ("+14155550199", "+14155550199"),
    ],
)
def test_normalizes_e164_numbers_from_formatted_and_00_inputs(raw: str, expected: str) -> None:
    assert normalize_e164(raw) == expected
    assert whatsapp_sender_id(raw) == expected[1:]


def test_normalizes_whatsapp_bare_digits_only_when_allowed() -> None:
    with pytest.raises(IdentityError, match="invalid_e164"):
        normalize_e164("33612345678")
    assert normalize_e164("33612345678", allow_bare_digits=True) == "+33612345678"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "+012345678",
        "+123456",
        "+1234567890123456",
        "+33abc123456",
        "0612345678",
        "＋33612345678",
    ],
)
def test_rejects_invalid_e164_numbers(raw: str) -> None:
    with pytest.raises(IdentityError, match="invalid_e164"):
        normalize_e164(raw)


def test_normalizes_and_rejects_patient_keys_and_business_ids() -> None:
    assert normalize_patient_key(" p01 ") == "P01"
    assert normalize_patient_key("PAT_2026-01") == "PAT_2026-01"
    with pytest.raises(IdentityError, match="invalid_patient_key"):
        normalize_patient_key("../P01")
    with pytest.raises(IdentityError, match="invalid_patient_key"):
        normalize_patient_key(" ")
    assert normalize_business_id(" 200 ") == "200"
    with pytest.raises(IdentityError, match="invalid_business_id"):
        normalize_business_id("abc")
