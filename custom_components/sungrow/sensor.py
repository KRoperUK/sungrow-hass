from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from pysolarcloud.plants import DeviceType

from . import (
    SungrowConfigEntry,
    build_device_info_for,
    build_plant_device_info,
    resolve_point_device,
)
from .const import (
    BATTERY_DIAGNOSTIC_CODES,
    COMM_MODULE_POINTS,
    CONF_GATEWAY,
    DEFAULT_CONSOLE_URL,
    ESS_MPPT_DIAGNOSTIC_POINTS,
    GATEWAY_CONSOLE_URLS,
    INVERTER_DIAGNOSTIC_POINTS,
)
from .coordinator import SungrowPlantCoordinator
from .entity_platform_helpers import create_entity_adder
from .measure_points import (
    PERCENT_FRACTION_POINT_IDS,
    normalize_unit,
    resolve_classification,
    resolve_enum_options,
    resolve_enum_value,
    resolve_name,
)
from .modbus_registers import LOCAL_IDENTITY_CODES

# Sensors are read-only and updated in bulk by the coordinator, so no per-entity
# write parallelism limit is needed.
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)

# Inverter + battery-health point codes get the DIAGNOSTIC entity category so they land
# in the device page's Diagnostic section instead of cluttering the main sensors (#149/#154).
_DIAGNOSTIC_CODES = (
    frozenset(INVERTER_DIAGNOSTIC_POINTS.values())
    | frozenset(ESS_MPPT_DIAGNOSTIC_POINTS.values())
    | BATTERY_DIAGNOSTIC_CODES
    | frozenset(COMM_MODULE_POINTS.values())
    | LOCAL_IDENTITY_CODES
)

# Sentinel unit: tariff sensors take their unit from the plant's currency at runtime.
_CURRENCY_PER_KWH = "__currency_per_kwh__"

# Per-code icon overrides for points that read better with a specific icon than the
# generic solar-panel fallback (or the class default). Applies regardless of
# classification, so status/count points get a fitting glyph too.
_CODE_ICON_OVERRIDES = {
    "power_fraction": "mdi:gauge",
    "array_insulation_resistance": "mdi:omega",
    "afci_fault_count": "mdi:flash-alert",
    "battery_operation_status": "mdi:battery-sync",
    "battery_fault_module_id": "mdi:alert-circle",
    "battery_balancing_status": "mdi:scale-balance",
}

# Dimensionless integer tallies displayed without a fractional part (issue-driven:
# a fault count of "3" reads better than "3.0").
_INTEGER_COUNT_CODES = frozenset({"afci_fault_count"})


@dataclass(frozen=True)
class PlantDetailSensor:
    """Descriptor for a plant-level sensor sourced from getPowerStationDetail (#178)."""

    key: str
    name: str
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    unit: str | None = None
    diagnostic: bool = True
    icon: str | None = None
    integer: bool = False


# Plant-detail fields worth surfacing as their own sensors on the plant device (#178):
# operational health (alarm/fault counts), the nameplate power, and the import/export
# tariffs the plant is configured with. Fields absent from a given plant are skipped.
PLANT_DETAIL_SENSORS: tuple[PlantDetailSensor, ...] = (
    PlantDetailSensor(
        "alarm_count",
        "Alarm Count",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:alert-outline",
        integer=True,
    ),
    PlantDetailSensor(
        "fault_count",
        "Fault Count",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:alert-circle-outline",
        integer=True,
    ),
    PlantDetailSensor(
        "install_power",
        "Installed Power",
        SensorDeviceClass.POWER,
        SensorStateClass.MEASUREMENT,
        "W",
        icon="mdi:solar-power",
    ),
    # Import price is money paid (cash-minus); export price is money earned (cash-plus).
    # MEASUREMENT so the rate is recorded as long-term statistics — useful for
    # time-of-use / agile tariffs that change through the day.
    PlantDetailSensor(
        "ps_consumption_power_price_kwh",
        "Import Price",
        state_class=SensorStateClass.MEASUREMENT,
        unit=_CURRENCY_PER_KWH,
        diagnostic=False,
        icon="mdi:cash-minus",
    ),
    PlantDetailSensor(
        "ps_feedin_power_price_kwh",
        "Export Price",
        state_class=SensorStateClass.MEASUREMENT,
        unit=_CURRENCY_PER_KWH,
        diagnostic=False,
        icon="mdi:cash-plus",
    ),
)


