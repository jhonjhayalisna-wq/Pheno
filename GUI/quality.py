from decimal import Decimal, InvalidOperation
import re


QUALITY_CATEGORIES = (
    "GOOD",
    "MOLDY",
    "SLATY",
    "GERMINATED",
    "INSECT-DAMAGED",
    "FLAT",
    "BROKEN",
    "DOUBLE",
)


def pns_grade_from_weighted_count(
    bean_count: object,
    weight_grams: object,
) -> str:
    try:
        count = Decimal(str(bean_count))
        weight = Decimal(str(weight_grams))
    except (InvalidOperation, TypeError, ValueError):
        return ""
    if (
        not count.is_finite()
        or count < 0
        or count != count.to_integral_value()
        or not weight.is_finite()
        or weight <= 0
    ):
        return ""

    ratio = count / weight
    if ratio < Decimal("1.01"):
        return "A"
    if ratio <= Decimal("1.20"):
        return "B"
    return "C"


def moisture_grade_from_percentage(moisture_percent: object) -> str:
    try:
        moisture = Decimal(str(moisture_percent))
    except (InvalidOperation, TypeError, ValueError):
        return ""
    if (
        not moisture.is_finite()
        or not Decimal(0) <= moisture <= Decimal(100)
    ):
        return ""
    if Decimal(6) <= moisture <= Decimal("7.5"):
        return "A"
    if moisture < Decimal(6):
        return "B"
    return "C"


def moisture_content_classification(moisture_percent: object) -> str:
    try:
        moisture = Decimal(str(moisture_percent))
    except (InvalidOperation, TypeError, ValueError):
        return ""
    if not moisture.is_finite():
        return ""
    if moisture < Decimal(6):
        return "BRITTLE"
    if moisture <= Decimal("7.5"):
        return "IDEAL"
    return "EXCESSIVE"


def normalize_quality_category(raw_name: object) -> str | None:
    normalized = re.sub(
        r"\s*\([^)]*\)\s*$",
        "",
        str(raw_name).strip().upper(),
    )
    normalized = re.sub(r"[\s_]+", "-", normalized)
    normalized = re.sub(r"-BEANS?$", "", normalized)
    if normalized == "INSECT-DAMAGE":
        normalized = "INSECT-DAMAGED"
    elif normalized == "SLATTY":
        normalized = "SLATY"
    return normalized if normalized in QUALITY_CATEGORIES else None


def final_quality_category(
    camera_quality: object,
    nir_quality: object = None,
    *,
    is_foreign_object: bool = False,
) -> str | None:
    if is_foreign_object or is_foreign_object_category(camera_quality):
        return "FOREIGN"

    camera_category = normalize_quality_category(camera_quality)
    if camera_category is None or camera_category != "GOOD":
        return camera_category

    nir_category = normalize_quality_category(nir_quality)
    if nir_category in {"MOLDY", "SLATY"}:
        return nir_category
    return "GOOD"


def is_foreign_object_category(raw_name: object) -> bool:
    normalized = re.sub(
        r"\s*\([^)]*\)\s*$",
        "",
        str(raw_name).strip().upper(),
    )
    normalized = re.sub(r"[\s_]+", "-", normalized)
    return normalized in {"FOREIGN", "FOREIGN-OBJECT"}
