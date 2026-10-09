"""Options flow for the Sungrow integration (#354).

Subclasses ``OptionsFlowWithReload`` so an options change reloads the entry
automatically. This replaces the old manual ``add_update_listener`` — which
also fired on every token rotation (a plain ``entry.data`` write) and reloaded
the whole integration on each refresh (#110). Because
``OptionsFlowWithReload`` forbids config-entry update listeners, none are
registered in ``__init__``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult

from ..const import (
    CONF_ENABLE_DEVICE_SENSORS,
    CONF_EXTRA_MEASURE_POINTS,
    CONF_MODBUS_DEBUG_DAILY_YIELD,
    CONF_MODBUS_HOST,
    CONF_MODBUS_PORT,
    CONF_MODBUS_SBR_UNIT,
    CONF_MODBUS_UNIT,
    CONF_SCAN_INTERVAL,
    CONF_SCHEDULE_WINDOWS,
    CONF_TRANSPORT,
    DEFAULT_MODBUS_SCAN_INTERVAL,
    DEFAULT_MODBUS_UNIT,
    DEFAULT_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    TRANSPORT_MODBUS_ONLY,
)
from ..helpers import resolve_modbus_port
from ._helpers import MODBUS_PORT_VALIDATOR, MODBUS_UNIT_VALIDATOR, _parse_extra_measure_points

# Schedule slots exposed in the options-flow UI (#359/#433). The engine reads an
# arbitrary list from ``CONF_SCHEDULE_WINDOWS`` and always has, so the only thing that
# capped users at two windows was this form. Instead of a fixed pair, the form renders
# one empty slot beyond what is already configured — so filling the last slot reveals
# another — up to ``_SCHEDULE_MAX_SLOTS``. That keeps the familiar two-slot layout for
# everyone who never needs more, with no menu to click through, and round-trips an
# existing window list unchanged.
#
# Four is the ceiling because every slot needs its own translated start/end/mode labels
# in six files; it comfortably covers the tariff shape in #433 (cheap / shoulder / peak,
# plus spare). Raising it means adding the matching labels.
_SCHEDULE_MIN_SLOTS = 2
_SCHEDULE_MAX_SLOTS = 4


def _schedule_slot_count(current_options: Mapping[str, Any]) -> int:
    """Return how many schedule slots the form should render (#433).

    One more than is configured (so there is always somewhere to add a window), never
    fewer than the historical two, and capped so a runaway list can't produce an absurd
    form.
    """
    configured = len(current_options.get(CONF_SCHEDULE_WINDOWS) or [])
    return min(max(_SCHEDULE_MIN_SLOTS, configured + 1), _SCHEDULE_MAX_SLOTS)


# Mode options offered per schedule slot, mirroring the keys accepted by
# ``sungrow.set_battery_mode`` and :mod:`..schedule`.
_SCHEDULE_MODE_OPTIONS = ("force_charge", "force_discharge")

_LOGGER = logging.getLogger(__name__)


class SungrowOptionsFlow(config_entries.OptionsFlowWithReload):
    """Handle Sungrow integration options (e.g. polling interval).

    Subclasses ``OptionsFlowWithReload`` so an options change reloads the entry
    automatically. This replaces the old manual ``add_update_listener`` — which
    also fired on every token rotation (a plain ``entry.data`` write) and reloaded
    the whole integration on each refresh (#110). Because ``OptionsFlowWithReload``
    forbids config-entry update listeners, none are registered in ``__init__``.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the integration options."""
        transport = self.config_entry.data.get(CONF_TRANSPORT)

        # A cloud-free Modbus-only entry has none of the cloud settings (API quota,
        # extra measure points, per-device fetch); show only the local poll interval (#159).
        if transport == TRANSPORT_MODBUS_ONLY:
            return await self.async_step_modbus_options(user_input)

        errors: dict[str, str] = {}
        if user_input is not None:
            # Normalise the free-text mapping into a dict before storing.
            try:
                extras = _parse_extra_measure_points(user_input.get(CONF_EXTRA_MEASURE_POINTS))
            except vol.Invalid as exc:
                errors["base"] = "invalid_extra_measure_points"
                _LOGGER.warning("Invalid extra measure points input: %s", exc)
            else:
                schedule_windows, schedule_errors = _collect_schedule_windows(
                    user_input, _schedule_slot_count(self.config_entry.options)
                )
                errors.update(schedule_errors)
                if not errors:
                    data = {**user_input, CONF_EXTRA_MEASURE_POINTS: extras}
                    data.pop(CONF_MODBUS_HOST, None)
                    data.pop(CONF_MODBUS_DEBUG_DAILY_YIELD, None)
                    # Strip the per-slot schedule fields — they're stored as a single
                    # normalised list under ``CONF_SCHEDULE_WINDOWS`` (#359). Popping by
                    # prefix (rather than counting slots) means a key for a slot this
                    # form rendered is always removed, however many it rendered.
                    for key in [k for k in data if k.startswith("schedule_")]:
                        data.pop(key, None)
                    data[CONF_SCHEDULE_WINDOWS] = schedule_windows
                    # cloud_modbus transport was retired in #348; the options flow no
                    # longer offers modbus_host on cloud entries. Local Modbus is set up
                    # via a separate ``Modbus Only`` entry instead.
                    return self.async_create_entry(title="", data=data)

        current_interval = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        current_extras = self.config_entry.options.get(CONF_EXTRA_MEASURE_POINTS, {})
        current_device_sensors = self.config_entry.options.get(CONF_ENABLE_DEVICE_SENSORS, False)
        extras_str = ",".join(f"{pid}={code}" for pid, code in current_extras.items())

        schema_fields: dict[Any, Any] = {
            vol.Required(CONF_SCAN_INTERVAL, default=current_interval): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
            ),
            vol.Optional(
                CONF_EXTRA_MEASURE_POINTS,
                default=extras_str,
                description={"suggested_value": extras_str},
            ): str,
            vol.Optional(CONF_ENABLE_DEVICE_SENSORS, default=current_device_sensors): bool,
        }

        # Local Modbus is a separate entry now (#348 retired the ``cloud_modbus``
        # transport). The options flow for a cloud entry no longer offers a
        # ``modbus_host`` field — users who want local Modbus add a ``Modbus Only``
        # entry alongside their cloud one.

        # Scheduled forced-charge / forced-discharge windows (#359). The form renders one
        # slot per configured window plus a spare; each slot is a triple of start / end /
        # mode fields. Leaving both start and end blank disables that slot (#433).
        schedule_fields = _build_schedule_slot_schema(self.config_entry.options)
        schema_fields.update(schedule_fields)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_fields),
            errors=errors,
        )

    async def async_step_modbus_options(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Options for a cloud-free Modbus-only entry: poll interval, port, debug dump (#159).

        The cloud settings (API quota, extra measure points, per-device fetch, the
        optional-Modbus-host toggle) are all meaningless here, so none are shown. The
        WiNet-S host is managed by discovery / Reconfigure, not the options flow.

        The Modbus port (#485) is offered here too so pointing an existing entry at a
        proxy doesn't need a reconfigure. It is stored only as an override — when it
        differs from the port in entry data — so options never shadow a later
        Reconfigure with a stale copy of the same value.
        """
        data_port = resolve_modbus_port({}, self.config_entry.data)
        if user_input is not None:
            options: dict[str, Any] = {
                CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                CONF_MODBUS_DEBUG_DAILY_YIELD: bool(user_input.get(CONF_MODBUS_DEBUG_DAILY_YIELD, False)),
                # 0 disables the SBR battery read; any other value is its Modbus slave id.
                CONF_MODBUS_SBR_UNIT: int(user_input.get(CONF_MODBUS_SBR_UNIT, 0) or 0),
            }
            port = int(user_input.get(CONF_MODBUS_PORT, data_port))
            if port != data_port:
                options[CONF_MODBUS_PORT] = port
            # The coordinator reads the unit from options only; store it only when it
            # differs from the default so a plain entry stays unchanged (#591).
            unit = int(user_input.get(CONF_MODBUS_UNIT, DEFAULT_MODBUS_UNIT))
            if unit != DEFAULT_MODBUS_UNIT:
                options[CONF_MODBUS_UNIT] = unit
            return self.async_create_entry(title="", data=options)
        current_interval = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_MODBUS_SCAN_INTERVAL)
        current_unit = int(self.config_entry.options.get(CONF_MODBUS_UNIT, DEFAULT_MODBUS_UNIT))
        current_debug_daily = bool(self.config_entry.options.get(CONF_MODBUS_DEBUG_DAILY_YIELD, False))
        current_port = resolve_modbus_port(self.config_entry.options, self.config_entry.data)
        current_sbr_unit = int(self.config_entry.options.get(CONF_MODBUS_SBR_UNIT, 0) or 0)
        return self.async_show_form(
            step_id="modbus_options",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current_interval): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                    vol.Optional(CONF_MODBUS_PORT, default=current_port): MODBUS_PORT_VALIDATOR,
                    vol.Optional(CONF_MODBUS_UNIT, default=current_unit): MODBUS_UNIT_VALIDATOR,
                    vol.Optional(CONF_MODBUS_DEBUG_DAILY_YIELD, default=current_debug_daily): bool,
                    # SBR/SBH battery slave id (#334); 0 = off. 0–247 is the Modbus range.
                    vol.Optional(CONF_MODBUS_SBR_UNIT, default=current_sbr_unit): vol.All(
                        vol.Coerce(int), vol.Range(min=0, max=247)
                    ),
                }
            ),
        )