def _is_duplicate_of_plant(point_code: str, point_data: dict[str, Any], plant_data: dict[str, Any] | None) -> bool:
    """Return whether a per-device point duplicates the plant-level reading (#554).

    Compares value and unit as strings so `"80"` and `80` still dedupe across the
    cloud mappers' mixed string/float payloads. A code match with a different
    reading is a genuinely different per-device copy and must survive.
    """
    plant_point = (plant_data or {}).get(point_code)
    if not isinstance(plant_point, dict) or not isinstance(point_data, dict):
        return False
    return str(plant_point.get("value")) == str(point_data.get("value")) and str(plant_point.get("unit") or "") == str(
        point_data.get("unit") or ""
    )


def _build_sensors(coordinator: SungrowPlantCoordinator, console_url: str) -> list[SensorEntity]:
    """Build the full set of sensors the coordinator currently warrants.

    Called both at setup and on every coordinator update, so points/devices that
    appear after setup are surfaced at runtime (dynamic-devices). The caller
    de-duplicates by unique_id, so returning the complete set each time is fine.

    Points with no usable reading are skipped: the cloud returns the *full* measure-
    point catalogue regardless of installed hardware, so a PV-only plant still gets
    every battery/EMS/EV point back — as ``null`` or a ``"--"`` placeholder — which
    would otherwise litter the UI with permanently "Unknown" entities. Because this
    builder re-runs every poll, a point that later reports real data is added then.
    """
    sensors: list[SensorEntity] = []

    # Plant-level sensors.
    # The data structure is { "P_CODE": { "code": ..., "value": ..., "unit": ..., "name": ... } }
    if coordinator.data:
        for point_code, point_data in coordinator.data.items():
            sensor = SungrowSensor(
                coordinator, point_code, coordinator.plant_id, coordinator.plant_name, point_data, console_url
            )
            if sensor.native_value is None:
                continue
            sensors.append(sensor)

    # Plant-detail sensors (nameplate power, alarm/fault counts, import/export tariffs)
    # from getPowerStationDetail, attached to the plant device (#178). Fields the plant
    # doesn't report are skipped.
    for desc in PLANT_DETAIL_SENSORS:
        raw = coordinator.plant_detail.get(desc.key)
        if raw is None or str(raw).strip() == "":
            continue
        sensors.append(
            SungrowPlantDetailSensor(coordinator, desc, coordinator.plant_id, coordinator.plant_name, console_url)
        )

    # Per-device sensors (opt-in, issue #74): surface points reported per device
    # (EV chargers, meters, extra batteries). A per-device point is skipped only
    # when it carries the same reading as the plant point — on cloud_user both
    # levels share the bare numeric-ID code space, so a code match alone would
    # drop genuinely different per-device copies (#554).
    # The SBR/SBH battery (#334) is a per-device feed too, opted in via its own slave id
    # rather than ``enable_device_sensors`` (which is a cloud-transport concern), so build
    # per-device sensors when either is set and there is device data to surface.
    sbr_unit = getattr(coordinator, "sbr_unit", 0)
    sbr_enabled = isinstance(sbr_unit, int) and sbr_unit > 0
    if (coordinator.enable_device_sensors or sbr_enabled) and coordinator.device_data:
        devices_by_uuid = {str(d["uuid"]): d for d in coordinator.devices if d.get("uuid")}
        for uuid, points in coordinator.device_data.items():
            device = devices_by_uuid.get(uuid, {"uuid": uuid})
            for point_code, point_data in points.items():
                if _is_duplicate_of_plant(point_code, point_data, coordinator.data):
                    continue
                sensor = SungrowDeviceSensor(coordinator, point_code, device, point_data)
                if sensor.native_value is None:
                    continue
                sensors.append(sensor)

    # EV chargers (charging piles) on the cloud_user transport (#456): each discovered
    # charger becomes its own device with best-effort numeric sensors built from the
    # realtime payload. Feature-detected — nothing is created when the account has no
    # charger. Read-only this release.
    sensors.extend(_build_charger_sensors(coordinator))

    # Modbus-only diagnostic sensor (#361): a text sensor whose state is the last
    # error string ("ok" on success). Disabled by default — power users enable it
    # in the entity registry so they can alert on Modbus stalls without decoding
    # the ``extra_state_attributes`` on the connectivity binary_sensor.
    # ``is True`` (not truthiness) so a MagicMock coordinator in tests, whose auto
    # attributes are truthy, still takes the Modbus-only branch it expects; cloud_user
    # (real ``uses_user_api is True``) is excluded from the local-Modbus diagnostic sensor.
    if coordinator.plants_service is None and getattr(coordinator, "uses_user_api", False) is not True:
        for device in coordinator.devices:
            if device.get("device_type") == DeviceType.INVERTER and device.get("uuid"):
                sensors.append(SungrowModbusStatusSensor(coordinator, device))

    return sensors


