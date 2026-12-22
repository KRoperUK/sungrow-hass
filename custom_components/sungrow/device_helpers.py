"""Device-registry helper functions for the Sungrow integration.

Extracted from ``__init__.py`` (#289) to keep the entry setup module focused on
lifecycle logic. All public names are re-exported from ``__init__`` for backward
compatibility.
"""

from __future__ import annotations

from typing import Any, Protocol

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from pysolarcloud.plants import DeviceType

from .const import CONF_TRANSPORT, DOMAIN, POINT_DEVICE_TYPE, TRANSPORT_MODBUS_ONLY


def _matches_device_type(device: dict[str, Any], target: DeviceType) -> bool:
    """Return True if a discovered device is of ``target`` type.

    pysolarcloud converts a *known* device type to a ``DeviceType`` enum, but the
    raw API (and test mocks) may present it as an int or a string, so match against
    all three representations rather than a single one.
    """
    dt = device.get("device_type")
    return dt in (target, target.value, target.name)


def select_dispatch_device(devices: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the device to attach dispatch (number/select) entities to.

    Only inverters and energy-storage systems accept charge/discharge dispatch, so
    ignore any other discovered devices (meters, EV chargers, ...). Prefer an ESS,
    then fall back to an inverter. Returns ``None`` when neither is present.
    """
    ess = [d for d in devices if _matches_device_type(d, DeviceType.ENERGY_STORAGE_SYSTEM)]
    if ess:
        return ess[0]
    inverters = [d for d in devices if _matches_device_type(d, DeviceType.INVERTER)]
    return inverters[0] if inverters else None


# Devices that can describe a plant's power rating: only inverters and energy-storage
# systems carry an inverter nameplate. Meters, communication modules and battery packs
# have model codes that resolve no rating, so they would only add noise as candidates.
_RATING_DEVICE_TYPES = (DeviceType.INVERTER, DeviceType.ENERGY_STORAGE_SYSTEM)


def select_rating_fallbacks(target: dict[str, Any] | None, devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the other devices whose nameplate can bound a dispatch slider.

    The dispatch number entities size their watt-valued sliders from the model code of
    the device they write to. iSolarCloud can label a hybrid's energy-storage device
    with the *battery* model code (e.g. ``SBH100`` rather than ``SH10RS``), which
    resolves no rating at all, so the slider fell back to the conservative default and
    clipped the range the hardware supports (#422). The plant's other inverters and
    energy-storage systems carry the real nameplate, so they are offered as fallback
    rating sources. The write target never changes — only the ceiling.
    """
    target_uuid = target.get("uuid") if target else None
    return [
        device
        for device in devices
        if device.get("uuid")
        and device.get("uuid") != target_uuid
        and any(_matches_device_type(device, rating_type) for rating_type in _RATING_DEVICE_TYPES)
    ]


def resolve_point_device(point_code: str, devices: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the single physical device a plant point belongs to, else None (=plant).

    Re-homes a flat plant sensor onto its device (#158) only when the plant has exactly
    one device of a mapped type (the "singular" rule); 0 or >1 matches keep the point on
    the plant device so genuine aggregates (e.g. total power on a 2-inverter plant) stay
    correct. Codes with no mapping also stay on the plant.
    """
    types = POINT_DEVICE_TYPE.get(point_code)
    if not types:
        return None
    matches = [d for d in devices if d.get("uuid") and any(_matches_device_type(d, t) for t in types)]
    return matches[0] if len(matches) == 1 else None


def build_device_info(
    device: dict[str, Any],
    *,
    fallback_name: str | None = None,
    via_device_id: str | None = None,
    configuration_url: str | None = None,
) -> DeviceInfo:
    """Build a device-registry entry for a physical device, nested under its parent.

    Enriches the HA device card with the model, serial number and manufacturer the
    cloud reports (``device_model_code`` / ``device_sn`` / ``factory_name`` from
    ``getDeviceListByPsId``) instead of a bare name, and nests it under its parent
    device. The uuid is stringified so the identifier matches ``_known_device_ids``
    (which keys on ``str(uuid)``) and the device isn't pruned.

    ``via_device_id`` is the parent's *registry device id* — the plant service device
    for a cloud entry, or the matching cloud plant for a local Modbus inverter. Pass
    ``None`` for a device with no parent; never point the link at a device that does
    not exist. Identifiers are only unique per config entry since Home Assistant 2026.8,
    which is why the old ``via_device=(domain, identifier)`` tuple is deprecated
    (removed in HA 2027.8) and this helper no longer emits it.
    """
    # Pass the optional fields to the constructor instead of setting them by key
    # afterwards: ``DeviceInfo`` is a dataclass since Home Assistant 2026.12 and
    # ``info["key"] = value`` is deprecated (removed in 2027.12, #601). Leaving a field
    # out keeps it unset on both the dataclass and the older TypedDict. ``optional`` is a
    # plain dict at runtime; the ``DeviceInfo`` annotation keeps mypy's TypedDict checks.
    optional: DeviceInfo = {}
    if via_device_id is not None:
        optional["via_device_id"] = via_device_id
    if configuration_url:
        optional["configuration_url"] = configuration_url
    return DeviceInfo(
        identifiers={(DOMAIN, str(device["uuid"]))},
        name=device.get("device_name") or device.get("device_model_name") or fallback_name,
        manufacturer=device.get("factory_name") or "Sungrow",
        model=device.get("device_model_code") or device.get("device_model_name"),
        serial_number=device.get("device_sn"),
        **optional,
    )


class DevicePlacementContext(Protocol):
    """The coordinator attributes that decide where a device sits in the registry.

    A Protocol rather than the concrete coordinator so ``device_helpers`` stays free of
    a circular import back to ``coordinator``.
    """

    plant_id: str
    plant_name: str
    # Set (to a possibly-empty string) only on a local Modbus entry; ``None`` on cloud.
    local_configuration_url: str | None
    # Registry device id of the parent to nest under; ``None`` means no parent.
    via_device_id: str | None


def build_device_info_for(coordinator: DevicePlacementContext, device: dict[str, Any]) -> DeviceInfo:
    """Build a physical device's registry entry, nested under the right parent.

    Cloud entries nest the device under the plant service device (the coordinator's
    ``via_device_id``). A local Modbus entry has no plant device of its own — its
    ``plant_id`` is the inverter *serial*, which is deliberately never registered — so
    it nests under a real cloud plant when one owns the same serial, and otherwise has
    no parent at all.

    Every entity platform must go through this helper. Open-coding the branch is what
    caused #383: one of seven call sites omitted the parent override and pointed the
    link at the unregistered serial, which Home Assistant warns about and will stop
    accepting.
    """
    return build_device_info(
        device,
        fallback_name=coordinator.plant_name,
        via_device_id=coordinator.via_device_id,
        configuration_url=coordinator.local_configuration_url or None,
    )


def plant_device_fields(plant_id: str, plant_name: str, console_url: str) -> DeviceInfo:
    """Return the plant "service" device's fields as plain keyword arguments.

    Used to register the plant device with ``async_get_or_create(**fields)``. Unpacking a
    ``DeviceInfo`` object with ``**`` is deprecated since Home Assistant 2026.12 (device
    infos are dataclasses), so setup unpacks this plain dict instead (#601). It is typed
    as ``DeviceInfo`` so mypy still checks the keys, but at runtime it is a plain dict.
    """
    return {
        "identifiers": {(DOMAIN, plant_id)},
        "name": plant_name,
        "manufacturer": "Sungrow",
        "entry_type": dr.DeviceEntryType.SERVICE,
        "configuration_url": console_url,
    }


def build_plant_device_info(plant_id: str, plant_name: str, console_url: str) -> DeviceInfo:
    """Build the plant "service" DeviceInfo that anchors the per-device parent links.

    Registered explicitly at setup and used as the fallback for any plant sensor that does
    not re-home onto a physical device (#158), so the plant device always exists as the
    parent even when every sensor moves onto an inverter/battery/meter.
    """
    return DeviceInfo(**plant_device_fields(plant_id, plant_name, console_url))


def find_related_cloud_plant_device_id(hass: HomeAssistant, serial: str) -> str | None:
    """Return the registry device id of the cloud plant that owns this inverter serial.

    Used so a separate Modbus-only entry can nest its local inverter under the cloud
    plant device without merging sensor values. Returns ``None`` when no cloud entry
    owns the serial (yet).
    """
    registry = dr.async_get(hass)
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get(CONF_TRANSPORT) == TRANSPORT_MODBUS_ONLY:
            continue
        inv = None
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if device.serial_number and device.serial_number == serial:
                inv = device
                break
        if inv is None:
            continue
        if inv.via_device_id:
            parent = registry.async_get(inv.via_device_id)
            if parent is not None:
                return parent.id
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if device.entry_type == dr.DeviceEntryType.SERVICE:
                return device.id
    return None


def unique_id_owned_by_other_entry(
    hass: HomeAssistant,
    platform: str,
    unique_id: str,
    entry_id: str,
) -> bool:
    """Return True when ``unique_id`` is already registered under a *different* config entry.

    HA's entity registry keys on ``(platform, domain, unique_id)``. When a user configures
    two or more Sungrow cloud entries that share the same iSolarCloud plant (e.g. duplicate
    accounts, migration in progress) each entry's ``_add_new_entities`` closure will try to
    add the same dispatch/binary entities and the second registration produces a noisy
    ``Platform sungrow does not generate unique IDs`` ERROR log per entity, per coordinator
    tick. This helper lets the platforms skip an entity silently (INFO-level) when it is
    already owned by another Sungrow entry, without touching the entry that *does* own it.

    Ownership by the current entry (or by a stale/orphaned registry entry with no
    ``config_entry_id``) still returns False so the entity is created as normal.
    """
    registry = er.async_get(hass)
    existing_entity_id = registry.async_get_entity_id(platform, DOMAIN, unique_id)
    if existing_entity_id is None:
        return False
    existing = registry.async_get(existing_entity_id)
    if existing is None or existing.config_entry_id is None:
        return False
    return existing.config_entry_id != entry_id
