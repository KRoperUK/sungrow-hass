"""Tests for the Sungrow data update coordinator."""

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed
from pysolarcloud import AuthError, PySolarCloudException
from pysolarcloud.plants import DeviceType

from custom_components.sungrow.api_rate import (
    CALL_TYPE_CONTROL,
    CALL_TYPE_USER_DEVICE_FETCH,
    ApiCallRateTracker,
)
from custom_components.sungrow.const import (
    BATTERY_DEVICE_POINTS,
    COMM_MODULE_POINTS,
    CONF_ENABLE_DEVICE_SENSORS,
    CONF_EXTRA_MEASURE_POINTS,
    CONF_MODBUS_DEBUG_DAILY_YIELD,
    CONF_MODBUS_HOST,
    CONF_MODBUS_PORT,
    CONF_MODBUS_UNIT,
    CONF_SCAN_INTERVAL,
    CONF_TRANSPORT,
    DEVICE_REFRESH_INTERVAL,
    DOMAIN,
    ESS_BATTERY_POWER_POINTS,
    ESS_OPERATING_STATUS_POINT,
    INVERTER_DIAGNOSTIC_POINTS,
    INVERTER_OPERATING_STATUS_POINT,
    METER_DEVICE_POINTS,
    TRANSPORT_MODBUS_ONLY,
)
from custom_components.sungrow.coordinator import (
    BACKOFF_MAX_INTERVAL,
    SungrowPlantCoordinator,
    describe_api_error,
    is_auth_error,
    rate_limit_retry_after,
)

from .conftest import MOCK_REALTIME_DATA


def _make_entry(options=None, data=None):
    entry = MagicMock()
    entry.options = options or {}
    entry.data = data or {}
    return entry


@pytest.fixture(autouse=True)
def _stub_periodic_refresh(request, monkeypatch):
    """Auto-stub the coordinator's device / plant-detail refresh methods.

    ``_async_update_data`` calls these on every successful poll. The narrower
    exception catches introduced by #350 no longer swallow the ``TypeError``
    raised when an under-stubbed ``MagicMock`` plants_service is awaited, so
    tests that don't care about periodic refresh would otherwise need to stub
    both methods on every mock. Instead, they no-op by default; tests that do
    test refresh behavior opt back into the real methods with
    ``@pytest.mark.real_refresh`` (see ``test_refresh_devices_*`` below).
    """
    if request.node.get_closest_marker("real_refresh"):
        return
    monkeypatch.setattr(SungrowPlantCoordinator, "_async_maybe_refresh_devices", AsyncMock(return_value=None))
    monkeypatch.setattr(SungrowPlantCoordinator, "_async_maybe_refresh_plant_detail", AsyncMock(return_value=None))


# ---------------------------------------------------------------------------
# is_auth_error
# ---------------------------------------------------------------------------


def test_is_auth_error_keyerror_is_transient():
    """A bare KeyError is not an auth error.

    pysolarcloud>=0.6.0 raises the typed TokenRefreshError (error
    ``token_refresh_failed``) on a failed refresh, so a raw KeyError is no longer
    an auth signal and is left to retry as a transient failure.
    """
    assert is_auth_error(KeyError("access_token")) is False
    assert is_auth_error(KeyError("some_other_key")) is False


def test_is_auth_error_known_pysolarcloud_error():
    """Known pysolarcloud auth error codes are treated as auth errors."""
    assert is_auth_error(PySolarCloudException({"error": "invalid_token"})) is True
    assert is_auth_error(PySolarCloudException({"error": "auth_not_initialised"})) is True


def test_is_auth_error_token_refresh_failed():
    """The typed token_refresh_failed error (pysolarcloud>=0.6 TokenRefreshError) is an auth error."""
    assert is_auth_error(PySolarCloudException({"error": "token_refresh_failed"})) is True


def test_is_auth_error_transient():
    """Transient errors are not auth errors."""
    assert is_auth_error(ConnectionError("boom")) is False
    assert is_auth_error(PySolarCloudException({"error": "server_busy"})) is False


@pytest.mark.parametrize("code", ["E00003", "E900", "E912", "E914"])
def test_is_auth_error_documented_reauth_codes(code):
    """Documented dead-credential codes are typed AuthError (0.9.0) and trigger reauth (#109/#131).

    Built via ``from_response`` — the real raise path — so the exception is an actual
    ``AuthError`` caught by ``isinstance``, not just a code-list match.
    """
    err = PySolarCloudException.from_response({"result_code": code})
    assert isinstance(err, AuthError)
    assert is_auth_error(err) is True


@pytest.mark.parametrize("code", ["E998", "E999"])
def test_is_auth_error_quota_codes_are_transient(code):
    """API quota/throttle codes (RateLimitError in 0.9.0) are transient, never reauth (#109)."""
    assert is_auth_error(PySolarCloudException.from_response({"result_code": code})) is False


@pytest.mark.parametrize("code", ["E918", "E919"])
def test_is_auth_error_whitelist_codes_are_transient(code):
    """Whitelist rejections (IP/user) are Developer-Portal config issues re-auth can't fix,
    so they must keep retrying rather than trigger reauth."""
    assert is_auth_error(PySolarCloudException({"error": code})) is False


def test_is_auth_error_e919_stays_transient_despite_autherror_typing():
    """pysolarcloud 0.9.0 types E919 as AuthError, but it's a whitelist rejection — reauth
    can't add a user to the whitelist, so it must stay transient (#131 must not regress #133)."""
    err = PySolarCloudException.from_response({"result_code": "E919"})
    assert isinstance(err, AuthError)  # the typing that would otherwise force reauth
    assert is_auth_error(err) is False  # ...guarded so it keeps retrying


def test_describe_api_error_hints():
    """Whitelist and quota codes get an actionable hint; other errors get none."""
    assert "IP whitelist" in (describe_api_error(PySolarCloudException({"error": "E918"})) or "")
    assert "user whitelist" in (describe_api_error(PySolarCloudException({"error": "E919"})) or "")
    assert "monthly" in (describe_api_error(PySolarCloudException({"error": "E998"})) or "")
    assert "hourly" in (describe_api_error(PySolarCloudException({"error": "E999"})) or "")
    assert describe_api_error(PySolarCloudException({"error": "E900"})) is None
    assert describe_api_error(ConnectionError("boom")) is None


def test_is_auth_error_unrelated_code_is_transient():
    """An unrelated/unknown error code is not an auth error."""
    assert is_auth_error(PySolarCloudException({"error": "E00007"})) is False


# ---------------------------------------------------------------------------
# _async_update_data
# ---------------------------------------------------------------------------


async def test_update_data_success(hass: HomeAssistant):
    """Successful data fetch returns plant data."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    data = await coordinator._async_update_data()

    assert data["total_active_power"]["value"] == "5.23"


async def test_update_data_holds_a_small_load_consumption_dip_across_polls(hass: HomeAssistant, monkeypatch):
    """A server-side recompute dip on total load consumption publishes the last good value (#487).

    Covers the plant payload and an ESS device payload in one coordinator, across polls:
    first value accepted, small dip held, recovery published, large drop passed through.
    """
    plant_readings = iter([8635.66, 8635.56, 8635.70, 12.0])
    device_readings = iter([500.0, 499.9, 500.2, 500.3])

    def _plant(value):
        return {
            "12345": {
                "total_load_consumption": {
                    "id": "83124",
                    "code": "total_load_consumption",
                    "value": value,
                    "unit": "kWh",
                }
            }
        }

    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=lambda *a, **k: _plant(next(plant_readings)))
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")

    async def _devices():
        return {"ess-1": {"13130": {"id": "13130", "code": "13130", "value": next(device_readings), "unit": "kWh"}}}

    monkeypatch.setattr(coordinator, "_async_fetch_device_data", _devices)

    published = []
    for _ in range(4):
        data = await coordinator._async_update_data()
        published.append((data["total_load_consumption"]["value"], coordinator.device_data["ess-1"]["13130"]["value"]))

    assert published == [
        (8635.66, 500.0),  # first values accepted
        (8635.66, 500.0),  # small dips held
        (8635.70, 500.2),  # recovery published
        (12.0, 500.3),  # a >10% drop is a genuine reset and passes through
    ]


async def test_update_data_missing_plant(hass: HomeAssistant):
    """Returns empty dict when the plant_id is not in the response."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value={"99999": {}})

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    assert await coordinator._async_update_data() == {}


async def test_update_data_transient_error_raises_update_failed(hass: HomeAssistant):
    """A transient API error raises UpdateFailed (HA retries)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=ConnectionError("API down"))

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_whitelist_error_raises_repair_and_recovery_clears_it(hass: HomeAssistant):
    """A whitelist rejection raises a Repair; a later success clears it (#153)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "E918"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, "whitelist_rejection_12345") is not None

    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    await coordinator._async_update_data()
    assert registry.async_get_issue(DOMAIN, "whitelist_rejection_12345") is None


async def test_rate_limit_error_raises_its_repair_only(hass: HomeAssistant):
    """A rate-limit rejection raises the rate_limited Repair, not the whitelist one (#153)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "E999"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None
    assert registry.async_get_issue(DOMAIN, "whitelist_rejection_12345") is None


async def test_user_rate_limit_raises_repair_and_hint(hass: HomeAssistant):
    """A rate-limited user-account main poll raises the Repair with an API hint (#564)."""
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.helpers.update_coordinator import UpdateFailed

    client = _user_client_with_extras(
        async_get_plant_detail=AsyncMock(
            side_effect=PySolarCloudException({"result_code": "E999", "result_msg": "er_freq_limit"})
        ),
    )
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), None, "12345", "Test Plant", user_auth=client)
    with pytest.raises(UpdateFailed) as exc:
        await coordinator._async_update_data()

    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None
    assert "E999" in str(exc.value)


async def test_rate_limit_backs_off_and_recovers(hass: HomeAssistant):
    """Rate-limit errors widen the poll interval; a success restores it (#156)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException.from_response({"result_code": "E999"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")
    base = coordinator.update_interval

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == base * 2
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == base * 4

    # Recover.
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    await coordinator._async_update_data()
    assert coordinator.update_interval == base


async def test_rate_limit_backoff_is_capped(hass: HomeAssistant):
    """The backed-off interval never exceeds BACKOFF_MAX_INTERVAL (#156)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException.from_response({"result_code": "E998"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")
    for _ in range(20):
        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()
    assert coordinator.update_interval == BACKOFF_MAX_INTERVAL


async def test_rate_limit_honours_the_server_suggested_backoff(hass: HomeAssistant):
    """A retry hint from iSolarCloud replaces the doubling guess (#458).

    The typed ``RateLimitError`` carries whatever delay the API advertised, so the
    integration waits as long as it was told rather than guessing.
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(
        side_effect=PySolarCloudException.from_response({"result_code": "E999", "retry_after": 900})
    )
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.update_interval == timedelta(seconds=900)

    # A second hint of the same length is idempotent rather than compounding.
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == timedelta(seconds=900)


async def test_server_suggested_backoff_respects_floor_and_cap(hass: HomeAssistant):
    """A short hint can't poll faster than configured; an absurd one can't park the entry."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(
        side_effect=PySolarCloudException.from_response({"result_code": "E999", "retry_after": 5})
    )
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    # Floored at the user's configured interval, not the 5 s the server asked for.
    assert coordinator.update_interval == timedelta(seconds=300)

    # A month-long hint is capped, so an hourly retry still picks the quota reset up.
    plants.async_get_realtime_data = AsyncMock(
        side_effect=PySolarCloudException.from_response({"result_code": "E998", "retry_after": 2_592_000})
    )
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == BACKOFF_MAX_INTERVAL


async def test_rate_limit_without_a_hint_still_doubles(hass: HomeAssistant):
    """No advertised delay → the original doubling behaviour is unchanged (#156)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException.from_response({"result_code": "E999"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")
    base = coordinator.update_interval

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.update_interval == base * 2


def test_rate_limit_retry_after_reads_only_the_typed_error():
    """The hint is taken from the typed error, and ignored when unset or nonsensical."""
    assert (
        rate_limit_retry_after(PySolarCloudException.from_response({"result_code": "E999", "retry_after": 120}))
        == 120.0
    )
    assert rate_limit_retry_after(PySolarCloudException.from_response({"result_code": "E999"})) is None
    assert rate_limit_retry_after(PySolarCloudException.from_response({"result_code": "E919"})) is None
    assert rate_limit_retry_after(ConnectionError("blip")) is None


async def test_non_rate_limit_error_does_not_back_off(hass: HomeAssistant):
    """A plain connection error leaves the poll interval untouched (#156)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=ConnectionError("blip"))
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")
    base = coordinator.update_interval

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.update_interval == base


async def test_transient_error_preserves_rate_limit_backoff_and_repair(hass: HomeAssistant):
    """A transient error during an active rate-limit must not reset the backoff or clear the Repair.

    Regression: a single interleaved ConnectionError/TimeoutError used to snap the
    interval back to base and dismiss the rate_limited Repair, so the integration
    immediately resumed 5-minute polling and re-tripped the quota (#153/#156).
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException.from_response({"result_code": "E999"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant")
    base = coordinator.update_interval
    registry = ir.async_get(hass)

    # Rate-limited: back off and raise the Repair.
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == base * 2
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None

    # A transient network error must NOT undo the backoff or clear the Repair.
    plants.async_get_realtime_data = AsyncMock(side_effect=ConnectionError("blip"))
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == base * 2
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None

    # Only a real success restores the interval and clears the Repair.
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    await coordinator._async_update_data()
    assert coordinator.update_interval == base
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is None


async def test_transient_failure_keeps_last_good_within_grace(hass: HomeAssistant):
    """A brief poll failure keeps the last-good data instead of flapping unavailable (#152)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    await coordinator.async_refresh()
    assert coordinator.last_update_success is True
    good = coordinator.data

    # The next poll fails transiently, within the grace window.
    plants.async_get_realtime_data = AsyncMock(side_effect=ConnectionError("blip"))
    await coordinator.async_refresh()

    assert coordinator.last_update_success is True  # stayed available
    assert coordinator.data == good  # served the last-good data


async def test_transient_failure_raises_after_grace(hass: HomeAssistant):
    """Once the last success is older than the grace window, entities go unavailable (#152)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    await coordinator.async_refresh()
    assert coordinator.last_update_success is True

    # Pretend the last success was long ago, then fail.
    coordinator._last_successful_update = hass.loop.time() - 100000
    plants.async_get_realtime_data = AsyncMock(side_effect=ConnectionError("down"))
    await coordinator.async_refresh()

    assert coordinator.last_update_success is False


async def test_auth_error_not_debounced_within_grace(hass: HomeAssistant):
    """An auth error still triggers reauth immediately, even inside the grace window (#152)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    await coordinator.async_refresh()  # success -> within grace, has last-good data

    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "invalid_token"}))
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_update_data_auth_error_raises_config_entry_auth_failed(hass: HomeAssistant):
    """A failed token refresh raises ConfigEntryAuthFailed (triggers reauth)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "token_refresh_failed"}))

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_update_data_whitelist_error_surfaces_hint(hass: HomeAssistant):
    """An IP-whitelist rejection retries (UpdateFailed) with an actionable message, not reauth."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "E918"}))

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(UpdateFailed, match="IP whitelist"):
        await coordinator._async_update_data()


async def test_update_data_pysolarcloud_auth_error_raises_config_entry_auth_failed(hass: HomeAssistant):
    """A pysolarcloud invalid_token error raises ConfigEntryAuthFailed."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "invalid_token"}))

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_update_data_pysolarcloud_transient_error_raises_update_failed(hass: HomeAssistant):
    """A pysolarcloud server_busy error raises UpdateFailed."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=PySolarCloudException({"error": "server_busy"}))

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_update_data_keyerror_raises_update_failed(hass: HomeAssistant):
    """A bare KeyError is treated as a transient UpdateFailed, not an auth error."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(side_effect=KeyError("some_other_key"))

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


# ---------------------------------------------------------------------------
# Device list refresh (dynamic / stale devices)
# ---------------------------------------------------------------------------


@pytest.mark.real_refresh
async def test_refresh_devices_updates_list(hass: HomeAssistant):
    """Each poll refreshes the plant's device list so new devices are picked up."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value={"12345": {}})
    plants.async_get_plant_devices = AsyncMock(return_value=[{"uuid": "new-dev"}])
    plants.async_get_plant_details = AsyncMock(return_value=[])

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices=[])
    await coordinator._async_update_data()

    assert coordinator.devices == [{"uuid": "new-dev"}]