async def async_setup_entry(
    hass: HomeAssistant, entry: SungrowConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Sungrow sensors from the coordinators created during entry setup."""
    coordinators = entry.runtime_data.coordinators
    # Point the device "Visit" link at the region's iSolarCloud web console.
    console_url = GATEWAY_CONSOLE_URLS.get(entry.data.get(CONF_GATEWAY, ""), DEFAULT_CONSOLE_URL)

    adder = create_entity_adder(
        hass,
        entry,
        "sensor",
        coordinators,
        lambda coordinator: _build_sensors(coordinator, console_url),
        async_add_entities,
    )
    # Add the initial set, then keep watching each coordinator for new devices.
    adder()
    for coordinator in coordinators:
        entry.async_on_unload(coordinator.async_add_listener(adder))


class SungrowSensor(CoordinatorEntity, SensorEntity):
    """Representation of a plant-level Sungrow sensor."""

    has_entity_name = True
    _point_id: str = ""
    # Set for unit-less capacity-factor ratios (PERCENT_FRACTION_POINT_IDS): the raw
    # 0–1 fraction is presented as a percentage, so native_value scales it ×100.
    _scale_to_percent: bool = False

    def __init__(
        self,
        coordinator: SungrowPlantCoordinator,
        point_code: str,
        plant_id: str,
        plant_name: str,
        init_data: dict[str, Any],
        console_url: str = DEFAULT_CONSOLE_URL,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.point_code = point_code
        self.plant_id = plant_id
        self._attr_unique_id = f"{plant_id}_{point_code}"

        # Re-home the sensor onto its physical device when the plant has exactly one
        # device of the mapped type; otherwise keep it on the plant device (#158). The
        # unique_id above is unchanged, so HA re-parents the entity without renaming it.
        device = resolve_point_device(point_code, getattr(coordinator, "devices", None) or [])

        # A Modbus-only entry represents a single inverter; plant-level points that are
        # not otherwise mapped should live on that inverter device so no orphaned local
        # plant device is needed and nesting under a cloud plant works for every sensor.
        if device is None and coordinator.plants_service is None:
            inverters = [
                d for d in (getattr(coordinator, "devices", None) or []) if d.get("device_type") == DeviceType.INVERTER
            ]
            if len(inverters) == 1:
                device = inverters[0]

        if device is not None:
            # Nests the device under the coordinator's parent (the plant device, or the
            # matching cloud plant for a local entry) and adds the local "Visit" URL.
            self._attr_device_info = build_device_info_for(coordinator, device)
        else:
            self._attr_device_info = build_plant_device_info(plant_id, plant_name, console_url)
        self._apply_point_metadata(point_code, init_data, plant_name)

    def _apply_point_metadata(self, point_code: str, init_data: dict[str, Any], label: str) -> None:
        """Set the name, unit and device/state class from a point payload.

        Shared by plant-level and per-device sensors so both name and classify points
        the same way. The naming/classification logic lives in ``measure_points`` and
        is grounded in the official iSolarCloud catalogs.
        """
        # The numeric point ID (from the API payload) keys the documented catalog;
        # fall back to the code when the payload omits it.
        point_id = str(init_data.get("id") or point_code)
        self._point_id = point_id

        # Resolve a friendly English name (avoids the Chinese names the API often
        # returns even for English locales).
        self._attr_name = resolve_name(point_id, point_code, init_data.get("name"))
        _LOGGER.debug("Created sensor: %s %s (code: %s)", label, self._attr_name, point_code)

        # Hide points that are "Unknown" at first setup to reduce UI clutter
        # (e.g. meters/batteries not present).
        initial_value = init_data.get("value")
        if initial_value is None or str(initial_value).strip() == "" or str(initial_value).lower() == "unknown":
            self._attr_entity_registry_enabled_default = False

        # Infer device class / state class so the Energy dashboard and history graphs
        # work out of the box (issue #19), including the dimensionless points that
        # report no unit (SOC, SOH, power factor, PR, counts) (issue #105). The API
        # sometimes reports a unit as a single Unicode glyph (e.g. ``℃``) that HA
        # rejects for its device class, so normalise it first.
        unit = normalize_unit(init_data.get("unit"))
        # ``modbus_derived`` marks a value the coordinator computed from a lifetime counter
        # rather than read off the device, which is what lets the daily grid sensors be
        # Energy-dashboard sources (#471). Decided here, once, at entity construction.
        device_class, state_class = resolve_classification(
            unit, point_code, point_id, derived=init_data.get("source") == "modbus_derived"
        )
        self._attr_device_class = device_class
        self._attr_state_class = state_class

        # Unit-less capacity-factor ratios (e.g. Plant Power / Installed Power) arrive
        # as a bare 0–1 fraction; present them as a percentage (see native_value).
        self._scale_to_percent = point_id in PERCENT_FRACTION_POINT_IDS

        if device_class == SensorDeviceClass.ENUM:
            # Enum sensors carry documented options and no unit/state class.
            self._attr_options = list(resolve_enum_options(point_id) or [])
            self._attr_native_unit_of_measurement = None
        elif self._scale_to_percent:
            self._attr_native_unit_of_measurement = PERCENTAGE
        elif device_class == SensorDeviceClass.BATTERY:
            # SOC points often arrive with no unit (or "") but HA requires "%" for
            # device_class battery — otherwise it logs and refuses the entity (#228).
            self._attr_native_unit_of_measurement = unit or PERCENTAGE
        elif device_class == SensorDeviceClass.SIGNAL_STRENGTH:
            # WLAN/wireless signal strength comes back with no unit; it's decibels.
            self._attr_native_unit_of_measurement = unit or "dB"
        else:
            self._attr_native_unit_of_measurement = unit if unit else None

        # Let HA pick the icon for classified sensors; a signal icon for signal
        # strength, a per-code override where one reads better, and the solar-panel
        # fallback only for otherwise-unclassified points.
        if device_class == SensorDeviceClass.SIGNAL_STRENGTH:
            self._attr_icon = "mdi:signal"
        elif point_code in _CODE_ICON_OVERRIDES:
            self._attr_icon = _CODE_ICON_OVERRIDES[point_code]
        else:
            self._attr_icon = None if device_class else "mdi:solar-power-variant"

        # Integer tallies (fault counts) show no decimal places.
        if point_code in _INTEGER_COUNT_CODES:
            self._attr_suggested_display_precision = 0

        # Local Modbus device-type register + identity strings (serial number,
        # firmware versions) are useful for triage, not the main UI. Keep them
        # under the device page's Diagnostic section.
        if point_code == "device_type_code" or point_code in LOCAL_IDENTITY_CODES:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    def _current_point(self) -> dict[str, Any] | None:
        """Return the current point payload for this sensor (plant-level source)."""
        data = self.coordinator.data
        if data and self.point_code in data:
            point: dict[str, Any] = data[self.point_code]
            return point
        return None

    @property
    def native_value(self) -> float | str | None:
        """Return the state of the sensor."""
        point = self._current_point()
        if point is None:
            return None
        val: Any = point.get("value")
        if val is None:
            return None
        # Enum points map their raw numeric code to a documented human label.
        if self._attr_device_class == SensorDeviceClass.ENUM:
            return resolve_enum_value(self._point_id, val)
        # Only coerce to a number for sensors classified as numeric (a device or
        # state class). Unclassified text/status points are left as strings so a
        # status like "1" or a boolean isn't silently turned into a float.
        if self._attr_device_class is None and self._attr_state_class is None:
            return str(val)
        try:
            num = float(val)
        except ValueError, TypeError:
            # The sensor is classified numeric (a device or state class is set) but
            # the value can't be coerced (e.g. "unknown"). Return None rather than a
            # raw string, which HA would reject as an invalid state and which would
            # pollute long-term statistics (issue #113).
            return None
        # Capacity-factor ratios are reported as a 0–1 fraction but shown as "%".
        if self._scale_to_percent:
            return num * 100
        # Battery SOC on some plants (observed on SBH250-V11, issue #314) arrives as a
        # 0–1 fraction from iSolarCloud instead of a 0–100 percentage. Rescale to
        # percent so it displays correctly under the "%" unit. Skip 0 (empty battery is
        # 0 either way) and only trigger when the value fits the fraction shape
        # (0 < num < 1.0). The upper bound is exclusive so a genuine 1 % reading on a
        # 0–100 plant is not blown up to 100 % (#409); a fraction reading of exactly 1.0
        # is indistinguishable from 1 % and is left as-is.
        # Local Modbus points already carry unit "%" with a 0.1 register scale, so a
        # value below 1.0 is a genuine sub-1 % reading (e.g. raw 8 -> 0.8 % on wire
        # 13022), never a fraction — rescaling it would turn a nearly-empty SBR into
        # 80 % (#549). Only the cloud transports use the fraction form.
        source = str(point.get("source") or "")
        if self._attr_device_class == SensorDeviceClass.BATTERY and 0 < num < 1.0 and not source.startswith("modbus"):
            return num * 100
        return num

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose transport provenance (``cloud`` / ``modbus`` / ``modbus_derived``).

        Cloud and Modbus paths both tag ``source`` on the point payload so hybrid setups
        are debuggable without reading logs. A value we derived from a lifetime counter
        also carries the device's own reading as ``raw_register_value``, so the two can be
        compared from the UI instead of a support round trip. Optional
        ``daily_yield_diagnostic`` is only present when the Modbus debug option is enabled
        (gated in the coordinator).
        """
        point = self._current_point()
        source = point.get("source") if point else None
        attrs: dict[str, Any] = {}
        if source:
            attrs["source"] = source
        raw = point.get("raw_register_value") if point else None
        if raw is not None:
            attrs["raw_register_value"] = raw
        if self.point_code == "daily_yield":
            diag = getattr(self.coordinator, "daily_yield_diagnostic", None)
            if diag is not None:
                attrs["daily_yield_diagnostic"] = diag
        return attrs or None


class SungrowDeviceSensor(SungrowSensor):
    """A sensor for a specific device (EV charger, meter, extra battery) under a plant.

    Reads from the coordinator's per-device realtime data and is grouped under its own
    device, linked to the plant device via ``via_device_id`` (issue #74).
    """

    def __init__(
        self,
        coordinator: SungrowPlantCoordinator,
        point_code: str,
        device: dict[str, Any],
        init_data: dict[str, Any],
    ) -> None:
        """Initialize a device-scoped sensor."""
        # Skip SungrowSensor.__init__ (it builds the plant device); reuse the shared
        # metadata helper but with a device-scoped identity and data source.
        CoordinatorEntity.__init__(self, coordinator)
        self.point_code = point_code
        self.plant_id = coordinator.plant_id
        self.device_uuid = str(device["uuid"])
        device_name = device.get("device_name") or device.get("device_model_name") or coordinator.plant_name
        self._attr_unique_id = f"{self.plant_id}_{self.device_uuid}_{point_code}"
        # Enrich the device card with the model/serial the cloud reports.
        self._attr_device_info = build_device_info_for(coordinator, device)
        self._apply_point_metadata(point_code, init_data, device_name)
        # Inverter internals (operating status, MPPT, DC power, device type, ...) are diagnostics.
        if point_code in _DIAGNOSTIC_CODES or point_code == "device_type_code":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    def _current_point(self) -> dict[str, Any] | None:
        """Return the current point payload from the coordinator's per-device data."""
        device_data = getattr(self.coordinator, "device_data", None) or {}
        point: dict[str, Any] | None = device_data.get(self.device_uuid, {}).get(self.point_code)
        return point


class SungrowPlantDetailSensor(CoordinatorEntity[SungrowPlantCoordinator], SensorEntity):
    """A plant-level sensor sourced from getPowerStationDetail (#178).

    Surfaces operational health (alarm/fault counts), the nameplate power and the
    import/export tariffs on the plant device, refreshed from the coordinator's
    throttled plant-detail fetch rather than the realtime measure points.
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SungrowPlantCoordinator,
        desc: PlantDetailSensor,
        plant_id: str,
        plant_name: str,
        console_url: str,
    ) -> None:
        """Initialize a plant-detail sensor."""
        super().__init__(coordinator)
        self._desc = desc
        self._attr_unique_id = f"{plant_id}_detail_{desc.key}"
        self._attr_name = desc.name
        self._attr_device_info = build_plant_device_info(plant_id, plant_name, console_url)
        self._attr_device_class = desc.device_class
        self._attr_state_class = desc.state_class
        self._attr_icon = desc.icon
        if desc.integer:
            self._attr_suggested_display_precision = 0
        if desc.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if desc.unit == _CURRENCY_PER_KWH:
            currency = str(coordinator.plant_detail.get("power_price_unit") or "").strip()
            self._attr_native_unit_of_measurement = f"{currency}/kWh" if currency else None
        else:
            self._attr_native_unit_of_measurement = desc.unit

    @property
    def native_value(self) -> float | int | str | None:
        """Return the current value of the plant-detail field."""
        raw = self.coordinator.plant_detail.get(self._desc.key)
        if raw is None or str(raw).strip() == "":
            return None
        try:
            num = float(raw)
        except TypeError, ValueError:
            return str(raw)
        # Counts (alarm/fault) are whole numbers, not floats.
        return int(num) if self._desc.integer else num


class SungrowModbusStatusSensor(CoordinatorEntity[SungrowPlantCoordinator], SensorEntity):
    """A per-inverter diagnostic status text sensor for local Modbus entries (#361).

    Reports the last Modbus poll's error string, or ``"ok"`` when the last poll
    succeeded. Attributes carry the resolved device family and any register
    blocks that were skipped as unsupported so users can alert on repeated errors
    or a growing skipped-block list without decoding the connectivity sensor's
    ``extra_state_attributes``.

    Disabled by default (``entity_registry_enabled_default = False``): the state
    is verbose and only matters to users diagnosing Modbus problems. Power users
    enable it in the entity registry when they want alerting on poll failure.
    """

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "modbus_status"

    def __init__(self, coordinator: SungrowPlantCoordinator, device: dict[str, Any]) -> None:
        """Initialize the diagnostic status sensor for a local inverter."""
        super().__init__(coordinator)
        self.device_uuid = str(device["uuid"])
        self._attr_unique_id = f"{coordinator.plant_id}_{self.device_uuid}_modbus_status"
        self._attr_device_info = build_device_info_for(coordinator, device)

    @property
    def native_value(self) -> str:
        """Return ``"ok"`` on a successful last poll; else the last error string.

        Falls back to ``"unknown"`` when the coordinator hasn't reported an error
        but ``last_update_success`` is somehow False — should be rare in practice
        but avoids the None state that HA would render as "unknown" anyway.
        """
        if self.coordinator.last_update_success:
            return "ok"
        diag = getattr(self.coordinator, "modbus_diagnostics", None) or {}
        return str(diag.get("last_error") or "unknown")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the resolved device family and any skipped register blocks."""
        diag = getattr(self.coordinator, "modbus_diagnostics", None) or {}
        attrs: dict[str, Any] = {}
        if diag.get("device_family"):
            attrs["device_family"] = diag["device_family"]
        if diag.get("skipped_blocks"):
            attrs["skipped_blocks"] = diag["skipped_blocks"]
        return attrs


def _charger_numeric(raw: Any) -> tuple[float | None, str | None]:
    """Extract a numeric value (and optional unit) from a charger realtime field.

    The charging-pile realtime payload shape is model/region-dependent and unverified
    against a live device (#456), so this tolerates both a bare scalar and a
    ``{"value": ..., "unit": ...}`` wrapper. Returns ``(None, None)`` for anything
    non-numeric so the caller can skip it rather than create a junk sensor.
    """
    unit: str | None = None
    if isinstance(raw, dict):
        unit = raw.get("unit") or raw.get("point_unit")
        raw = raw.get("value")
    if raw is None or isinstance(raw, bool):
        return None, None
    try:
        return float(raw), (str(unit) if unit not in (None, "") else None)
    except TypeError, ValueError:
        return None, None


def _build_charger_sensors(coordinator: SungrowPlantCoordinator) -> list[SensorEntity]:
    """Build best-effort numeric sensors for each discovered EV charger (#456).

    cloud_user only, feature-detected: nothing is produced when no charger was
    discovered or its realtime payload has no numeric fields. Each charger is its own
    device (nested under the plant via ``build_device_info_for``), and every numeric
    field in its realtime payload becomes a diagnostic sensor. Units are surfaced only
    when the payload carries one; no device_class is asserted because the field
    semantics are not yet confirmed against a live charger.
    """
    piles = getattr(coordinator, "charging_piles", None)
    charger_data = getattr(coordinator, "charger_data", None)
    if not piles or not charger_data:
        return []
    sensors: list[SensorEntity] = []
    piles_by_uuid = {str(p["uuid"]): p for p in piles if p.get("uuid") is not None}
    for uuid, payload in charger_data.items():
        if not isinstance(payload, dict):
            continue
        pile = piles_by_uuid.get(uuid, {})
        charger_device = {
            "uuid": f"charger_{uuid}",
            "device_name": (
                pile.get("device_name")
                or pile.get("ps_key_name")
                or pile.get("charger_name")
                or pile.get("name")
                or f"EV Charger {uuid}"
            ),
            "device_model_code": pile.get("device_model_code") or pile.get("model_name"),
            "device_sn": pile.get("device_sn") or pile.get("sn"),
        }
        device_info = build_device_info_for(coordinator, charger_device)
        for field, raw in payload.items():
            value, unit = _charger_numeric(raw)
            if value is None:
                continue
            sensors.append(SungrowChargerSensor(coordinator, uuid, str(field), device_info, unit))
    return sensors


class SungrowChargerSensor(CoordinatorEntity[SungrowPlantCoordinator], SensorEntity):
    """A single numeric field of an EV charger's realtime payload (#456).

    Read-only, diagnostic, cloud_user only. The value is read live from
    ``coordinator.charger_data`` so it tracks each poll. No ``device_class`` is set
    because the charging-pile field semantics are unverified against a live device; a
    ``unit`` is applied only when the payload provides one. A follow-up can promote the
    known power/energy fields to typed sensors once a live payload is captured.
    """

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: SungrowPlantCoordinator,
        charger_uuid: str,
        field: str,
        device_info: Any,
        unit: str | None,
    ) -> None:
        """Initialize a charger field sensor."""
        super().__init__(coordinator)
        self._charger_uuid = charger_uuid
        self._field = field
        self._attr_unique_id = f"{coordinator.plant_id}_charger_{charger_uuid}_{field}"
        # Humanise the raw field key for the entity name (no translation key: the field
        # set is dynamic and unverified, so a fixed strings.json entry can't cover it).
        self._attr_name = field.replace("_", " ").strip().title()
        self._attr_device_info = device_info
        if unit:
            self._attr_native_unit_of_measurement = unit

    @property
    def available(self) -> bool:
        """Unavailable if the poll failed or the charger dropped out of the payload."""
        return super().available and self._charger_uuid in (self.coordinator.charger_data or {})

    @property
    def native_value(self) -> float | None:
        """Return the current numeric value of this charger field."""
        payload = (self.coordinator.charger_data or {}).get(self._charger_uuid, {})
        value, _ = _charger_numeric(payload.get(self._field))
        return value
