"""Catalog and resolver helpers for iSolarCloud measure points.

Naming and classification for the sensors built in ``sensor.py``. The API's
reported unit stays authoritative; this module supplies English names and a
classification fallback for the many documented points that are dimensionless
(SOC, SOH, power factor, PR, counts) and would otherwise become text sensors.

Data (catalog rows, enum tables, code aliases) lives in ``measure_points_data``.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

from .derived_daily import DERIVED_DAILY_COUNTER_PAIRS
from .measure_points_data import CODE_ALIASES, ENUM_MAPS, RAW_POINTS

_MEASUREMENT = SensorStateClass.MEASUREMENT
_TOTAL_INCREASING = SensorStateClass.TOTAL_INCREASING

_ClassPair = tuple[SensorDeviceClass | None, SensorStateClass | None]


class PointInfo(NamedTuple):
    """Resolved metadata for one measure point."""

    name: str
    device_class: SensorDeviceClass | None
    state_class: SensorStateClass | None
    options: tuple[str, ...] | None = None


# Unit (lower-cased, stripped) -> (device_class, state_class). Energy is
# TOTAL_INCREASING so cumulative and daily-reset counters both feed the Energy
# dashboard (issue #19).
_UNIT_CLASS_MAP: dict[str, _ClassPair] = {
    # Power
    "w": (SensorDeviceClass.POWER, _MEASUREMENT),
    "kw": (SensorDeviceClass.POWER, _MEASUREMENT),
    "mw": (SensorDeviceClass.POWER, _MEASUREMENT),
    "gw": (SensorDeviceClass.POWER, _MEASUREMENT),
    # Energy
    "wh": (SensorDeviceClass.ENERGY, _TOTAL_INCREASING),
    "kwh": (SensorDeviceClass.ENERGY, _TOTAL_INCREASING),
    "mwh": (SensorDeviceClass.ENERGY, _TOTAL_INCREASING),
    "gwh": (SensorDeviceClass.ENERGY, _TOTAL_INCREASING),
    # Voltage
    "v": (SensorDeviceClass.VOLTAGE, _MEASUREMENT),
    "mv": (SensorDeviceClass.VOLTAGE, _MEASUREMENT),
    "kv": (SensorDeviceClass.VOLTAGE, _MEASUREMENT),
    # Current
    "a": (SensorDeviceClass.CURRENT, _MEASUREMENT),
    "ma": (SensorDeviceClass.CURRENT, _MEASUREMENT),
    # Frequency
    "hz": (SensorDeviceClass.FREQUENCY, _MEASUREMENT),
    # Temperature
    "°c": (SensorDeviceClass.TEMPERATURE, _MEASUREMENT),
    "℃": (SensorDeviceClass.TEMPERATURE, _MEASUREMENT),
    "c": (SensorDeviceClass.TEMPERATURE, _MEASUREMENT),
    "°f": (SensorDeviceClass.TEMPERATURE, _MEASUREMENT),
    # Reactive / apparent power
    "var": (SensorDeviceClass.REACTIVE_POWER, _MEASUREMENT),
    "kvar": (SensorDeviceClass.REACTIVE_POWER, _MEASUREMENT),
    "va": (SensorDeviceClass.APPARENT_POWER, _MEASUREMENT),
    "kva": (SensorDeviceClass.APPARENT_POWER, _MEASUREMENT),
    # Environment / meter extras (comprehensive catalogs).
    "%rh": (SensorDeviceClass.HUMIDITY, _MEASUREMENT),
    "m/s": (SensorDeviceClass.WIND_SPEED, _MEASUREMENT),
    "hpa": (SensorDeviceClass.PRESSURE, _MEASUREMENT),
    "mm": (SensorDeviceClass.PRECIPITATION, _MEASUREMENT),
    "w/m²": (SensorDeviceClass.IRRADIANCE, _MEASUREMENT),
    "w/㎡": (SensorDeviceClass.IRRADIANCE, _MEASUREMENT),
    "w/m^2": (SensorDeviceClass.IRRADIANCE, _MEASUREMENT),
    "h": (SensorDeviceClass.DURATION, _MEASUREMENT),
    # Numeric-but-no-HA-device-class units: classify as plain numeric so they graph.
    "wp": (None, _MEASUREMENT),
    "varh": (None, _TOTAL_INCREASING),
    "kω": (None, _MEASUREMENT),
    "ω": (None, _MEASUREMENT),
    "°": (None, _MEASUREMENT),
    "wh/m²": (None, _TOTAL_INCREASING),
    "wh/㎡": (None, _TOTAL_INCREASING),
    "wh/m^2": (None, _TOTAL_INCREASING),
    "w/wp": (None, _MEASUREMENT),
}


def _classify_by_unit(unit: str | None) -> _ClassPair | None:
    """Return the class pair for a known unit, else ``None``."""
    if not unit:
        return None
    return _UNIT_CLASS_MAP.get(unit.strip().lower())


# iSolarCloud returns some units as single Unicode glyphs — e.g. ``℃`` (U+2103) and
# ``℉`` (U+2109) — that Home Assistant rejects as invalid for the matching device class
# ("expected one of ['K', '°F', '°C']"). Normalise them to the canonical HA spelling so
# the device class stays valid and unit conversion / statistics work.
_UNIT_ALIASES: dict[str, str] = {
    "℃": "°C",
    "℉": "°F",
}


def normalize_unit(unit: str | None) -> str | None:
    """Return the canonical Home Assistant spelling of an API unit glyph (unchanged if none)."""
    if not unit:
        return unit
    return _UNIT_ALIASES.get(unit.strip(), unit)


def resolve_enum_options(point_id: str) -> tuple[str, ...] | None:
    """Return the distinct enum labels for an enum point, else ``None``."""
    mapping = ENUM_MAPS.get(point_id)
    if not mapping:
        return None
    # dict preserves insertion order; dedupe labels while keeping order.
    return tuple(dict.fromkeys(mapping.values()))


def resolve_enum_value(point_id: str, value: Any) -> str | None:
    """Map a raw value to its enum label.

    Returns ``None`` when the point is not an enum, and the mapped label when the
    value is a known code. Returns ``None`` for a code that is not in the table
    (or that cannot be parsed): ``_attr_options`` is the fixed documented list, so
    emitting an unlisted label would make HA reject the state ("not in the list of
    options"). ``None`` maps to ``unknown`` instead, keeping every non-``None``
    return guaranteed to be in options (issue #113).
    """
    mapping = ENUM_MAPS.get(point_id)
    if not mapping:
        return None
    try:
        code = int(float(value))
    except ValueError, TypeError:
        return None
    return mapping.get(code)


# Percentage / dimensionless codes that mean charge level (battery device class)
# vs. health (numeric only) vs. power factor.
_SOC_HINTS = ("soc", "battery_level", "state_of_charge")
_SOH_HINTS = ("soh", "health")
_POWER_FACTOR_HINTS = ("power_factor",)

# Named ``getPsDetail`` fields (cloud_user transport) -> state class to fall back on
# when the API omits the unit (#384).
#
# These codes are English names rather than numeric point IDs, so they have no row in
# ``POINT_CATALOG`` and classification depended *entirely* on the payload carrying a
# ``unit``. Some regions/firmware omit it, which dropped the sensor to an unclassified
# text sensor: Home Assistant then raised "the entity no longer has a state class" and
# stopped recording long-term statistics.
#
# Only the *state* class is recovered here, deliberately. The device class is not, and
# no unit is invented: ``curr_power`` is observed arriving both as ``"3200" W`` and as
# ``"0.49" kW``, so with the unit absent the scale is genuinely unknowable and guessing
# would risk a 1000x magnitude error feeding the Energy dashboard. A state class alone
# restores statistics and numeric coercion without asserting a dimension we cannot
# verify. If a payload with a missing unit ever gets captured, add the real base unit
# and the matching device class here.
_NAMED_CODE_STATE_CLASSES: dict[str, SensorStateClass] = {
    "current_power": _MEASUREMENT,
    "today_energy": _TOTAL_INCREASING,
    "month_energy": _TOTAL_INCREASING,
    "total_energy": _TOTAL_INCREASING,
    "co2_reduce_total": _TOTAL_INCREASING,
    "today_income": _TOTAL_INCREASING,
    "total_income": _TOTAL_INCREASING,
}

# Codes that read as categorical even though they contain a numeric-sounding token
# (e.g. a hypothetical ``energy_management_mode``). The numeric substring hints below
# are a heuristic that will meet codes this module has never seen, so anything naming
# a mode/status/identifier is held back as text rather than being given a state class
# that would make Home Assistant reject its string state.
_CATEGORICAL_CODE_HINTS: tuple[str, ...] = (
    "mode",
    "status",
    "state",
    "version",
    "serial",
    "flag",
    "type",
    "_id",
    "id_",
)

# Codes that have no unit and no catalog row are still numeric when the code names a
# known physical quantity or a money/mass tally. Checked as substrings on the code,
# after the more specific SOC/SOH/power-factor hints. Keeps an unmapped point graphing
# as a number instead of silently becoming a text sensor.
_NUMERIC_CODE_HINTS: tuple[tuple[str, SensorStateClass], ...] = (
    ("_power", _MEASUREMENT),
    ("power_", _MEASUREMENT),
    ("_energy", _TOTAL_INCREASING),
    ("energy_", _TOTAL_INCREASING),
    ("_income", _TOTAL_INCREASING),
    ("income_", _TOTAL_INCREASING),
    ("co2_", _TOTAL_INCREASING),
)


def _classify_percent(code: str, point_id: str = "") -> _ClassPair:
    """Classify a ``%`` point (charge vs. health vs. generic).

    The documented catalog wins when it knows the point (e.g. a %-SOC point
    arriving with an opaque numeric code), so a BATTERY class isn't lost to the
    code-only heuristic (issue #113); the code keywords are the fallback.
    """
    info = POINT_CATALOG.get(point_id)
    if info is not None and (info.device_class is not None or info.state_class is not None):
        return (info.device_class, info.state_class)
    lowered = code.lower()
    if any(h in lowered for h in _SOH_HINTS):
        return (None, _MEASUREMENT)
    if any(h in lowered for h in _SOC_HINTS) or "battery" in lowered or "capacity" in lowered:
        return (SensorDeviceClass.BATTERY, _MEASUREMENT)
    return (None, _MEASUREMENT)


def _classify_by_code(code: str) -> _ClassPair | None:
    """Fallback classification from a dimensionless code, else ``None``."""
    lowered = code.lower()
    if any(h in lowered for h in _POWER_FACTOR_HINTS):
        return (SensorDeviceClass.POWER_FACTOR, _MEASUREMENT)
    if any(h in lowered for h in _SOH_HINTS):
        return (None, _MEASUREMENT)
    if any(h in lowered for h in _SOC_HINTS):
        return (SensorDeviceClass.BATTERY, _MEASUREMENT)
    if "signal_strength" in lowered or "signal strength" in lowered:
        return (SensorDeviceClass.SIGNAL_STRENGTH, _MEASUREMENT)
    if "count" in lowered:
        # Dimensionless integer tallies (e.g. afci_fault_count) graph as a plain
        # numeric measurement instead of falling through to a text sensor.
        return (None, _MEASUREMENT)
    # Named cloud_user fields whose unit the API sometimes omits (#384). State class
    # only: see ``_NAMED_CODE_STATE_CLASSES`` for why no unit is invented.
    named = _NAMED_CODE_STATE_CLASSES.get(lowered)
    if named is not None:
        return (None, named)
    if any(hint in lowered for hint in _CATEGORICAL_CODE_HINTS):
        return None
    for hint, state_class in _NUMERIC_CODE_HINTS:
        if hint in lowered:
            return (None, state_class)
    return None


def resolve_classification(unit: str | None, code: str, point_id: str, *, derived: bool = False) -> _ClassPair:
    """Resolve (device_class, state_class) for a measure point.

    The API unit is authoritative; the catalog and code keywords are fallbacks
    for the many documented points that report no unit.

    ``derived`` marks a value this integration computed from a lifetime counter rather
    than read off the device (``source: modbus_derived``). Those are genuinely
    monotonic within the day and reset at local midnight by construction, so they are
    safe as ``ENERGY``/``TOTAL_INCREASING`` — see ``_DERIVED_ENERGY_CODES``.
    """
    if point_id in ENUM_MAPS:
        return (SensorDeviceClass.ENUM, None)

    if derived and (point_id in _DERIVED_ENERGY_CODES or code in _DERIVED_ENERGY_CODES):
        return (SensorDeviceClass.ENERGY, _TOTAL_INCREASING)

    override = _POINT_OVERRIDES.get(point_id)
    if override is not None:
        return override

    by_unit = _classify_by_unit(unit)
    if by_unit is not None:
        return by_unit

    if unit and unit.strip().lower() in ("%", "percent"):
        return _classify_percent(code, point_id)

    info = POINT_CATALOG.get(point_id)
    if info is not None and (info.device_class is not None or info.state_class is not None):
        return (info.device_class, info.state_class)

    by_code = _classify_by_code(code)
    if by_code is not None:
        return by_code

    return (None, None)


# --- Per-point classification overrides (issue #113) --------------------------
# A few points need a device/state class the API unit alone would get wrong.
# These overrides beat the unit map, so they are consulted before it (both at
# build time and at runtime).

# Instantaneous stored-energy Wh gauges go up AND down, so TOTAL_INCREASING reads
# every drop as a meter reset and corrupts statistics. ENERGY_STORAGE + MEASUREMENT
# models a live "energy remaining" reading instead. Genuinely cumulative counters
# (e.g. 58606/13034 total charge energy) are NOT listed here and stay
# ENERGY/TOTAL_INCREASING.
_STORED_ENERGY_POINT_IDS = frozenset(
    {
        "83235",  # Total field chargeable energy
        "83236",  # Total field dischargeable energy
        "24630",  # Energy Storage Remaining Charge (EMS)
        "83327",  # Energy Storage Remaining Charge (plant)
        "13140",  # Battery Capacity
    }
)

# Hour units whose "Total ..." counters accumulate monotonically.
_HOUR_UNITS = frozenset({"h"})

# "X / Installed Y" capacity-factor ratios. iSolarCloud reports these as a bare
# 0–1 fraction with no unit (e.g. 0.3936), which reads as an opaque decimal even
# though it is semantically a percentage of installed capacity. Classified numeric
# (MEASUREMENT) here so they graph instead of becoming a text sensor; the sensor
# platform additionally presents them as "%" with the value scaled ×100 (39.36 %).
PERCENT_FRACTION_POINT_IDS = frozenset(
    {
        "83019",  # Plant Power / Installed Power
        "83419",  # Daily Highest Inverter Power / Installed Capacity
    }
)


# --- Cumulative lifetime energy (issue #431) ----------------------------------
# Genuinely monotonic lifetime energy counters — battery charge/discharge totals,
# grid import/export totals and plant lifetime yields — pinned to ENERGY /
# TOTAL_INCREASING so Home Assistant's Energy dashboard accepts them. These already
# classify by their "Wh"/"kWh" unit, but pinning them makes the intent explicit and
# keeps the classification correct even on a firmware/transport that reports the value
# with the unit omitted (where the id/code would otherwise fall through the unit map).
# Keyed by the cloud numeric point ID *and* the local-Modbus code (on the Modbus path
# ``point_id`` falls back to the code), so the same monotonic guarantee holds on both
# transports.
_CUMULATIVE_ENERGY_POINT_IDS = frozenset(
    {
        # Cloud — battery lifetime charge/discharge energy.
        "58606",  # Total Battery Charging Energy (common-battery)
        "58607",  # Total Battery Discharging Energy (common-battery)
        "13034",  # Total Battery Charging Energy (ESS inverter)
        "13035",  # Total Battery Discharging Energy (ESS inverter)
        "13176",  # Total Battery Charging Energy from PV
        "24622",  # ESS Total Charge (EMS device)
        "24623",  # ESS Total Discharge (EMS device)
        # Cloud — grid import/export lifetime energy.
        "8030",  # Meter Forward Active Energy (lifetime import)
        "8031",  # Meter Reverse Active Energy (lifetime export)
        "13125",  # Total Feed-in Energy (ESS inverter)
        "13148",  # Total Purchased Energy (ESS inverter)
        "13175",  # Total Feed-in Energy (PV) — OAuth
        "83123",  # Total Feed-in Energy (PV) — user-cloud getPsDetail (#281)
        "83075",  # Feed-in Energy Total — open API
        "83105",  # Total Purchased Energy (plant lifetime import) — the import
        #          counterpart to the 83123/83075 plant export totals above (#507)
        # Cloud — plant lifetime yield.
        "13134",  # Total PV Yield
        # Local Modbus — lifetime totals (code == point_id on the Modbus path).
        "total_yield",
        "total_pv_gen_battery_discharge",
        "total_exported_energy_from_pv",
        "total_battery_charge_from_pv",
        "total_direct_energy_consumption",
        "total_battery_discharge",
        "total_battery_charge",
        "total_imported_energy",
        "total_exported_energy",
        # Local Modbus — SBR/SBH battery lifetime charge/discharge totals (#334).
        "sbr_total_battery_charge",
        "sbr_total_battery_discharge",
    }
)

# --- Daily / resetting energy (issue #431 / #400 / #401) ----------------------
# Local-Modbus *daily* energy registers are firmware-dependent and cannot be trusted
# to be monotonic: on some SG-RS firmware the "daily" register climbs with lifetime
# energy and never resets at midnight (#400), and the SH daily-imported register can
# read a flat 0 (#401). Marking such a register TOTAL_INCREASING lets a lifetime value
# masquerade as "today" and corrupts long-term statistics, so they are held back from
# the energy/total_increasing treatment and classified as a plain numeric MEASUREMENT
# (no device class — HA only accepts TOTAL/TOTAL_INCREASING for ENERGY), which keeps
# them graphing without feeding the Energy dashboard or cumulative statistics.
#
# ``daily_yield`` is deliberately excluded from this list: the coordinator overwrites it
# with the derived-daily value (derived_daily.py), which *does* reset at local midnight, so
# it stays a genuine ENERGY / TOTAL_INCREASING sensor. Cloud daily points are also left
# untouched — iSolarCloud computes them server-side and resets them reliably. The grid and
# battery charge/discharge codes below have a derived counterpart that *is* an
# Energy-dashboard source — see ``_DERIVED_ENERGY_CODES`` (#471/#486).
_RESETTING_ENERGY_CODES = frozenset(
    {
        "daily_pv_gen_battery_discharge",
        "daily_exported_energy_from_pv",
        "daily_battery_charge_from_pv",
        "daily_direct_energy_consumption",
        "daily_battery_discharge",
        "daily_battery_charge",
        "daily_imported_energy",
        "daily_exported_energy",
    }
)

# --- Locally derived daily energy (issues #471 / #486) -------------------------
# The daily codes the coordinator computes from their lifetime counter instead of
# trusting the device register (``source: modbus_derived``). The raw registers stay
# plain measurements above — we don't know what a given firmware puts in them — but our
# own subtraction is monotonic within the day and resets at local midnight, so the
# derived entity can safely be an Energy-dashboard source. Kept in step with the
# derivation itself by reading the same pair table.
_DERIVED_ENERGY_CODES = frozenset(daily for _, daily in DERIVED_DAILY_COUNTER_PAIRS)


def _build_overrides() -> dict[str, _ClassPair]:
    """Precompute per-point overrides that must beat the unit-based classifier."""
    overrides: dict[str, _ClassPair] = {
        pid: (SensorDeviceClass.ENERGY_STORAGE, _MEASUREMENT) for pid in _STORED_ENERGY_POINT_IDS
    }
    # Genuinely-monotonic lifetime energy counters -> ENERGY / TOTAL_INCREASING (#431).
    for point_id in _CUMULATIVE_ENERGY_POINT_IDS:
        overrides.setdefault(point_id, (SensorDeviceClass.ENERGY, _TOTAL_INCREASING))
    # Firmware-dependent daily/resetting local energy registers -> numeric MEASUREMENT
    # so a non-monotonic register can't corrupt Energy-dashboard statistics (#431/#400/#401).
    for code in _RESETTING_ENERGY_CODES:
        overrides[code] = (None, _MEASUREMENT)
    # Cumulative "Total ... Time" hour counters -> DURATION/TOTAL_INCREASING so they
    # accumulate; daily/reset/equivalent-hour timers stay DURATION/MEASUREMENT.
    for point_id, name, unit in RAW_POINTS:
        if point_id in overrides:
            continue
        if unit.strip().lower() in _HOUR_UNITS and name.lower().startswith("total"):
            overrides[point_id] = (SensorDeviceClass.DURATION, _TOTAL_INCREASING)
    # Unit-less capacity-factor ratios -> numeric (None, MEASUREMENT) so they are
    # coerced to a float and graph; the "%" unit + ×100 scaling is applied in sensor.py.
    for point_id in PERCENT_FRACTION_POINT_IDS:
        overrides.setdefault(point_id, (None, _MEASUREMENT))
    return overrides


_POINT_OVERRIDES: dict[str, _ClassPair] = _build_overrides()


# --- Build-time catalog classification (from documented name + unit) ----------

# Categorical points return string states (statuses, versions, serials, IDs) and
# must stay text even if a numeric keyword also appears in the name.
_TEXT_NAME_HINTS = ("status", "mode", "version", "s/n", "serial", "card id")
# Dimensionless-but-numeric name tokens (checked as whole words to avoid e.g.
# "pr" matching "purchased").
_NUMERIC_NAME_TOKENS = frozenset({"pr", "rate", "ratio", "number", "normalization", "fraction"})


def _name_tokens(name: str) -> set[str]:
    cleaned = name.lower()
    for ch in "/-().,#":
        cleaned = cleaned.replace(ch, " ")
    return set(cleaned.split())


def _classify_point(name: str, unit: str, point_id: str) -> _ClassPair:
    """Classify a catalog row from its documented name and unit (build time)."""
    if point_id in ENUM_MAPS:
        return (SensorDeviceClass.ENUM, None)
    override = _POINT_OVERRIDES.get(point_id)
    if override is not None:
        return override
    by_unit = _classify_by_unit(unit)
    if by_unit is not None:
        return by_unit

    lowered = name.lower()
    tokens = _name_tokens(name)
    # Text/categorical points first so "Version Number" isn't read as numeric.
    if any(h in lowered for h in _TEXT_NAME_HINTS):
        return (None, None)
    if "soh" in lowered or "health" in lowered:
        return (None, _MEASUREMENT)
    if "soc" in tokens or "battery level" in lowered or "state of charge" in lowered:
        return (SensorDeviceClass.BATTERY, _MEASUREMENT)
    if "power factor" in lowered:
        return (SensorDeviceClass.POWER_FACTOR, _MEASUREMENT)
    if "signal strength" in lowered:
        return (SensorDeviceClass.SIGNAL_STRENGTH, _MEASUREMENT)
    if tokens & _NUMERIC_NAME_TOKENS:
        return (None, _MEASUREMENT)
    return (None, None)


def _build_catalog() -> dict[str, PointInfo]:
    catalog: dict[str, PointInfo] = {}
    for point_id, name, unit in RAW_POINTS:
        device_class, state_class = _classify_point(name, unit, point_id)
        catalog[point_id] = PointInfo(name, device_class, state_class, resolve_enum_options(point_id))
    return catalog


POINT_CATALOG: dict[str, PointInfo] = _build_catalog()

# Documented base unit per point ID (e.g. inverter 1/2 "Yield Today"/"Total Yield" -> Wh).
_CATALOG_UNITS: dict[str, str] = {point_id: unit for point_id, _name, unit in RAW_POINTS if unit.strip()}


def fill_catalog_units(points: dict[str, Any]) -> dict[str, Any]:
    """Give unit-less points their documented catalog base unit (#588).

    The app's per-device realtime call can come back without the ``point_dict`` that
    carries units, leaving raw base-unit values (Total Yield 35255000 for 35255 kWh) with
    no unit. That breaks Wh->kWh normalisation and, when it alternates with the device
    list's kWh reading, flips the entity's unit and trips Home Assistant's statistics
    Repair. A point that already has a unit, or has no catalog row, is left alone.
    """
    out: dict[str, Any] = {}
    for code, point in points.items():
        if isinstance(point, dict) and not point.get("unit"):
            unit = _CATALOG_UNITS.get(str(point.get("id", code)))
            if unit:
                point = {**point, "unit": unit}
        out[code] = point
    return out


def resolve_name(point_id: str, code: str, api_name: str | None) -> str:
    """Resolve the display name for a point.

    Precedence: curated alias -> catalog English name for opaque numeric codes
    -> title-cased readable code -> API name -> ``Sensor {id}``.
    """
    alias = CODE_ALIASES.get(code)
    if alias:
        return alias
    if code.isdigit():
        info = POINT_CATALOG.get(point_id)
        if info is not None:
            return info.name
        return api_name or f"Sensor {point_id}"
    return code.replace("_", " ").title()