@pytest.mark.real_refresh
async def test_refresh_devices_failure_keeps_previous_list(hass: HomeAssistant):
    """A device-list fetch failure keeps the previous list (best effort, non-fatal)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value={"12345": {}})
    plants.async_get_plant_devices = AsyncMock(side_effect=ClientError("boom"))
    plants.async_get_plant_details = AsyncMock(return_value=[])

    coordinator = SungrowPlantCoordinator(
        hass, _make_entry(), plants, "12345", "Test Plant", devices=[{"uuid": "keep"}]
    )
    await coordinator._async_update_data()

    assert coordinator.devices == [{"uuid": "keep"}]


@pytest.mark.real_refresh
async def test_device_list_refresh_is_throttled(hass: HomeAssistant):
    """The device list is refreshed on the first poll, then only once the interval elapses (#115)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value={"12345": {}})
    plants.async_get_plant_devices = AsyncMock(return_value=[{"uuid": "dev"}])
    plants.async_get_plant_details = AsyncMock(return_value=[])

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices=[])

    # First poll always refreshes.
    await coordinator._async_update_data()
    assert plants.async_get_plant_devices.await_count == 1

    # A second poll within the interval does NOT re-fetch the device list.
    await coordinator._async_update_data()
    assert plants.async_get_plant_devices.await_count == 1

    # Once the interval has elapsed, the next poll refreshes again.
    coordinator._last_device_refresh -= DEVICE_REFRESH_INTERVAL + 1
    await coordinator._async_update_data()
    assert plants.async_get_plant_devices.await_count == 2


async def test_poll_timeout_raises_update_failed(hass: HomeAssistant):
    """A hung realtime request times out and surfaces as a transient UpdateFailed (#115)."""

    async def _hang(*args, **kwargs):
        await asyncio.sleep(10)

    plants = MagicMock()
    plants.async_get_realtime_data = _hang

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    coordinator._poll_timeout = 0.01
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


# ---------------------------------------------------------------------------
# scan interval from options
# ---------------------------------------------------------------------------


async def test_scan_interval_uses_default(hass: HomeAssistant):
    """Default scan interval is 300 seconds."""
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), MagicMock(), "1", "P")
    assert coordinator.update_interval.total_seconds() == 300


async def test_scan_interval_from_options(hass: HomeAssistant):
    """Scan interval option (in seconds) overrides the default."""
    entry = _make_entry({CONF_SCAN_INTERVAL: 30})
    coordinator = SungrowPlantCoordinator(hass, entry, MagicMock(), "1", "P")
    assert coordinator.update_interval.total_seconds() == 30


async def test_extra_measure_points_passed_to_api(hass: HomeAssistant):
    """Extra measure points from options are forwarded to pysolarcloud."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value={"12345": {}})

    entry = _make_entry({CONF_EXTRA_MEASURE_POINTS: {"99999": "battery_charge_power"}})
    coordinator = SungrowPlantCoordinator(hass, entry, plants, "12345", "Test Plant")
    await coordinator._async_update_data()

    plants.async_get_realtime_data.assert_awaited_once_with(
        ["12345"], extra_measure_points={"99999": "battery_charge_power"}
    )


async def test_extra_measure_points_empty_passes_none(hass: HomeAssistant):
    """When no extra measure points are configured, None is passed to the API."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value={"12345": {}})

    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant")
    await coordinator._async_update_data()

    plants.async_get_realtime_data.assert_awaited_once_with(["12345"], extra_measure_points=None)


# ---------------------------------------------------------------------------
# Per-device realtime (issue #74)
# ---------------------------------------------------------------------------


async def test_device_data_fetched_when_enabled(hass: HomeAssistant):
    """With the option on, per-device realtime is fetched and stored on the coordinator."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(
        return_value={"chg-1": {"ev_charger_power": {"code": "ev_charger_power", "value": "7.2"}}}
    )
    devices = [{"uuid": "chg-1", "device_type": 999}]  # unknown type left as raw int
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    assert coordinator.device_data["chg-1"]["ev_charger_power"]["value"] == "7.2"
    plants.async_get_device_realtime.assert_awaited_once()


async def test_device_data_not_fetched_when_disabled(hass: HomeAssistant):
    """With the option off, a non-inverter device (no operating status) isn't requested."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "chg-1", "device_type": 999}]
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices)

    await coordinator._async_update_data()

    assert coordinator.device_data == {}
    plants.async_get_device_realtime.assert_not_awaited()


async def test_device_endpoint_unavailable_blacklists_the_type(hass: HomeAssistant):
    """``DeviceEndpointUnavailable`` marks the type unsupported so later polls skip it (#288).

    pysolarcloud 0.18 raises this when the account/region has no per-device endpoint at
    all — a permanent capability gap, so asking again on every poll would only burn API
    quota.
    """
    from pysolarcloud import DeviceEndpointUnavailable

    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(side_effect=DeviceEndpointUnavailable({"result_code": "E996"}))
    devices = [{"uuid": "chg-1", "device_type": 999}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    assert coordinator.device_data == {}
    assert 999 in coordinator._unsupported_device_types

    # The second poll must not ask for the same type again.
    plants.async_get_device_realtime.reset_mock()
    await coordinator._async_update_data()
    plants.async_get_device_realtime.assert_not_awaited()


async def test_empty_device_result_is_retried_not_blacklisted(hass: HomeAssistant):
    """An empty (but successful) result stays retryable — it means "no points yet" (#405).

    Before pysolarcloud 0.18 an empty dict was indistinguishable from an unavailable
    endpoint, so a single quiet poll blacklisted the device type for the whole session
    and its sensors never appeared. Only a genuine capability gap may blacklist now.
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "chg-1", "device_type": 999}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()
    assert coordinator._unsupported_device_types == set()

    await coordinator._async_update_data()
    assert plants.async_get_device_realtime.await_count == 2


async def test_operating_status_fetched_for_inverter_when_disabled(hass: HomeAssistant):
    """Even with device sensors off, an inverter's operating status is fetched (#182).

    This is what lets the Fault binary sensor show a reason without the full device-
    sensor set enabled; only the single operating-status point is requested.
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(
        return_value={"inv-1": {"operating_status": {"id": "29", "code": "operating_status", "value": "64"}}}
    )
    devices = [{"uuid": "inv-1", "device_type": DeviceType.INVERTER, "ps_key": "12345_1_1_1"}]
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices)

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra == {"29": "operating_status"}  # only operating status, none of the heavy sets
    assert coordinator.device_data["inv-1"]["operating_status"]["value"] == "64"


