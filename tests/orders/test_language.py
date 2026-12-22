from decimal import Decimal

import pytest

from predylics.orders.language import Draft, parse_order
from predylics.orders.service import euros, panels


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Il me faut sept mètres carrés de plaques standard.",
            Draft(product="STD", amount=Decimal(7), unit="area"),
        ),
        (
            "Il me faut 7 m carrés de plaques standard.",
            Draft(product="STD", amount=Decimal(7), unit="area"),
        ),
        (
            "Non, finalement cinq plaques hydrofuges grand format",
            Draft(product="HYD", amount=Decimal(5), unit="pieces"),
        ),
        ("2,5m² de MINI", Draft(product="MINI", amount=Decimal("2.5"), unit="area")),
        ("vingt et une plaques standard", Draft(product="STD", amount=Decimal(21), unit="pieces")),
        ("Quatre-vingt-dix pièces HYD", Draft(product="HYD", amount=Decimal(90), unit="pieces")),
        ("trois plaques hydrofuges", Draft(product="waterproof", amount=Decimal(3), unit="pieces")),
        ("5 STD", Draft(product="STD", amount=Decimal(5))),
    ],
)
def test_order_fields(text: str, expected: Draft) -> None:
    assert parse_order(text).fields == expected


@pytest.mark.parametrize(
    "text", ["Je valide le devis 2", "Je valide le devis deux !", "JE VALIDE LE DEVIS N° 2."]
)
def test_numbered_confirmation(text: str) -> None:
    request = parse_order(text)
    assert request.action == "confirm" and request.version == 2


@pytest.mark.parametrize(
    "text",
    [
        "Oui",
        "Confirmer",
        "Je valide",
        "je valide le devis 2 ?",
        "Je ne valide pas le devis 2",
        "Je valide le devis 2 et le devis 3",
        "Je valide le devis 2 mais changez la quantité",
        "Je valide le devis 0",
        "Annuler le devis 2 ou confirmer",
        "je valide le devis -2",
    ],
)
def test_only_explicit_confirmation(text: str) -> None:
    assert parse_order(text).action != "confirm"


@pytest.mark.parametrize(
    "text",
    [
        "0 plaques STD",
        "-2 plaques HYD",
        "2,5 plaques MINI",
        "2 ou 3 plaques",
        "99999999 m²",
        "2 STD et 3 MINI",
        "1/2 plaque",
        "1.2.3 m2 STD",
        "1e3 plaques STD",
    ],
)
def test_rejects_invalid_quantities(text: str) -> None:
    assert parse_order(text).action == "invalid"


@pytest.mark.parametrize(("area", "quantity"), [("0.0001", 1), ("3", 2), ("3.0001", 3), ("7", 5)])
def test_exact_area_rounding(area: str, quantity: int) -> None:
    draft = Draft(unit="area", amount=Decimal(area))
    assert panels(draft, Decimal("1.5")) == quantity


@pytest.mark.parametrize("name", ["compact", "compacte", "compacts", "compactes", "MINI"])
def test_compact_selection(name: str) -> None:
    assert parse_order(name).fields == Draft(product="MINI")


@pytest.mark.parametrize("text", [",5 m² STD", ".5 m² STD", "devis 2 ?"])
def test_incomplete_decimal_or_quote_reference_does_not_create_offer(text: str) -> None:
    assert parse_order(text).action != "edit"


def test_currency_uses_integer_cents() -> None:
    assert euros(5 * 1480) == "74,00 €"
    assert euros(3 * 920) == "27,60 €"
