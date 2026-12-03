"""Critical-result detection.

A result is critical when it is out of range in a life-threatening way, not just
abnormal. Two rules decide this:

1. Numeric results are compared against per-test critical limits from
   CRITICAL_LIMITS below, which sit well outside the normal reference range.
   Tests with no entry in CRITICAL_LIMITS are never flagged on a numeric value.
2. Text results (e.g. "Positive") are compared against the test's expected
   reference text (e.g. "Negative / Clear") when the test has no numeric
   reference range. Anything that is not one of the expected values is flagged.

Detection is recalculated every time a result changes, so correcting a value
clears the flag.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.models.tests import Test


@dataclass(frozen=True)
class CriticalLimits:
    """Critical (panic) limits for one test. A value <= low or >= high is critical."""

    low: float | None
    high: float | None
    units: str
    analyte: str


# Critical limits keyed by normalized test name (see normalize_test_name).
# Each test row stores a single result, so a panel uses the limits of the analyte
# its reference range describes (e.g. the CMP preset's range is fasting glucose).
# Values are in the units the intake presets use; results are not unit-converted.
# Common critical-value-list figures, intended for the team to review and extend.
_WBC = CriticalLimits(low=2.0, high=30.0, units="x10^3/uL", analyte="White blood cell count")
_GLUCOSE = CriticalLimits(low=40.0, high=500.0, units="mg/dL", analyte="Glucose")
_POTASSIUM = CriticalLimits(low=2.5, high=6.5, units="mmol/L", analyte="Potassium")
_SODIUM = CriticalLimits(low=120.0, high=160.0, units="mmol/L", analyte="Sodium")
_HEMOGLOBIN = CriticalLimits(low=7.0, high=20.0, units="g/dL", analyte="Hemoglobin")
_PLATELETS = CriticalLimits(low=20.0, high=1000.0, units="x10^3/uL", analyte="Platelet count")

CRITICAL_LIMITS: dict[str, CriticalLimits] = {
    # Complete Blood Count preset reports WBC
    "complete blood count (cbc)": _WBC,
    "complete blood count": _WBC,
    "cbc": _WBC,
    "white blood cell count": _WBC,
    "wbc": _WBC,
    # Comprehensive Metabolic Panel preset reports fasting glucose
    "comprehensive metabolic panel (cmp)": _GLUCOSE,
    "comprehensive metabolic panel": _GLUCOSE,
    "cmp": _GLUCOSE,
    "glucose": _GLUCOSE,
    "fasting glucose": _GLUCOSE,
    # Single-analyte tests that may be ordered by name
    "potassium": _POTASSIUM,
    "sodium": _SODIUM,
    "hemoglobin": _HEMOGLOBIN,
    "platelet count": _PLATELETS,
    "platelets": _PLATELETS,
}

# Separators between acceptable values in reference text, e.g. "Negative / Clear".
_REFERENCE_TEXT_SEPARATORS = re.compile(r"\s*(?:/|,|;|\bor\b)\s*", re.IGNORECASE)


@dataclass(frozen=True)
class CriticalCheck:
    is_critical: bool
    reason: str | None = None


def normalize_test_name(name: str | None) -> str:
    return " ".join((name or "").lower().split())


def _normalize_text(value: str) -> str:
    return " ".join(value.lower().strip().rstrip(".").split())


def critical_limits_for(test_name: str | None) -> CriticalLimits | None:
    return CRITICAL_LIMITS.get(normalize_test_name(test_name))


def _check_numeric(test: Test) -> CriticalCheck:
    limits = critical_limits_for(test.test_name)
    if limits is None or test.result_numeric is None:
        return CriticalCheck(False)

    value = float(test.result_numeric) if isinstance(test.result_numeric, Decimal) else test.result_numeric
    if limits.low is not None and value <= limits.low:
        return CriticalCheck(
            True, f"{limits.analyte} {value:g} is at or below the critical low of {limits.low:g} {limits.units}"
        )
    if limits.high is not None and value >= limits.high:
        return CriticalCheck(
            True, f"{limits.analyte} {value:g} is at or above the critical high of {limits.high:g} {limits.units}"
        )
    return CriticalCheck(False)


def _check_text(test: Test) -> CriticalCheck:
    # Numeric tests carry descriptive reference text ("4.5 - 11.0 x10^3/uL") that
    # is not a list of expected answers, so text matching only applies when the
    # test has no numeric reference range.
    if test.reference_range_low is not None or test.reference_range_high is not None:
        return CriticalCheck(False)
    if not test.result_text or not test.result_text.strip():
        return CriticalCheck(False)
    if not test.reference_range_text or not test.reference_range_text.strip():
        return CriticalCheck(False)

    result = _normalize_text(test.result_text)
    expected_full = _normalize_text(test.reference_range_text)
    expected_values = {
        _normalize_text(part)
        for part in _REFERENCE_TEXT_SEPARATORS.split(test.reference_range_text)
        if part.strip()
    }
    if result == expected_full or result in expected_values:
        return CriticalCheck(False)
    return CriticalCheck(
        True, f"Result '{test.result_text.strip()}' does not match expected '{test.reference_range_text.strip()}'"
    )


def evaluate_critical(test: Test) -> CriticalCheck:
    """Decide whether a test's current result is critical."""
    numeric = _check_numeric(test)
    if numeric.is_critical:
        return numeric
    return _check_text(test)