async def test_operating_status_uses_13146_for_ess_when_disabled(hass: HomeAssistant):
    """ESS/hybrid operating status is requested on point 13146, not the inverter point (#182).

    Battery charge/discharge power points are also always requested (#31).
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "ess-1", "device_type": DeviceType.ENERGY_STORAGE_SYSTEM, "ps_key": "12345_14_1_1"}]
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices)

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra == {
        "13146": "operating_status",
        "13126": "battery_charge_power",
        "13150": "battery_discharge_power",
    }


async def test_ess_operating_status_avoids_point29_collision(hass: HomeAssistant):
    """An ESS with device sensors ON requests 13146 for operating status, not point 29.

    Both 29 and 13146 map to the "operating_status" code, so requesting both would let
    one silently overwrite the other in the per-device merge, flapping the reason (#182).
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "ess-1", "device_type": DeviceType.ENERGY_STORAGE_SYSTEM, "ps_key": "12345_14_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["13146"] == "operating_status"
    assert "29" not in extra  # inverter operating-status point dropped for ESS (no collision)
    # The rest of the inverter diagnostic set is still requested.
    assert extra["14"] == "total_dc_power"


async def test_hybrid_typed_as_inverter_requests_battery_power(hass: HomeAssistant):
    """A hybrid the cloud types as a plain INVERTER still gets battery power points (#251).

    The model code (SH10RT-20) says it has a battery, so charge/discharge power is
    requested even though the device type is INVERTER and per-device sensors are off.
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [
        {
            "uuid": "inv-1",
            "device_type": DeviceType.INVERTER,
            "device_model_code": "SH10RT-20",
            "ps_key": "12345_1_1_1",
        }
    ]
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices)

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["29"] == "operating_status"  # inverter-typed -> inverter status point
    assert extra["13126"] == "battery_charge_power"
    assert extra["13150"] == "battery_discharge_power"


async def test_string_inverter_never_requests_battery_power(hass: HomeAssistant):
    """An SG string inverter (no battery) is not asked for battery power points (#251)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [
        {
            "uuid": "inv-1",
            "device_type": DeviceType.INVERTER,
            "device_model_code": "SG3.6RS",
            "ps_key": "12345_1_1_1",
        }
    ]
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", devices)

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra == {"29": "operating_status"}
    assert "13126" not in extra
    assert "13150" not in extra


async def test_sh_model_uses_hybrid_mppt_range(hass: HomeAssistant):
    """An SH hybrid (even typed INVERTER) requests the hybrid MPPT range, not points 5-10 (#251)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [
        {
            "uuid": "inv-1",
            "device_type": DeviceType.INVERTER,
            "device_model_code": "SH10RT-20",
            "ps_key": "12345_1_1_1",
        }
    ]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    # Hybrid MPPT range (13xxx) is requested; the string-inverter ids (5-10) are dropped.
    assert extra["13001"] == "mppt1_voltage"
    assert "5" not in extra
    assert "7" not in extra
    # Battery device points are requested too (model has a battery).
    assert extra["58604"] == "battery_level"


async def test_sg_model_uses_string_mppt_range(hass: HomeAssistant):
    """An SG string inverter keeps the string MPPT range (points 5-10), not the 13xxx range (#251)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [
        {
            "uuid": "inv-1",
            "device_type": DeviceType.INVERTER,
            "device_model_code": "SG3.6RS",
            "ps_key": "12345_1_1_1",
        }
    ]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["5"] == "mppt1_voltage"
    assert extra["7"] == "mppt2_voltage"
    assert "13001" not in extra
    # No battery device points for a string inverter.
    assert "58604" not in extra


async def test_device_data_best_effort_on_error(hass: HomeAssistant):
    """A failing device type is skipped without failing the whole update."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)

    async def _realtime(plant_id, device_type, **kwargs):
        if getattr(device_type, "value", device_type) == 999:
            raise ClientError("charger endpoint down")
        return {"inv-1": {"foo": {"code": "foo", "value": "1"}}}

    plants.async_get_device_realtime = AsyncMock(side_effect=_realtime)
    devices = [
        {"uuid": "inv-1", "device_type": DeviceType.INVERTER},
        {"uuid": "chg-1", "device_type": 999},
    ]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    # Must not raise even though one device type errors.
    await coordinator._async_update_data()

    assert "inv-1" in coordinator.device_data
    assert "chg-1" not in coordinator.device_data


async def test_device_data_forwards_ps_key_list(hass: HomeAssistant):
    """Each device's ps_key is forwarded so getDeviceRealTimeData isn't rejected (009)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [
        {"uuid": "inv-1", "device_type": DeviceType.INVERTER, "ps_key": "12345_1_1_1"},
        {"uuid": "inv-2", "device_type": DeviceType.INVERTER, "ps_key": "12345_1_1_2"},
    ]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    plants.async_get_device_realtime.assert_awaited_once()
    assert plants.async_get_device_realtime.await_args.kwargs["ps_key_list"] == ["12345_1_1_1", "12345_1_1_2"]


async def test_device_data_requests_inverter_diagnostic_points(hass: HomeAssistant):
    """Inverter/ESS device realtime is asked for the diagnostic points (#149)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "inv-1", "device_type": DeviceType.INVERTER, "ps_key": "12345_1_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["29"] == "operating_status"
    assert extra["14"] == "total_dc_power"
    assert "5" in extra  # MPPT1 voltage
    # Grid-side health points added in #179.
    assert extra["18"] == "phase_a_voltage"
    assert extra["26"] == "power_factor"
    assert extra["95"] == "bus_voltage"


async def test_device_data_diagnostic_points_only_for_inverter(hass: HomeAssistant):
    """A non-inverter device is not asked for inverter diagnostic points (#149)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "chg-1", "device_type": 999, "ps_key": "12345_999_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra is None or "29" not in extra


async def test_device_data_requests_battery_points_for_battery_device(hass: HomeAssistant):
    """A battery device is asked for the battery points, not the inverter-only ones (#154)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "bat-1", "device_type": DeviceType.BATTERY, "ps_key": "12345_43_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["58604"] == "battery_level"
    assert extra["58606"] == "battery_total_charge_energy"
    assert "29" not in extra  # not the inverter operating-status point


async def test_device_data_requests_meter_points_for_meter_device(hass: HomeAssistant):
    """A meter device is asked for the meter points, not the inverter/battery ones (#179)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "meter-1", "device_type": DeviceType.METER, "ps_key": "12345_7_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["8018"] == "meter_active_power"
    assert extra["8064"] == "meter_frequency"
    assert "29" not in extra  # not the inverter operating-status point
    assert "58604" not in extra  # not the battery points


async def test_device_data_ess_gets_both_inverter_and_battery_points(hass: HomeAssistant):
    """An ESS device reports both the inverter and the battery points (#149/#154)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "ess-1", "device_type": DeviceType.ENERGY_STORAGE_SYSTEM, "ps_key": "12345_14_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert "13146" in extra  # ESS operating status (inverter point 29 dropped to avoid a collision)
    assert "29" not in extra
    assert "14" in extra  # inverter DC power — the rest of the diagnostic set still applies
    assert "58604" in extra  # battery level


async def test_device_data_requests_comm_module_points(hass: HomeAssistant):
    """A communication module is asked for the WLAN/signal points (#149)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "comm-1", "device_type": DeviceType.COMMUNICATION_MODULE, "ps_key": "12345_22_247_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    assert extra["23014"] == "wlan_signal_strength"
    assert "29" not in extra  # not the inverter points


async def test_device_data_dedupes_device_types(hass: HomeAssistant):
    """Two devices of the same type trigger a single per-type fetch."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [
        {"uuid": "inv-1", "device_type": DeviceType.INVERTER},
        {"uuid": "inv-2", "device_type": DeviceType.INVERTER},
    ]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    plants.async_get_device_realtime.assert_awaited_once()


# ---------------------------------------------------------------------------
# Plant detail (#178)
# ---------------------------------------------------------------------------


@pytest.mark.real_refresh
async def test_plant_detail_fetched_and_stored(hass: HomeAssistant):
    """The plant-detail fields are fetched during a poll and stored on the coordinator (#178)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_plant_devices = AsyncMock(return_value=[])
    plants.async_get_plant_details = AsyncMock(
        return_value=[{"alarm_count": 0, "fault_count": 1, "install_power": 3600.0, "power_price_unit": "GBP"}]
    )
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", [])

    await coordinator._async_update_data()

    assert coordinator.plant_detail["install_power"] == 3600.0
    assert coordinator.plant_detail["fault_count"] == 1
    plants.async_get_plant_details.assert_awaited()


@pytest.mark.real_refresh
async def test_plant_detail_best_effort_on_error(hass: HomeAssistant):
    """A failing plant-detail fetch doesn't fail the whole poll (#178)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_plant_devices = AsyncMock(return_value=[])
    plants.async_get_plant_details = AsyncMock(side_effect=ClientError("detail endpoint down"))
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), plants, "12345", "Test Plant", [])

    await coordinator._async_update_data()  # must not raise

    assert coordinator.plant_detail == {}


# ---------------------------------------------------------------------------
# Local Modbus transport (#159)
# ---------------------------------------------------------------------------


async def test_build_modbus_client_only_for_modbus_only_entry(hass: HomeAssistant):
    """Modbus client is built for transport=modbus_only with a host, never for cloud entries."""
    from custom_components.sungrow.const import CONF_MODEL

    local = _make_entry(
        options={CONF_MODBUS_PORT: 1502, CONF_MODBUS_UNIT: 2},
        data={
            CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY,
            CONF_MODBUS_HOST: "10.0.0.5",
        },
    )
    client = SungrowPlantCoordinator._build_modbus_client(local)
    assert client is not None
    assert (client.host, client.port, client.unit) == ("10.0.0.5", 1502, 2)
    assert client.model == "sg_rs"  # unknown/blank model → default

    hybrid = _make_entry(
        data={
            CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY,
            CONF_MODBUS_HOST: "10.0.0.6",
            CONF_MODEL: "SH10RT-20",
        }
    )
    hybrid_client = SungrowPlantCoordinator._build_modbus_client(hybrid)
    assert hybrid_client is not None
    assert hybrid_client.model == "sh_rt"  # model string seeds the register map (#219)
    assert hybrid_client._configured_model == "SH10RT-20"  # noqa: SLF001

    # Cloud entry with leftover hybrid host must NOT get a client.
    hybrid_leftover = _make_entry({CONF_MODBUS_HOST: "10.0.0.5"})
    assert SungrowPlantCoordinator._build_modbus_client(hybrid_leftover) is None


def test_no_modbus_client_when_host_blank():
    """No host (or a blank host) means no Modbus client on a local entry."""
    assert SungrowPlantCoordinator._build_modbus_client(_make_entry()) is None
    assert (
        SungrowPlantCoordinator._build_modbus_client(
            _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: ""})
        )
        is None
    )


async def test_close_modbus_releases_client(hass: HomeAssistant):
    """close_modbus closes the underlying client and clears the coordinator handle."""
    from custom_components.sungrow.const import CONF_MODEL

    entry = _make_entry(
        data={
            CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY,
            CONF_MODBUS_HOST: "10.0.0.5",
            CONF_MODEL: "SG3.6RS",
        }
    )
    mock_client = MagicMock()
    with patch("custom_components.sungrow.modbus.SungrowModbusClient", return_value=mock_client):
        coordinator = SungrowPlantCoordinator(hass, entry, None, "p1", "Plant", [])
    client = MagicMock()
    coordinator._modbus_client = client  # noqa: SLF001
    coordinator.close_modbus()
    client.close.assert_called_once()
    assert coordinator._modbus_client is None  # noqa: SLF001
    # Idempotent when already closed.
    coordinator.close_modbus()


async def test_modbus_debug_daily_yield_gated(hass: HomeAssistant):
    """Raw daily_yield register dump is only captured when the debug option is on."""
    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN", "SG")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value={"raw": {"5002": 1}})

    # Default: off → clear / skip capture.
    await coordinator._async_capture_daily_yield_diagnostic()
    assert coordinator.daily_yield_diagnostic is None
    coordinator._modbus_client.async_read_daily_yield_diagnostic.assert_not_awaited()

    # Opt-in.
    entry.options = {CONF_MODBUS_DEBUG_DAILY_YIELD: True}
    await coordinator._async_capture_daily_yield_diagnostic()
    assert coordinator.daily_yield_diagnostic == {"raw": {"5002": 1}}


async def test_sbr_battery_merged_as_device_when_enabled(hass: HomeAssistant):
    """With an SBR slave id set, the battery is read and merged as its own device (#334)."""
    from custom_components.sungrow.const import CONF_MODBUS_SBR_UNIT

    entry = _make_entry(
        data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"},
        options={CONF_MODBUS_SBR_UNIT: 200},
    )
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-SBR", "SG")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.async_read_sbr_battery = AsyncMock(
        return_value={
            "sbr_battery_soc": {"code": "sbr_battery_soc", "value": 72.6, "unit": "%", "source": "modbus"},
            "sbr_total_battery_charge": {
                "code": "sbr_total_battery_charge",
                "value": 1530.0,
                "unit": "kWh",
                "source": "modbus",
            },
        }
    )

    await coordinator._async_refresh_sbr_battery()

    coordinator._modbus_client.async_read_sbr_battery.assert_awaited_once_with(200)
    assert coordinator.device_data["sbr_battery_200"]["sbr_battery_soc"]["value"] == 72.6
    # The pack is registered as a device so the entity builder gives it its own device.
    assert any(d.get("uuid") == "sbr_battery_200" for d in coordinator.devices)


async def test_sbr_battery_skipped_when_unset(hass: HomeAssistant):
    """No SBR read when no slave id is configured (the feature's opt-in) (#334)."""
    from custom_components.sungrow.const import CONF_MODBUS_SBR_UNIT

    entry = _make_entry(
        data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"},
        options={CONF_MODBUS_SBR_UNIT: 0},
    )
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-SBR2", "SG")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.async_read_sbr_battery = AsyncMock(return_value={})

    await coordinator._async_refresh_sbr_battery()
    coordinator._modbus_client.async_read_sbr_battery.assert_not_awaited()
    assert coordinator.device_data == {}


async def test_modbus_derives_daily_yield_from_total(hass: HomeAssistant):
    """When Modbus supplies total_yield, daily_yield is total − start-of-day baseline (#223)."""
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-DY", "SG")
    coordinator._modbus_client = MagicMock()
    # SG-RS wire 5002 is the register that never resets, so this family derives (#382).
    coordinator._modbus_client.model = "sg_rs"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_yield": {"code": "total_yield", "value": 6467.0, "unit": "kWh", "source": "modbus"},
            "daily_yield": {"code": "daily_yield", "value": 201.6, "unit": "kWh", "source": "modbus"},
        }
    )
    # Pretend we already saw 6462 earlier today.
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline(
        baseline=6462.0, baseline_date=date(2026, 7, 13), last_total=6462.0
    )
    # Avoid Store I/O in the unit test.
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)

    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(2026, 7, 13)
        data = await coordinator._async_modbus_only_update()

    assert data["daily_yield"]["value"] == 5.0
    assert data["daily_yield"]["source"] == "modbus_derived"
    assert data["total_yield"]["value"] == 6467.0
    # Only last_total moved (the baseline is unchanged), so nothing is written (#527).
    coordinator._daily_yield_store.async_save.assert_not_awaited()


async def test_modbus_sh_keeps_raw_daily_yield(hass: HomeAssistant):
    """SH hybrids reset wire 13001 nightly, so the raw register is kept as-is (#382).

    Deriving here would under-report until the first midnight after install, because
    the persisted baseline starts at whatever the lifetime total happened to be.
    """
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-SH", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_yield": {"code": "total_yield", "value": 1492.0, "unit": "kWh", "source": "modbus"},
            "daily_yield": {"code": "daily_yield", "value": 31.3, "unit": "kWh", "source": "modbus"},
        }
    )
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline(
        baseline=1400.0, baseline_date=date(2026, 7, 13), last_total=1400.0
    )
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)

    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(2026, 7, 13)
        data = await coordinator._async_modbus_only_update()

    # Raw register value survives; no derived override, no baseline write.
    assert data["daily_yield"]["value"] == 31.3
    assert data["daily_yield"]["source"] == "modbus"
    coordinator._daily_yield_store.async_save.assert_not_awaited()