# ---------------------------------------------------------------------------
# #359 schedule-window slot helpers
# ---------------------------------------------------------------------------


def _build_schedule_slot_schema(current_options: Mapping[str, Any]) -> dict[Any, Any]:
    """Build the ``vol.Optional`` fields for each schedule slot (#359).

    Each slot contributes four fields to the options form: a start and an end
    boundary, a mode dropdown, and a weekday multi-select. Defaults are
    pulled from the entry's currently-persisted ``CONF_SCHEDULE_WINDOWS`` (if any)
    so re-opening the options form shows the values the user last submitted. The
    number of slots grows with the configured list (#433).

    The boundaries are text fields rather than time pickers so they can hold a
    sun-relative boundary such as ``sunset-00:30`` as well as ``HH:MM`` (#482); the
    collector validates them with the same parser the engine uses.
    """
    from homeassistant.helpers.selector import (
        SelectOptionDict,
        SelectSelector,
        SelectSelectorConfig,
        SelectSelectorMode,
        TextSelector,
    )

    from ..schedule import SCHEDULE_DAYS

    current_windows = list(current_options.get(CONF_SCHEDULE_WINDOWS) or [])
    fields: dict[Any, Any] = {}
    for slot in range(1, _schedule_slot_count(current_options) + 1):
        row = current_windows[slot - 1] if slot - 1 < len(current_windows) else {}
        start_default = str(row.get("start") or "")
        end_default = str(row.get("end") or "")
        mode_default = str(row.get("mode") or _SCHEDULE_MODE_OPTIONS[0])
        # ``description={"suggested_value": ...}`` keeps the field empty by default
        # in the UI but pre-fills the last value on re-open; ``vol.Optional`` with an
        # empty-string default lets the user *clear* the slot to disable it.
        fields[
            vol.Optional(
                f"schedule_{slot}_start",
                description={"suggested_value": start_default} if start_default else None,
            )
        ] = TextSelector()
        fields[
            vol.Optional(
                f"schedule_{slot}_end",
                description={"suggested_value": end_default} if end_default else None,
            )
        ] = TextSelector()
        fields[
            vol.Optional(
                f"schedule_{slot}_mode",
                default=mode_default,
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value="force_charge", label="Force charge"),
                    SelectOptionDict(value="force_discharge", label="Force discharge"),
                ]
            )
        )
        # Weekday mask (#433). Every day is pre-selected, which is what a window without a
        # mask has always meant, so the default renders the previous behaviour and the
        # collector normalises an all-days selection back to "no mask".
        stored_days = row.get("days")
        days_default = (
            [str(day).strip().lower() for day in stored_days]
            if isinstance(stored_days, (list, tuple)) and stored_days
            else list(SCHEDULE_DAYS)
        )
        fields[
            vol.Optional(
                f"schedule_{slot}_days",
                default=days_default,
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=day, label=day.upper()) for day in SCHEDULE_DAYS],
                multiple=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    return fields