async def test_modbus_derives_daily_import_from_lifetime_total(hass: HomeAssistant):
    """A flat-0 daily-import register is filled in from total_imported_energy (#471)."""
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-GRID", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_imported_energy": {
                "code": "total_imported_energy",
                "value": 6470.0,
                "unit": "kWh",
                "source": "modbus",
            },
            # The SH daily-import register reports a flat 0 (#401).
            "daily_imported_energy": {"code": "daily_imported_energy", "value": 0.0, "unit": "kWh", "source": "modbus"},
        }
    )
    # SH hybrids keep the raw daily_yield register, so the yield derivation stays out of it.
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    # Pretend we already saw 6462 earlier today.
    coordinator._energy_daily_baseline_loaded = True
    coordinator._energy_daily_state = DerivedDailyEnergyState(
        baselines={
            "total_imported_energy": DerivedDailyBaseline(
                baseline=6462.0, baseline_date=date(2026, 9, 20), last_total=6462.0
            )
        }
    )
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)

    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(2026, 9, 20)
        data = await coordinator._async_modbus_only_update()

    assert data["daily_imported_energy"]["value"] == 8.0
    assert data["daily_imported_energy"]["source"] == "modbus_derived"
    assert data["total_imported_energy"]["value"] == 6470.0
    # Only last_total moved (the baseline is unchanged), so nothing is written (#527).
    coordinator._energy_daily_store.async_save.assert_not_awaited()


async def test_modbus_takes_over_a_live_daily_import_register_without_losing_the_day(hass: HomeAssistant):
    """A counting register is replaced by the derived value, seeded so the day is intact (#471).

    The takeover is unconditional once the lifetime counter exists, so the entity's
    source — and therefore its classification — is stable across restarts. Seeding from
    the device's own figure means the reading doesn't drop to 0 mid-day.
    """
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-GRID2", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_imported_energy": {
                "code": "total_imported_energy",
                "value": 6470.0,
                "unit": "kWh",
                "source": "modbus",
            },
            "daily_imported_energy": {
                "code": "daily_imported_energy",
                "value": 12.4,
                "unit": "kWh",
                "source": "modbus",
            },
        }
    )
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._energy_daily_baseline_loaded = True
    coordinator._energy_daily_state = DerivedDailyEnergyState()
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)

    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(2026, 9, 20)
        data = await coordinator._async_modbus_only_update()

    # Same figure the device reported, now sourced (and classified) as derived.
    assert data["daily_imported_energy"]["value"] == 12.4
    assert data["daily_imported_energy"]["source"] == "modbus_derived"
    # The baseline still advanced to the lifetime total, ready for the next midnight.
    coordinator._energy_daily_store.async_save.assert_awaited()


async def test_modbus_holds_a_glitched_grid_counter_instead_of_spiking_the_dashboard(hass: HomeAssistant):
    """A lifetime counter that jumps impossibly is ignored, and the warning is not repeated.

    A disconnected smart meter makes the inverter answer these registers with garbage
    (mkaiser#692). Without this the derived daily figure would spike into the Energy
    dashboard, and a persistently broken meter would warn on every poll.
    """
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-GRID4", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_imported_energy": {
                "code": "total_imported_energy",
                # Sentinel-ish garbage, as a disconnected meter produces.
                "value": 4_294_967.0,
                "unit": "kWh",
                "source": "modbus",
            },
            "daily_imported_energy": {
                "code": "daily_imported_energy",
                "value": 1.5,
                "unit": "kWh",
                "source": "modbus",
            },
        }
    )
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._energy_daily_baseline_loaded = True
    coordinator._energy_daily_state = DerivedDailyEnergyState(
        baselines={
            "total_imported_energy": DerivedDailyBaseline(
                baseline=6462.0, baseline_date=date(2026, 9, 20), last_total=6470.0
            )
        }
    )
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)
    # Stand in for a previous successful poll: without an elapsed time the guard fails
    # open by design (a restart must never reject a real catch-up).
    coordinator._last_successful_update = hass.loop.time() - 30

    with (
        patch("custom_components.sungrow.coordinator.dt_util") as mock_dt,
        patch("custom_components.sungrow.coordinator._LOGGER") as mock_log,
    ):
        mock_dt.now.return_value.date.return_value = date(2026, 9, 20)
        first = await coordinator._async_modbus_only_update()
        second = await coordinator._async_modbus_only_update()

    # The register's own (sane) figure stands in; no derived spike, no baseline movement.
    assert first["daily_imported_energy"]["value"] == 1.5
    assert first["daily_imported_energy"]["source"] == "modbus"
    assert coordinator._energy_daily_state.baselines["total_imported_energy"].last_total == 6470.0
    coordinator._energy_daily_store.async_save.assert_not_awaited()
    assert mock_log.warning.call_count == 1
    # A second poll through the same glitch must not warn again.
    assert second["daily_imported_energy"]["value"] == 1.5
    assert mock_log.warning.call_count == 1


async def test_modbus_derives_daily_battery_energy_from_the_lifetime_counters(hass: HomeAssistant):
    """The daily battery registers are replaced by the lifetime-counter derivation (#486).

    A non-resetting raw register (here a multi-day 87.3 kWh) no longer reaches the entity;
    the derived figure is what the Energy dashboard consumes.
    """
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-BATT1", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_battery_charge": {
                "code": "total_battery_charge",
                "value": 1250.4,
                "unit": "kWh",
                "source": "modbus",
            },
            "daily_battery_charge": {"code": "daily_battery_charge", "value": 87.3, "unit": "kWh", "source": "modbus"},
            "total_battery_discharge": {
                "code": "total_battery_discharge",
                "value": 1100.0,
                "unit": "kWh",
                "source": "modbus",
            },
            "daily_battery_discharge": {
                "code": "daily_battery_discharge",
                "value": 80.0,
                "unit": "kWh",
                "source": "modbus",
            },
        }
    )
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._energy_daily_baseline_loaded = True
    coordinator._energy_daily_state = DerivedDailyEnergyState(
        baselines={
            "total_battery_charge": DerivedDailyBaseline(
                baseline=1240.0, baseline_date=date(2026, 9, 20), last_total=1249.0
            ),
            "total_battery_discharge": DerivedDailyBaseline(
                baseline=1093.5, baseline_date=date(2026, 9, 20), last_total=1099.0
            ),
        }
    )
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)

    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(2026, 9, 20)
        data = await coordinator._async_modbus_only_update()

    assert data["daily_battery_charge"]["value"] == 10.4
    assert data["daily_battery_charge"]["source"] == "modbus_derived"
    assert data["daily_battery_charge"]["raw_register_value"] == 87.3
    assert data["daily_battery_discharge"]["value"] == 6.5
    assert data["daily_battery_discharge"]["source"] == "modbus_derived"
    # Only last_total moved (the baselines are unchanged), so nothing is written (#527).
    coordinator._energy_daily_store.async_save.assert_not_awaited()


async def test_modbus_holds_a_battery_counter_against_the_battery_ceiling(hass: HomeAssistant):
    """A battery counter is judged against the battery ceiling and warned with its own hint.

    0.6 kWh in 30 s (72 kW) is within the grid ceiling but no battery the local maps
    cover could absorb it, so the battery counter is held while the grid one derives.
    """
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-BATT2", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_battery_charge": {
                "code": "total_battery_charge",
                "value": 1250.6,
                "unit": "kWh",
                "source": "modbus",
            },
            "daily_battery_charge": {"code": "daily_battery_charge", "value": 10.0, "unit": "kWh", "source": "modbus"},
            "total_imported_energy": {
                "code": "total_imported_energy",
                "value": 6470.6,
                "unit": "kWh",
                "source": "modbus",
            },
        }
    )
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._energy_daily_baseline_loaded = True
    coordinator._energy_daily_state = DerivedDailyEnergyState(
        baselines={
            "total_battery_charge": DerivedDailyBaseline(
                baseline=1240.0, baseline_date=date(2026, 9, 20), last_total=1250.0
            ),
            "total_imported_energy": DerivedDailyBaseline(
                baseline=6462.0, baseline_date=date(2026, 9, 20), last_total=6470.0
            ),
        }
    )
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)
    coordinator._last_successful_update = hass.loop.time() - 30

    with (
        patch("custom_components.sungrow.coordinator.dt_util") as mock_dt,
        patch("custom_components.sungrow.coordinator._LOGGER") as mock_log,
    ):
        mock_dt.now.return_value.date.return_value = date(2026, 9, 20)
        data = await coordinator._async_modbus_only_update()

    assert data["daily_battery_charge"]["value"] == 10.0
    assert data["daily_battery_charge"]["source"] == "modbus"
    assert coordinator._energy_daily_state.baselines["total_battery_charge"].last_total == 1250.0
    assert data["daily_imported_energy"]["value"] == 8.6
    assert data["daily_imported_energy"]["source"] == "modbus_derived"
    assert mock_log.warning.call_count == 1
    args = mock_log.warning.call_args.args
    assert args[1] == "total_battery_charge"
    assert "battery" in args[5]


async def test_modbus_does_not_rewrite_the_grid_baseline_when_nothing_moved(hass: HomeAssistant):
    """The grid Store is written only when a baseline changes, not on every poll.

    ``to_store()`` only moves when a lifetime counter does, which keeps the write rate at
    a few per hour rather than one per poll.
    """
    from datetime import date
    from unittest.mock import patch

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-GRID3", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_imported_energy": {
                "code": "total_imported_energy",
                "value": 6470.0,
                "unit": "kWh",
                "source": "modbus",
            },
        }
    )
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._energy_daily_baseline_loaded = True
    # Same counter as the payload reports, so the derivation changes nothing.
    coordinator._energy_daily_state = DerivedDailyEnergyState(
        baselines={
            "total_imported_energy": DerivedDailyBaseline(
                baseline=6462.0, baseline_date=date(2026, 9, 20), last_total=6470.0
            )
        }
    )
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)

    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(2026, 9, 20)
        data = await coordinator._async_modbus_only_update()

    assert data["daily_imported_energy"]["value"] == 8.0
    coordinator._energy_daily_store.async_save.assert_not_awaited()


# ---------------------------------------------------------------------------
# Modbus-only transport (cloud-free entry, #159)
# ---------------------------------------------------------------------------


def _modbus_only_coordinator(hass: HomeAssistant) -> SungrowPlantCoordinator:
    """A coordinator with no cloud service and a stubbed Modbus client."""
    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN123", "Sungrow SG3.6RS")
    assert coordinator.plants_service is None
    coordinator._modbus_client = MagicMock()
    return coordinator


async def test_modbus_only_update_reads_from_modbus(hass: HomeAssistant):
    """A Modbus-only entry sources all realtime data from the local client."""
    coordinator = _modbus_only_coordinator(hass)
    local = {"grid_frequency": {"code": "grid_frequency", "value": 49.9, "unit": "Hz", "source": "modbus"}}
    coordinator._modbus_client.async_read_realtime = AsyncMock(return_value=local)

    data = await coordinator._async_update_data()

    assert data == local
    assert coordinator._last_successful_update is not None


async def test_modbus_only_update_no_client_raises(hass: HomeAssistant):
    """A Modbus-only entry with no client configured fails the update (defensive)."""
    entry = _make_entry()  # no host anywhere -> no client is built
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN123", "Sungrow SG3.6RS")
    assert coordinator._modbus_client is None
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_modbus_only_update_keeps_last_good_within_grace(hass: HomeAssistant):
    """A transient Modbus blip keeps serving the last-good data (availability grace).

    The Modbus client wraps raw pymodbus/OSError failures into ``SungrowModbusError``
    before they reach the coordinator, so the test injects the wrapped type.
    """
    from custom_components.sungrow.modbus import SungrowModbusError

    coordinator = _modbus_only_coordinator(hass)
    coordinator.data = {"grid_frequency": {"value": 50.0}}
    coordinator._last_successful_update = hass.loop.time()  # fresh success
    coordinator._modbus_client.async_read_realtime = AsyncMock(side_effect=SungrowModbusError("connection reset"))

    data = await coordinator._async_update_data()

    assert data == {"grid_frequency": {"value": 50.0}}


async def test_modbus_only_update_raises_outside_grace(hass: HomeAssistant):
    """Once the last-good data is stale, a Modbus failure takes the entry unavailable."""
    from custom_components.sungrow.modbus import SungrowModbusError

    coordinator = _modbus_only_coordinator(hass)
    coordinator.data = {"grid_frequency": {"value": 50.0}}
    coordinator._last_successful_update = None  # no recent success -> outside grace
    coordinator._modbus_client.async_read_realtime = AsyncMock(side_effect=SungrowModbusError("connection reset"))

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


# ---------------------------------------------------------------------------
# #223 daily_yield diagnostic capture
# ---------------------------------------------------------------------------


async def test_modbus_only_keeps_previous_diagnostic_on_capture_failure(hass: HomeAssistant):
    """A Modbus diagnostic-read failure keeps the previous diagnostic in place so a
    transient blip never clears evidence the user is collecting for #223.
    """
    coordinator = _modbus_only_coordinator(hass)
    previous = {
        "start": 4999,
        "raw": {"5002": 640},
        "candidates": [],
        "current_mapping": {"address": 5002, "raw": 640, "scale": 0.1, "unit": "kWh"},
    }
    coordinator.daily_yield_diagnostic = previous
    coordinator.config_entry.options = {CONF_MODBUS_DEBUG_DAILY_YIELD: True}
    from custom_components.sungrow.modbus import SungrowModbusError

    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={"daily_yield": {"code": "daily_yield", "value": 64.0, "unit": "kWh", "source": "modbus"}}
    )
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(side_effect=SungrowModbusError("boom"))
    await coordinator._async_modbus_only_update()
    assert coordinator.daily_yield_diagnostic is previous


async def test_modbus_only_update_captures_daily_yield_diagnostic(hass: HomeAssistant):
    """The Modbus-only path refreshes the diagnostic when the debug option is on."""
    coordinator = _modbus_only_coordinator(hass)
    coordinator.config_entry.options = {CONF_MODBUS_DEBUG_DAILY_YIELD: True}
    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={"daily_yield": {"code": "daily_yield", "value": 64.0, "unit": "kWh", "source": "modbus"}}
    )
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(
        return_value={
            "start": 4999,
            "raw": {"5002": 640},
            "current_mapping": {"address": 5002, "raw": 640, "scale": 0.1, "unit": "kWh"},
        }
    )
    await coordinator._async_update_data()
    assert coordinator.daily_yield_diagnostic is not None
    assert coordinator.daily_yield_diagnostic["raw"]["5002"] == 640


async def test_capture_daily_yield_diagnostic_noop_without_client(hass: HomeAssistant):
    """Cloud-only entries never call the diagnostic helper (#223 is a Modbus-only concern)."""
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), MagicMock(), "12345", "Test Plant")
    assert coordinator._modbus_client is None
    await coordinator._async_capture_daily_yield_diagnostic()
    assert coordinator.daily_yield_diagnostic is None


# ---------------------------------------------------------------------------
# Bug condition exploration (hybrid MPPT / string sensors) — Property 1
#
# These tests encode the EXPECTED (fixed) behavior for SH-family hybrids reported
# as DeviceType.ENERGY_STORAGE_SYSTEM. They MUST FAIL on the unfixed code: the ESS
# branch currently reuses INVERTER_DIAGNOSTIC_POINTS, which requests the string-
# inverter MPPT IDs ("5"-"10") and never the hybrid 13xxx MPPT IDs. Failure here
# confirms the bug exists (root cause #1). Validates: Requirements 2.1
# ---------------------------------------------------------------------------

# The hybrid MPPT point IDs an ESS/hybrid must request (MPPT1-4 voltage/current).
HYBRID_MPPT_POINT_IDS = {
    "13001",
    "13002",
    "13105",
    "13106",
    "13107",
    "13108",
    "13109",
    "13110",
}
# The string-inverter MPPT IDs that must NOT be requested for an ESS (they share the
# mpptN_* codes with the 13xxx IDs, so requesting both collides in the per-device merge).
STRING_INVERTER_MPPT_POINT_IDS = {"5", "6", "7", "8", "9", "10"}


async def test_ess_requests_hybrid_mppt_points(hass: HomeAssistant):
    """Bug condition (Property 1): an ESS with device sensors ON requests the hybrid MPPT IDs.

    Mirrors test_ess_operating_status_avoids_point29_collision. On the UNFIXED code the ESS
    branch reuses INVERTER_DIAGNOSTIC_POINTS and never requests the 13xxx MPPT IDs, so this
    subset assertion FAILS — which is the intended proof that the bug exists.

    Validates: Requirements 2.1
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "ess-1", "device_type": DeviceType.ENERGY_STORAGE_SYSTEM, "ps_key": "12345_14_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    # Assertion A: the eight hybrid MPPT IDs are requested for the ESS device.
    missing = HYBRID_MPPT_POINT_IDS - set(extra)
    assert not missing, f"ESS extra_measure_points is missing hybrid MPPT IDs: {sorted(missing)}"


async def test_ess_drops_string_inverter_mppt_points(hass: HomeAssistant):
    """Bug condition (Property 1 / Property 2 final clause): ESS omits the string-inverter MPPT IDs.

    Because "5"-"10" and the 13xxx IDs both map to the mpptN_* codes, requesting both for a single
    ESS device would silently overwrite one another in the per-device merge. On the UNFIXED code
    "5"-"10" are present, so this assertion FAILS — the collision source is confirmed.

    Validates: Requirements 2.1
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "ess-1", "device_type": DeviceType.ENERGY_STORAGE_SYSTEM, "ps_key": "12345_14_1_1"}]
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_ENABLE_DEVICE_SENSORS: True}), plants, "12345", "Test Plant", devices
    )

    await coordinator._async_update_data()

    extra = plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]
    # Assertion B: the string-inverter MPPT IDs are absent from the ESS extra.
    present = STRING_INVERTER_MPPT_POINT_IDS & set(extra)
    assert not present, f"ESS extra_measure_points still contains string-inverter MPPT IDs: {sorted(present)}"


# ---------------------------------------------------------------------------
# Preservation (hybrid MPPT / string sensors) — Property 2
#
# These tests capture the BASELINE behavior of every non-buggy device/config path
# so the upcoming fix can be proven to leave it byte-for-byte identical. They are
# written observation-first and MUST PASS on the unfixed code. The ESS-with-sensors-ON
# path is the buggy combination and is therefore NOT asserted for full equality here;
# only its operating-status handling (13146 requested, 29 dropped) is preserved.
# Validates: Requirements 3.1, 3.2, 3.3, 3.4
# ---------------------------------------------------------------------------

# Sentinel: the coordinator skips the per-device fetch entirely (no diagnostic set to
# request), so async_get_device_realtime is never awaited for that combination.
_DEVICE_REALTIME_NOT_CALLED = object()

# The string-inverter per-string DC voltage/current IDs that INVERTER must keep requesting.
_STRING_INVERTER_STRING_POINT_IDS = {
    "96",
    "70",
    "97",
    "71",
    "98",
    "72",
    "99",
    "73",
    "100",
    "74",
    "101",
    "75",
    "102",
    "76",
    "103",
    "77",
}


async def _capture_device_extra(hass, device_type, *, enable_device_sensors):
    """Run a single-device update and return the captured extra_measure_points.

    Mirrors test_ess_operating_status_avoids_point29_collision: a MagicMock plants
    service captures the extra_measure_points kwarg passed to async_get_device_realtime.
    Returns _DEVICE_REALTIME_NOT_CALLED when the coordinator skips the per-device fetch.
    """
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime = AsyncMock(return_value={})
    devices = [{"uuid": "dev-1", "device_type": device_type, "ps_key": "12345_1_1_1"}]
    options = {CONF_ENABLE_DEVICE_SENSORS: True} if enable_device_sensors else {}
    coordinator = SungrowPlantCoordinator(hass, _make_entry(options), plants, "12345", "Test Plant", devices)

    await coordinator._async_update_data()

    if plants.async_get_device_realtime.await_args is None:
        return _DEVICE_REALTIME_NOT_CALLED
    return plants.async_get_device_realtime.await_args.kwargs["extra_measure_points"]


def _golden_preservation_cases():
    """Golden (device_type, enable_device_sensors) -> expected extra for every non-buggy path.

    Composed from the const point maps exactly as the coordinator selects them, which is the
    unchanged baseline for these paths. ESS + sensors ON is intentionally excluded — it is the
    buggy combination the fix will change and is covered by dedicated preservation assertions.
    """
    return [
        # String inverter: full diagnostic set (MPPT "5"-"10" + per-string + grid health).
        pytest.param(DeviceType.INVERTER, True, dict(INVERTER_DIAGNOSTIC_POINTS), id="inverter-on"),
        # Sensors off: only the single operating-status point, no heavy diagnostic set.
        pytest.param(DeviceType.INVERTER, False, dict(INVERTER_OPERATING_STATUS_POINT), id="inverter-off"),
        pytest.param(
            DeviceType.ENERGY_STORAGE_SYSTEM,
            False,
            {**ESS_OPERATING_STATUS_POINT, **ESS_BATTERY_POWER_POINTS},
            id="ess-off",
        ),
        # Battery / meter / comm each request their existing point set unchanged.
        pytest.param(DeviceType.BATTERY, True, dict(BATTERY_DEVICE_POINTS), id="battery-on"),
        pytest.param(DeviceType.METER, True, dict(METER_DEVICE_POINTS), id="meter-on"),
        pytest.param(DeviceType.COMMUNICATION_MODULE, True, dict(COMM_MODULE_POINTS), id="comm-on"),
        # Unmapped type with sensors on: no diagnostic set -> extra collapses to None.
        pytest.param(999, True, None, id="unmapped-on"),
        # Sensors off + no operating-status point -> the per-device fetch is skipped entirely.
        pytest.param(DeviceType.BATTERY, False, _DEVICE_REALTIME_NOT_CALLED, id="battery-off"),
        pytest.param(DeviceType.METER, False, _DEVICE_REALTIME_NOT_CALLED, id="meter-off"),
        pytest.param(DeviceType.COMMUNICATION_MODULE, False, _DEVICE_REALTIME_NOT_CALLED, id="comm-off"),
        pytest.param(999, False, _DEVICE_REALTIME_NOT_CALLED, id="unmapped-off"),
    ]


@pytest.mark.parametrize(("device_type", "enable_device_sensors", "expected"), _golden_preservation_cases())
async def test_non_buggy_device_config_extra_measure_points_preserved(
    hass: HomeAssistant, device_type, enable_device_sensors, expected
):
    """Property 2: every non-buggy device/config requests exactly its golden point set.

    Generated over device type x enable_device_sensors; for each combination the captured
    extra_measure_points must equal the observed baseline. Passing on the unfixed code fixes
    the behavior the upcoming fix must preserve byte-for-byte.

    Validates: Requirements 3.1, 3.3, 3.4
    """
    captured = await _capture_device_extra(hass, device_type, enable_device_sensors=enable_device_sensors)

    assert captured == expected