def _collect_schedule_windows(
    user_input: dict[str, Any],
    slots: int,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Read the per-slot fields back into a normalised ``CONF_SCHEDULE_WINDOWS`` list.

    ``slots`` must be the count the form rendered (see :func:`_schedule_slot_count`).
    Returns ``(windows, errors)``: a slot with both start and end blank is treated
    as "disabled" and simply omitted; a half-populated slot (only one of start /
    end set) is a user error surfaced as ``invalid_schedule_window`` so they can
    fix it. Overlapping windows are allowed at save time — the engine resolves
    overlaps by picking the latest-starting one.

    A slot with no weekday selected is also an error: the window could never run, and
    silently saving a schedule that never fires is worse than asking again. Selecting
    every day is the same as no mask, so it is stored without a ``days`` key (#433).

    Each boundary must parse as ``HH:MM`` or a sun-relative ``sunset-00:30`` (#482), and
    the pair must make a window the engine would accept (not zero-length, not a same-anchor
    window whose end precedes its start). Sun-relative boundaries are stored in their
    canonical form; fixed times are stored as entered, as they always have been.
    """
    from ..schedule import SCHEDULE_DAYS, ScheduleWindow, SunBoundary, parse_boundary

    windows: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    for slot in range(1, slots + 1):
        start = (user_input.get(f"schedule_{slot}_start") or "").strip()
        end = (user_input.get(f"schedule_{slot}_end") or "").strip()
        mode = (user_input.get(f"schedule_{slot}_mode") or "").strip()
        if not start and not end:
            continue  # slot disabled — legitimate
        if not start or not end:
            errors["base"] = "invalid_schedule_window"
            _LOGGER.warning("Schedule slot %d has only one of start/end filled in", slot)
            continue
        if mode not in _SCHEDULE_MODE_OPTIONS:
            errors["base"] = "invalid_schedule_window"
            _LOGGER.warning("Schedule slot %d has an unknown mode %r", slot, mode)
            continue
        raw_days = user_input.get(f"schedule_{slot}_days")
        selected = [str(day).strip().lower() for day in raw_days] if isinstance(raw_days, (list, tuple)) else []
        if isinstance(raw_days, (list, tuple)) and not selected:
            errors["base"] = "invalid_schedule_window"
            _LOGGER.warning("Schedule slot %d has no weekdays selected, so it would never run", slot)
            continue
        try:
            start_boundary = parse_boundary(start)
            end_boundary = parse_boundary(end)
            ScheduleWindow(start=start_boundary, end=end_boundary, mode=mode)
        except (ValueError, TypeError) as err:
            errors["base"] = "invalid_schedule_window"
            _LOGGER.warning("Schedule slot %d is invalid: %s", slot, err)
            continue
        if isinstance(start_boundary, SunBoundary):
            start = str(start_boundary)
        if isinstance(end_boundary, SunBoundary):
            end = str(end_boundary)
        row: dict[str, Any] = {"start": start, "end": end, "mode": mode}
        # All seven days (or a legacy field-less submission) is "every day" — omit the
        # mask so the stored row, and the engine's log lines, stay uncluttered.
        if selected and len(set(selected)) < len(SCHEDULE_DAYS):
            row["days"] = selected
        windows.append(row)
    return windows, errors