async def test_inverter_mppt_and_string_points_preserved(hass: HomeAssistant):
    """Property 2: INVERTER + sensors on keeps its MPPT ("5"-"10") and per-string IDs.

    Validates: Requirement 3.1
    """
    extra = await _capture_device_extra(hass, DeviceType.INVERTER, enable_device_sensors=True)

    assert set(extra) >= STRING_INVERTER_MPPT_POINT_IDS  # "5"-"10" still requested
    assert set(extra) >= _STRING_INVERTER_STRING_POINT_IDS  # "96"/"70" .. "103"/"77" still requested


async def test_ess_operating_status_handling_preserved(hass: HomeAssistant):
    """Property 2: ESS + sensors on still requests 13146 for operating status and drops 29.

    This is the one aspect of the (otherwise buggy) ESS-with-sensors-on path that the fix
    must preserve exactly: the 13146/29 operating-status collision handling (#182).

    Validates: Requirement 3.2
    """
    extra = await _capture_device_extra(hass, DeviceType.ENERGY_STORAGE_SYSTEM, enable_device_sensors=True)

    assert extra["13146"] == "operating_status"
    assert "29" not in extra


# ---------------------------------------------------------------------------
# Fix Checking / Preservation Checking (hybrid MPPT / string sensors)
#
# FOR ALL X WHERE isBugCondition(X): the fixed ESS branch requests the 13xxx IDs and
# drops "5"-"10" (covered above by test_ess_requests_hybrid_mppt_points /
# test_ess_drops_string_inverter_mppt_points, which now PASS on the fixed code).
#
# Preservation Checking (Property 2 final clause): for an ESS device the requested IDs
# must never contain both a "5"-"10" ID and its 13xxx counterpart, so no two point IDs
# map to the same mpptN_* code and silently overwrite each other in the per-device merge.
# Validates: Requirements 2.1, 3.1, 3.2
# ---------------------------------------------------------------------------


async def test_ess_mppt_ids_have_no_code_collision(hass: HomeAssistant):
    """Property 2: no two requested ESS IDs map to the same mpptN_* code.

    Because "5" and "13001" both resolve to mppt1_voltage (and so on), requesting both
    for one ESS device would let one silently overwrite the other in the per-device merge.
    The fix swaps "5"-"10" for the 13xxx IDs, so each mpptN_* code is requested exactly once.

    Validates: Requirements 2.1, 3.1, 3.2
    """
    extra = await _capture_device_extra(hass, DeviceType.ENERGY_STORAGE_SYSTEM, enable_device_sensors=True)

    # Group the requested point IDs by the mpptN_* code they resolve to.
    ids_by_mppt_code: dict[str, list[str]] = {}
    for pid, code in extra.items():
        if code.startswith("mppt"):
            ids_by_mppt_code.setdefault(code, []).append(pid)

    collisions = {code: pids for code, pids in ids_by_mppt_code.items() if len(pids) > 1}
    assert not collisions, f"mpptN_* codes requested via more than one point ID for ESS: {collisions}"

    # And concretely: the string-inverter and hybrid MPPT ID ranges are disjoint in the request.
    requested = set(extra)
    assert not (STRING_INVERTER_MPPT_POINT_IDS & requested & HYBRID_MPPT_POINT_IDS)
    assert not (STRING_INVERTER_MPPT_POINT_IDS & requested)  # "5"-"10" fully dropped for ESS


# ---------------------------------------------------------------------------
# Cloud user-account transport (#268)
# ---------------------------------------------------------------------------


async def test_user_update_maps_plant_detail_points(hass: HomeAssistant):
    """A cloud_user coordinator maps getPsDetail onto measure points (#269)."""
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(
        return_value={
            "curr_power": {"value": "0.49", "unit": "kW"},
            "p83106_map_virgin": {"value": "12500", "unit": "Wh"},
        }
    )
    client.async_get_fault_count = AsyncMock(return_value={})
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), None, "12345", "Test Plant", user_auth=client)

    data = await coordinator._async_update_data()

    client.async_get_plant_detail.assert_awaited_once_with("12345")
    # kW is normalised to W for the cloud_user path (×1000).
    assert data["current_power"]["value"] == 490.0
    assert data["current_power"]["unit"] == "W"
    assert data["current_power"]["source"] == "cloud_user"
    # The 83106 measure point is present (Wh normalised to kWh downstream).
    assert "83106" in data


def _user_battery_device():
    """A device-list entry shaped like the #389 report (SBR096 battery, SOC 58604)."""
    return {
        "uuid": "dev-battery-1",
        "device_type": 43,
        "device_name": "SBR096",
        "point_data": [
            {"point_id": 58604, "point_name": "Battery SOC", "unit": "%", "value": "32.2"},
        ],
    }


async def test_user_update_populates_device_data_from_device_list(hass: HomeAssistant):
    """Per-device points come from the user-API device list's embedded point_data (#389).

    Before this, ``_async_user_update`` returned before the OAuth path's per-device
    fetch, so ``device_data`` stayed empty and the sensor platform's per-device loop
    never ran — Battery SOC was returned by the API but produced no entity.
    """
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "0.49", "unit": "kW"}})
    client.async_get_devices = AsyncMock(return_value=[_user_battery_device()])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    client.async_get_devices.assert_awaited_once_with("12345")
    assert coordinator.device_data["dev-battery-1"]["58604"]["value"] == "32.2"
    assert coordinator.device_data["dev-battery-1"]["58604"]["source"] == "cloud_user"


async def test_user_update_normalizes_device_kw_power_to_w(hass: HomeAssistant):
    """A kW per-device power point is converted to W, like the plant-level points (#536).

    The device list auto-scales its display value: 857 W arrives as ``857``/``W`` but
    2489 W as ``2.489``/``kW``. A sensor's unit is fixed when it is created, so without
    normalising, the same battery power sensor read 2.489 W (or 857000 W) depending on
    which magnitude it was first built with.
    """
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    device = _user_battery_device()
    device["point_data"] = [
        {"point_id": 13150, "point_name": "Battery Discharging Power", "unit": "kW", "value": "2.489"},
        {"point_id": 13126, "point_name": "Battery Charging Power", "unit": "W", "value": "857"},
    ]
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[device])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    points = coordinator.device_data["dev-battery-1"]
    assert (points["13150"]["value"], points["13150"]["unit"]) == (2489.0, "W")
    assert (points["13126"]["value"], points["13126"]["unit"]) == ("857", "W")


async def test_user_update_keeps_last_known_device_data_when_refresh_fails(hass: HomeAssistant, caplog):
    """A failed per-poll device refresh must not wipe out the per-device sensors (#439).

    The device list is the only per-device realtime source on this transport, so bailing
    out on failure left ``device_data`` empty and silently removed every per-device entity
    (a battery pack, a meter) with the only trace at debug level. The last known readings
    must survive instead, and the failure must be visible once.
    """
    import logging

    from pysolarcloud import PySolarCloudException

    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[_user_battery_device()])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()
    assert coordinator.device_data["dev-battery-1"]["58604"]["value"] == "32.2"

    # The refresh now fails on every poll: the readings must stay put, and the first
    # failure must be reported at warning level (then debug, to avoid log spam).
    client.async_get_devices = AsyncMock(side_effect=PySolarCloudException("quota exhausted"))
    with caplog.at_level(logging.WARNING):
        await coordinator._async_update_data()
    assert coordinator.device_data["dev-battery-1"]["58604"]["value"] == "32.2"
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1

    caplog.clear()
    with caplog.at_level(logging.WARNING):
        await coordinator._async_update_data()
    assert [r for r in caplog.records if r.levelno == logging.WARNING] == []
    assert coordinator.device_data["dev-battery-1"]["58604"]["value"] == "32.2"

    # A successful poll re-arms the warning for the next outage.
    client.async_get_devices = AsyncMock(return_value=[_user_battery_device()])
    await coordinator._async_update_data()
    assert coordinator._device_refresh_warned is False


async def test_user_update_skips_device_fetch_when_option_off(hass: HomeAssistant):
    """Nothing else consumes device_data on this transport, so the call isn't spent."""
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[_user_battery_device()])
    client.async_get_fault_count = AsyncMock(return_value={})
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    client.async_get_devices.assert_not_awaited()
    assert coordinator.device_data == {}


async def test_user_update_device_fetch_failure_is_non_fatal(hass: HomeAssistant):
    """A failed device fetch must not fail the poll; plant points still update."""
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "0.49", "unit": "kW"}})
    client.async_get_devices = AsyncMock(side_effect=PySolarCloudException({"error": "rate_limit"}))
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    data = await coordinator._async_update_data()

    assert data["current_power"]["value"] == 490.0
    assert coordinator.device_data == {}


async def test_user_update_backfills_realtime_when_list_omits_point_data(hass: HomeAssistant):
    """A device whose list entry carries no embedded point_data is backfilled by ps_key (#405).

    In some regions ``async_get_devices`` returns only device metadata (uuid/ps_key/name)
    with no ``point_data`` array, so the embedded mapper produces nothing and the battery
    never appears — even though the readings exist behind the per-device realtime call.
    This maps those readings in via ``async_get_device_realtime(ps_key)``.
    """
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    metadata_only = {
        "uuid": "dev-battery-1",
        "ps_key": "KEY-BATTERY-1",
        "device_type": 43,
        "device_name": "SBR096",
        # No ``point_data`` — the #405 region shape.
    }
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[metadata_only])
    client.async_get_device_realtime = AsyncMock(
        return_value={"dev-battery-1": {"58604": {"id": "58604", "value": "49.2", "unit": "%", "name": "Battery SOC"}}}
    )
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    client.async_get_device_realtime.assert_awaited_once_with(["KEY-BATTERY-1"])
    assert coordinator.device_data["dev-battery-1"]["58604"]["value"] == "49.2"
    assert coordinator.device_data["dev-battery-1"]["58604"]["source"] == "cloud_user"


async def test_user_update_partial_embedded_completed_by_realtime_backfill(hass: HomeAssistant):
    """Partial embedded point_data is completed from realtime; embedded wins (#558).

    The realtime call is spent for every device with a ps_key (one batched call),
    and the merge keeps the fresher embedded readings on conflict.
    """
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    device = {**_user_battery_device(), "ps_key": "KEY-BATTERY-1"}
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[device])
    client.async_get_device_realtime = AsyncMock(
        return_value={
            "dev-battery-1": {
                "58604": {"id": "58604", "value": "49.2", "unit": "%", "name": "Battery SOC"},
                "58601": {"id": "58601", "value": "380.1", "unit": "V", "name": "Battery Voltage"},
            }
        }
    )
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    client.async_get_device_realtime.assert_awaited_once_with(["KEY-BATTERY-1"])
    points = coordinator.device_data["dev-battery-1"]
    assert points["58604"]["value"] == "32.2"
    assert points["58601"]["value"] == "380.1"


async def test_user_update_realtime_backfill_gets_catalog_units(hass: HomeAssistant):
    """Unit-less backfilled points take the documented base unit, so Wh scales to kWh (#588).

    Reporter's SG3KTL-D overnight: the list's embedded "Yield today" is ``--`` (inverter
    asleep), so the realtime backfill supplies it, and that response carried no
    ``point_dict`` units — Total Yield arrived as 35255000 with no unit while the plant
    reported 35255 kWh, and Yield Today flipped from kWh to unit-less.
    """
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    device = {
        "uuid": "dev-inv-1",
        "ps_key": "KEY-INV-1",
        "device_type": 1,
        "device_model_code": "SG3KTL-D",
        "point_data": [
            {"point_id": 1, "point_name": "Yield today", "unit": "", "value": "--", "raw_value": "5000.0"},
            {"point_id": 24, "point_name": "Total active power", "unit": "W", "value": "417"},
        ],
    }
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[device])
    client.async_get_device_realtime = AsyncMock(
        return_value={
            "dev-inv-1": {
                "1": {"id": "1", "value": 5000.0, "unit": None, "name": None},
                "2": {"id": "2", "value": 35255000.0, "unit": None, "name": None},
                "5": {"id": "5", "value": 234.8, "unit": None, "name": None},
                "24": {"id": "24", "value": 400.0, "unit": None, "name": None},
                "304": {"id": "304", "value": 0.0, "unit": None, "name": None},
            }
        }
    )
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    points = coordinator.device_data["dev-inv-1"]
    assert (points["2"]["value"], points["2"]["unit"]) == (35255.0, "kWh")
    assert (points["1"]["value"], points["1"]["unit"]) == (5.0, "kWh")
    assert points["5"]["unit"] == "V"
    # Embedded reading still wins on conflict, with its own unit.
    assert (points["24"]["value"], points["24"]["unit"]) == ("417", "W")
    # No catalog row: left unit-less rather than guessed.
    assert not points["304"]["unit"]


async def test_user_update_realtime_backfill_failure_is_non_fatal(hass: HomeAssistant):
    """A failed realtime backfill leaves the poll (and plant points) intact (#405)."""
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    metadata_only = {"uuid": "dev-battery-1", "ps_key": "KEY-BATTERY-1", "device_type": 43, "device_name": "SBR096"}
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "0.49", "unit": "kW"}})
    client.async_get_devices = AsyncMock(return_value=[metadata_only])
    client.async_get_device_realtime = AsyncMock(side_effect=PySolarCloudException("boom"))
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    data = await coordinator._async_update_data()

    assert data["current_power"]["value"] == 490.0
    assert coordinator.device_data == {}


async def test_user_update_refreshes_the_live_device_list(hass: HomeAssistant):
    """A device that appears after setup is picked up, so its sensors arrive at runtime.

    The entity builders read ``coordinator.devices`` on every poll, so refreshing it
    here is what lets a newly-added battery surface without a reload.
    """
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[_user_battery_device()])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(
        hass, entry, None, "12345", "Test Plant", [{"uuid": "stale", "device_type": 1}], user_auth=client
    )

    await coordinator._async_update_data()

    assert [d["uuid"] for d in coordinator.devices] == ["dev-battery-1"]


async def test_user_update_keeps_devices_when_refresh_returns_empty(hass: HomeAssistant):
    """An empty device list is treated as a blip, not as "all devices removed"."""
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    known = [_user_battery_device()]
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", known, user_auth=client)

    await coordinator._async_update_data()

    assert [d["uuid"] for d in coordinator.devices] == ["dev-battery-1"]
    # Points still mapped from the retained list.
    assert coordinator.device_data["dev-battery-1"]["58604"]["value"] == "32.2"


async def test_user_update_auth_error_triggers_reauth(hass: HomeAssistant):
    """A dead user-account credential raises ConfigEntryAuthFailed so HA starts reauth (#268)."""
    from homeassistant.exceptions import ConfigEntryAuthFailed
    from pysolarcloud import AuthError

    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(side_effect=AuthError({"error": "user_login_failed"}))
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), None, "12345", "Test Plant", user_auth=client)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_user_update_transient_rides_grace_window(hass: HomeAssistant):
    """A transient user-account failure keeps last-good data within the grace window (#268/#152)."""
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(side_effect=ClientError("network blip"))
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), None, "12345", "Test Plant", user_auth=client)
    coordinator.data = {"total_active_power": {"value": "1.2"}}
    coordinator._last_successful_update = hass.loop.time()  # recent success

    data = await coordinator._async_update_data()

    assert data == {"total_active_power": {"value": "1.2"}}


# ---------------------------------------------------------------------------
# App-parity 0.16.0: fault (#457) + EV charger (#456) refresh on cloud_user
# ---------------------------------------------------------------------------


def _user_client_with_extras(**overrides):
    """A cloud_user client mock with the plant-detail + app-parity calls stubbed empty."""
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "1", "unit": "W"}})
    client.async_get_devices = AsyncMock(return_value=[])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    client.async_get_charging_pile_realtime = AsyncMock(return_value={})
    for name, value in overrides.items():
        setattr(client, name, value)
    return client


async def test_user_update_populates_fault_and_charger_data(hass: HomeAssistant):
    """cloud_user poll enriches fault detail and discovers chargers (#456/#457)."""
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = _user_client_with_extras(
        async_query_faults=AsyncMock(
            return_value=[{"fault_name": "Grid overvoltage", "fault_code": "10", "fault_level": "2"}]
        ),
        async_get_fault_count=AsyncMock(return_value={"total_count": 1}),
        async_get_charging_piles=AsyncMock(return_value=[{"uuid": 7, "device_name": "Wallbox"}]),
        async_get_charging_pile_realtime=AsyncMock(
            return_value={"charge_power": {"value": "3200", "unit": "W"}, "status": "charging"}
        ),
    )
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    assert coordinator.fault_list[0]["fault_name"] == "Grid overvoltage"
    assert coordinator.fault_summary == {"total_count": 1}
    assert [p["uuid"] for p in coordinator.charging_piles] == [7]
    assert coordinator.charger_data["7"]["charge_power"]["value"] == "3200"


async def test_user_update_fault_and_charger_refresh_is_non_fatal(hass: HomeAssistant):
    """Fault/charger endpoints failing must not fail the poll or wipe plant points."""
    from pysolarcloud import PySolarCloudException

    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = _user_client_with_extras(
        async_query_faults=AsyncMock(side_effect=PySolarCloudException("boom")),
        async_get_fault_count=AsyncMock(side_effect=PySolarCloudException("boom")),
        async_get_charging_piles=AsyncMock(side_effect=PySolarCloudException("boom")),
    )
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    data = await coordinator._async_update_data()

    assert data["current_power"]["value"] == "1"
    assert coordinator.fault_list == []
    assert coordinator.charging_piles == []
    assert coordinator.charger_data == {}


async def test_user_update_skips_fault_and_charger_when_option_off(hass: HomeAssistant):
    """Fault list/charger calls are only spent when per-device sensors are enabled.

    The lightweight fault-count summary is always fetched: it drives the plant
    Fault sensor on/off (#555).
    """
    client = _user_client_with_extras(
        async_query_faults=AsyncMock(return_value=[{"fault_name": "x"}]),
        async_get_fault_count=AsyncMock(return_value={"fault": "1", "warn": "0"}),
        async_get_charging_piles=AsyncMock(return_value=[{"uuid": 1}]),
    )
    coordinator = SungrowPlantCoordinator(hass, _make_entry(), None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()

    client.async_query_faults.assert_not_awaited()
    client.async_get_charging_piles.assert_not_awaited()
    client.async_get_fault_count.assert_awaited()
    assert coordinator.fault_list == []
    assert coordinator.fault_summary == {"fault": "1", "warn": "0"}
    assert coordinator.charging_piles == []


async def test_charger_discovery_is_cached_realtime_refreshes(hass: HomeAssistant):
    """Charger list is discovered once (slow-changing); realtime refreshes every poll."""
    from custom_components.sungrow.const import CONF_ENABLE_DEVICE_SENSORS

    client = _user_client_with_extras(
        async_get_charging_piles=AsyncMock(return_value=[{"uuid": 7}]),
        async_get_charging_pile_realtime=AsyncMock(return_value={"charge_power": 1000}),
    )
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)

    await coordinator._async_update_data()
    await coordinator._async_update_data()

    client.async_get_charging_piles.assert_awaited_once()
    assert client.async_get_charging_pile_realtime.await_count == 2
    assert coordinator.charger_data["7"]["charge_power"] == 1000


# ---------------------------------------------------------------------------
# API call-rate tracking + proactive warning (#434)
# ---------------------------------------------------------------------------


class _FakeClock:
    """A manually-advanced clock so window-expiry can be exercised deterministically."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _rate_entry(entry_id: str = "entry-1"):
    entry = _make_entry()
    entry.entry_id = entry_id
    return entry


async def test_cloud_poll_counts_realtime_calls(hass: HomeAssistant):
    """Every successful cloud poll records exactly one realtime call on the tracker (#434)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    coordinator = SungrowPlantCoordinator(hass, _rate_entry(), plants, "12345", "Test Plant")
    assert coordinator.rate_tracker is not None

    await coordinator._async_update_data()
    await coordinator._async_update_data()

    assert coordinator.rate_tracker.counts_by_type() == {"realtime": 2}


async def test_modbus_coordinator_has_no_rate_tracker(hass: HomeAssistant):
    """A Modbus-only coordinator makes no API calls, so it gets no tracker (#434)."""
    coordinator = SungrowPlantCoordinator(hass, _rate_entry(), None, "serial-1", "Local Inverter", [])
    assert coordinator.rate_tracker is None
    # The public record hook is a safe no-op when there is no tracker.
    coordinator.record_api_call(CALL_TYPE_CONTROL)


async def test_burst_raises_rate_warning_repair_before_api_rejects(hass: HomeAssistant):
    """A simulated burst raises the proactive Repair while the API is still succeeding (#434).

    The realtime poll keeps returning data (no E999); the Repair fires purely because the
    *observed* rate crossed the warning threshold — i.e. before iSolarCloud would reject.
    """
    clock = _FakeClock()
    tracker = ApiCallRateTracker(budget_per_hour=10, warn_fraction=0.5, window_seconds=3600, time_fn=clock)
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    entry = _rate_entry("burst-entry")
    coordinator = SungrowPlantCoordinator(hass, entry, plants, "12345", "Test Plant", rate_tracker=tracker)

    registry = ir.async_get(hass)
    issue_id = "api_rate_warning_burst-entry"

    # Threshold is 0.5 * 10 = 5 calls/hour. Four polls stay under it.
    for _ in range(4):
        await coordinator._async_update_data()
    assert registry.async_get_issue(DOMAIN, issue_id) is None

    # The fifth poll crosses the threshold — still well under the budget of 10, so the
    # API has NOT rejected anything: the warning is genuinely proactive.
    await coordinator._async_update_data()
    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "api_rate_warning"
    assert issue.translation_placeholders["dominant"] == "realtime plant poll"
    assert issue.translation_placeholders["budget"] == "10"


async def test_rate_warning_repair_clears_when_rate_drops(hass: HomeAssistant):
    """Once the burst ages out of the window, the proactive Repair is cleared (#434)."""
    clock = _FakeClock()
    tracker = ApiCallRateTracker(budget_per_hour=10, warn_fraction=0.5, window_seconds=3600, time_fn=clock)
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    coordinator = SungrowPlantCoordinator(
        hass, _rate_entry("clear-entry"), plants, "12345", "Test Plant", rate_tracker=tracker
    )
    registry = ir.async_get(hass)
    issue_id = "api_rate_warning_clear-entry"

    for _ in range(5):
        await coordinator._async_update_data()
    assert registry.async_get_issue(DOMAIN, issue_id) is not None

    # Jump past the window so the burst expires, then poll once more: the observed rate
    # is now 1 call/hour, well below the threshold, and the Repair clears.
    clock.advance(3601)
    await coordinator._async_update_data()
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_shared_tracker_counts_control_writes(hass: HomeAssistant):
    """The public record hook lets dispatch writes count against the same budget (#434)."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    coordinator = SungrowPlantCoordinator(hass, _rate_entry(), plants, "12345", "Test Plant")

    await coordinator._async_update_data()
    coordinator.record_api_call(CALL_TYPE_CONTROL)
    coordinator.record_api_call(CALL_TYPE_CONTROL)

    counts = coordinator.rate_tracker.counts_by_type()
    assert counts == {"realtime": 1, CALL_TYPE_CONTROL: 2}


async def test_cloud_user_poll_counts_the_per_poll_device_fetch(hass: HomeAssistant):
    """On cloud_user the per-poll device-list fetch is counted as its own type (#434/#439)."""
    user_auth = MagicMock()
    user_auth.async_get_plant_detail = AsyncMock(return_value={})
    user_auth.async_get_devices = AsyncMock(return_value=[])
    # Faults/chargers run too when device sensors are on; stub them so they are awaitable.
    user_auth.async_query_faults = AsyncMock(return_value=[])
    user_auth.async_get_fault_count = AsyncMock(return_value={})
    user_auth.async_get_charging_piles = AsyncMock(return_value=[])
    coordinator = SungrowPlantCoordinator(
        hass,
        _rate_entry(),
        None,
        "12345",
        "Test Plant",
        user_auth=user_auth,
    )
    coordinator.enable_device_sensors = True

    await coordinator._async_update_data()

    counts = coordinator.rate_tracker.counts_by_type()
    assert counts.get("realtime") == 1
    assert counts.get(CALL_TYPE_USER_DEVICE_FETCH) == 1


# ---------------------------------------------------------------------------
# Side-call rate limits trigger back-off + the rate_limited Repair (#523)
# ---------------------------------------------------------------------------

_E999 = PySolarCloudException.from_response({"result_code": "E999"})
_SIDE_INVERTER = {"uuid": "dev-1", "device_type": DeviceType.INVERTER, "ps_key": "12345_1_1_1"}


def _oauth_side_call_plants(failing: str | None = None) -> MagicMock:
    """A plants service whose main call works; ``failing`` (a method name) is quota-rejected."""
    plants = MagicMock()
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_plant_devices = AsyncMock(return_value=[_SIDE_INVERTER])
    plants.async_get_plant_details = AsyncMock(return_value=[])
    plants.async_get_device_realtime = AsyncMock(return_value={})
    if failing is not None:
        getattr(plants, failing).side_effect = _E999
    return plants


@pytest.mark.real_refresh
@pytest.mark.parametrize("failing", ["async_get_plant_devices", "async_get_plant_details", "async_get_device_realtime"])
async def test_side_call_quota_rejection_backs_off_and_raises_repair(hass: HomeAssistant, failing):
    """A quota rejection on a side call backs off the poll and raises the Repair; a clean poll clears it (#523)."""
    plants = _oauth_side_call_plants(failing)
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant", [dict(_SIDE_INVERTER)]
    )
    base = coordinator.update_interval
    registry = ir.async_get(hass)

    await coordinator._async_update_data()  # the main call succeeded, so the poll itself succeeds

    assert coordinator.update_interval == base * 2
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None

    # The next poll is clean: the interval is restored and the Repair cleared.
    setattr(plants, failing, AsyncMock(return_value=[] if failing != "async_get_device_realtime" else {}))
    await coordinator._async_update_data()

    assert coordinator.update_interval == base
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is None


@pytest.mark.real_refresh
async def test_several_rejected_side_calls_back_off_once_per_poll(hass: HomeAssistant):
    """Three quota-rejected side calls in one poll double the interval once, not three times (#523)."""
    plants = _oauth_side_call_plants()
    for name in ("async_get_plant_devices", "async_get_plant_details", "async_get_device_realtime"):
        getattr(plants, name).side_effect = _E999
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant", [dict(_SIDE_INVERTER)]
    )
    base = coordinator.update_interval

    await coordinator._async_update_data()

    assert coordinator.update_interval == base * 2


@pytest.mark.real_refresh
async def test_side_call_rejection_after_clean_main_call_keeps_the_backoff(hass: HomeAssistant):
    """A clean main call must not restore the interval in a poll whose side call was rejected (#523)."""
    plants = _oauth_side_call_plants()
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant", [dict(_SIDE_INVERTER)]
    )
    base = coordinator.update_interval
    registry = ir.async_get(hass)

    # Main call rejected first: backed off once.
    plants.async_get_realtime_data = AsyncMock(side_effect=_E999)
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.update_interval == base * 2

    # Main call recovers but the per-device call is still over quota: keep backing off.
    plants.async_get_realtime_data = AsyncMock(return_value=MOCK_REALTIME_DATA)
    plants.async_get_device_realtime.side_effect = _E999
    await coordinator._async_update_data()
    assert coordinator.update_interval == base * 4
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None

    # Fully clean poll: restored.
    plants.async_get_device_realtime = AsyncMock(return_value={})
    await coordinator._async_update_data()
    assert coordinator.update_interval == base
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is None


@pytest.mark.real_refresh
async def test_side_call_server_retry_hint_is_honoured(hass: HomeAssistant):
    """A side call's retry_after hint sets the back-off just like the main call's (#458/#523)."""
    plants = _oauth_side_call_plants()
    plants.async_get_plant_details.side_effect = PySolarCloudException.from_response(
        {"result_code": "E999", "retry_after": 900}
    )
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant", [dict(_SIDE_INVERTER)]
    )

    await coordinator._async_update_data()

    assert coordinator.update_interval == timedelta(seconds=900)


@pytest.mark.real_refresh
async def test_non_quota_side_call_failure_does_not_back_off(hass: HomeAssistant):
    """An ordinary side-call failure stays a soft failure: no back-off, no Repair (#523)."""
    plants = _oauth_side_call_plants()
    plants.async_get_plant_devices.side_effect = ClientError("boom")
    plants.async_get_plant_details.side_effect = PySolarCloudException({"error": "E000"})
    coordinator = SungrowPlantCoordinator(
        hass, _make_entry({CONF_SCAN_INTERVAL: 300}), plants, "12345", "Test Plant", [dict(_SIDE_INVERTER)]
    )
    base = coordinator.update_interval

    await coordinator._async_update_data()

    assert coordinator.update_interval == base
    assert ir.async_get(hass).async_get_issue(DOMAIN, "rate_limited_12345") is None


_USER_SIDE_CALL_CLEAN = {
    "async_get_devices": [],
    "async_query_faults": [],
    "async_get_fault_count": {},
    "async_get_charging_piles": [],
}


@pytest.mark.parametrize("failing", sorted(_USER_SIDE_CALL_CLEAN))
async def test_cloud_user_side_call_quota_rejection_backs_off_and_clears(hass: HomeAssistant, failing):
    """On cloud_user a quota rejection on the device-list/fault/charger calls backs off and raises the Repair (#523)."""
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={"curr_power": {"value": "0.49", "unit": "kW"}})
    for name, ok in _USER_SIDE_CALL_CLEAN.items():
        setattr(client, name, AsyncMock(return_value=ok))
    getattr(client, failing).side_effect = _E999
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True, CONF_SCAN_INTERVAL: 300})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)
    base = coordinator.update_interval
    registry = ir.async_get(hass)

    await coordinator._async_update_data()

    assert coordinator.update_interval == base * 2
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is not None

    setattr(client, failing, AsyncMock(return_value=_USER_SIDE_CALL_CLEAN[failing]))
    await coordinator._async_update_data()

    assert coordinator.update_interval == base
    assert registry.async_get_issue(DOMAIN, "rate_limited_12345") is None


async def test_cloud_user_per_device_realtime_quota_rejection_backs_off(hass: HomeAssistant):
    """The per-device realtime backfill on cloud_user is a side call too (#405/#523)."""
    metadata_only = {"uuid": "dev-1", "device_type": 43, "ps_key": "12345_1_1_1", "device_name": "SBR096"}
    client = MagicMock()
    client.async_get_plant_detail = AsyncMock(return_value={})
    client.async_get_devices = AsyncMock(return_value=[metadata_only])
    client.async_query_faults = AsyncMock(return_value=[])
    client.async_get_fault_count = AsyncMock(return_value={})
    client.async_get_charging_piles = AsyncMock(return_value=[])
    client.async_get_device_realtime = AsyncMock(side_effect=_E999)
    entry = _make_entry(options={CONF_ENABLE_DEVICE_SENSORS: True, CONF_SCAN_INTERVAL: 300})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "12345", "Test Plant", user_auth=client)
    base = coordinator.update_interval

    await coordinator._async_update_data()

    client.async_get_device_realtime.assert_awaited_once()
    assert coordinator.update_interval == base * 2
    assert ir.async_get(hass).async_get_issue(DOMAIN, "rate_limited_12345") is not None


# ---------------------------------------------------------------------------
# Baseline persistence is written on change, not on every poll (#527)
# ---------------------------------------------------------------------------


def _baseline_coordinator(hass: HomeAssistant, *, stored=None, state=None, loaded=True):
    """An SH-family local coordinator with a mocked energy-baseline Store."""
    from custom_components.sungrow.derived_daily import DerivedDailyBaseline

    entry = _make_entry(data={CONF_TRANSPORT: TRANSPORT_MODBUS_ONLY, CONF_MODBUS_HOST: "10.0.0.9"})
    coordinator = SungrowPlantCoordinator(hass, entry, None, "SN-BASE", "SH")
    coordinator._modbus_client = MagicMock()
    coordinator._modbus_client.model = "sh_rt"
    coordinator._modbus_client.async_read_daily_yield_diagnostic = AsyncMock(return_value=None)
    coordinator._daily_yield_baseline_loaded = True
    coordinator._daily_yield_state = DerivedDailyBaseline()
    coordinator._daily_yield_store = MagicMock()
    coordinator._daily_yield_store.async_save = AsyncMock()
    coordinator._energy_daily_baseline_loaded = loaded
    coordinator._energy_daily_state = state
    coordinator._energy_daily_store = MagicMock()
    coordinator._energy_daily_store.async_save = AsyncMock()
    coordinator._energy_daily_store.async_load = AsyncMock(return_value=stored)
    return coordinator


async def _poll_import(coordinator, *, on, total, daily_register=0.0):
    from datetime import date

    # A realistic gap since the last poll, so the lifetime-counter glitch guard has an allowance.
    coordinator._last_successful_update = coordinator.hass.loop.time() - 600

    coordinator._modbus_client.async_read_realtime = AsyncMock(
        return_value={
            "total_imported_energy": {"code": "total_imported_energy", "value": total, "unit": "kWh", "source": "m"},
            "daily_imported_energy": {
                "code": "daily_imported_energy",
                "value": daily_register,
                "unit": "kWh",
                "source": "m",
            },
        }
    )
    with patch("custom_components.sungrow.coordinator.dt_util") as mock_dt:
        mock_dt.now.return_value.date.return_value = date(*on)
        return await coordinator._async_modbus_only_update()


async def test_repeated_polls_with_an_unchanged_baseline_do_not_write(hass: HomeAssistant):
    """The counter ticking over (last_total moves) must not rewrite the baseline file (#527)."""
    from datetime import date

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    state = DerivedDailyEnergyState(
        baselines={
            "total_imported_energy": DerivedDailyBaseline(
                baseline=6462.0, baseline_date=date(2026, 9, 20), last_total=6462.0
            )
        }
    )
    coordinator = _baseline_coordinator(hass, state=state)

    values = []
    for total in (6463.0, 6465.5, 6470.0):
        data = await _poll_import(coordinator, on=(2026, 9, 20), total=total)
        values.append(data["daily_imported_energy"]["value"])

    assert values == [1.0, 3.5, 8.0]
    assert coordinator._energy_daily_state.baselines["total_imported_energy"].last_total == 6470.0
    coordinator._energy_daily_store.async_save.assert_not_awaited()


async def test_midnight_rollover_persists_the_new_baseline(hass: HomeAssistant):
    """A new local day moves the baseline, which is written exactly once (#527)."""
    from datetime import date

    from custom_components.sungrow.derived_daily import DerivedDailyBaseline, DerivedDailyEnergyState

    state = DerivedDailyEnergyState(
        baselines={
            "total_imported_energy": DerivedDailyBaseline(
                baseline=6400.0, baseline_date=date(2026, 9, 20), last_total=6480.0
            )
        }
    )
    coordinator = _baseline_coordinator(hass, state=state)

    data = await _poll_import(coordinator, on=(2026, 9, 21), total=6480.5)
    await _poll_import(coordinator, on=(2026, 9, 21), total=6481.0)

    assert data["daily_imported_energy"]["value"] == 0.5
    coordinator._energy_daily_store.async_save.assert_awaited_once()
    saved = coordinator._energy_daily_store.async_save.await_args.args[0]["total_imported_energy"]
    assert saved["baseline"] == 6480.0
    assert saved["baseline_date"] == "2026-09-21"


async def test_mid_day_restart_recovers_the_stored_baseline_without_writing(hass: HomeAssistant):
    """After a restart the day's figure carries on from the stored baseline (#527)."""
    coordinator = _baseline_coordinator(
        hass,
        loaded=False,
        stored={
            "total_imported_energy": {"baseline": 6462.0, "baseline_date": "2026-09-20", "last_total": 6462.0},
        },
    )

    data = await _poll_import(coordinator, on=(2026, 9, 20), total=6470.0)

    assert data["daily_imported_energy"]["value"] == 8.0
    assert data["daily_imported_energy"]["source"] == "modbus_derived"
    coordinator._energy_daily_store.async_save.assert_not_awaited()


async def test_restart_across_midnight_does_not_report_yesterdays_total_as_today(hass: HomeAssistant):
    """The stored last_total is no longer kept fresh, so a restart spanning midnight must not use it (#527).

    Anchoring on it would make the new day's baseline the *previous* day's start-of-day
    total and report a whole day of import as "today". The first sample re-anchors instead
    (the day restarts from 0, as on a mid-day install) and the new baseline is persisted.
    """
    coordinator = _baseline_coordinator(
        hass,
        loaded=False,
        stored={
            "total_imported_energy": {"baseline": 6400.0, "baseline_date": "2026-09-20", "last_total": 6400.0},
        },
    )

    data = await _poll_import(coordinator, on=(2026, 9, 21), total=6470.0, daily_register=3.0)

    assert data["daily_imported_energy"]["value"] == 0.0  # not 70.0
    coordinator._energy_daily_store.async_save.assert_awaited_once()
