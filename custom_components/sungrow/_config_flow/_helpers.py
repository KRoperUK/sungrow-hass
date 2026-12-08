"""Shared helper functions for the Sungrow config flow (#354).

Free functions with no dependency on the flow class or ``hass`` instance — kept
here so the per-transport modules and the options flow can share them without
importing each other or the shell class.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

import voluptuous as vol

from ..const import DEFAULT_MODBUS_PORT
from ..oauth_view import OAUTH_CALLBACK_PATH

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# How long to wait for the OAuth redirect before offering (or, on the manual step,
# giving up on) automatic completion. Generous, since iSolarCloud's approval page
# can be slow — a redirect that lands within this window completes the flow
# automatically even if the user has already reached the manual-entry form.
CALLBACK_WAIT_TIMEOUT = 300

# Zeroconf browse window used by the local-Modbus discovery wizard step. WiNet-S
# dongles advertise on ``_http._tcp.local.``; three seconds is enough for the
# HaZeroconf cache to hand us any live dongle without keeping the user on a
# spinner for longer than necessary.
DISCOVERY_BROWSE_TIMEOUT = 3.0

# Modbus TCP port field shared by every step that collects a local host (#485). 502 is
# the WiNet-S / inverter LAN default; anything else is typically a Modbus proxy (e.g.
# evcc's ``modbusproxy``) multiplexing several clients onto the dongle's single session.
MODBUS_PORT_VALIDATOR = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))

# Modbus unit / slave ID (#591). Valid unicast addresses are 1-247; some WiNet-S dongles
# only answer on unit 2.
MODBUS_UNIT_VALIDATOR = vol.All(vol.Coerce(int), vol.Range(min=1, max=247))

# Per-attempt timeout for the local-Modbus transport probe (#574). The wizard tries a
# plain read first and an AES read second, so a dongle that ignores plain frames costs
# this once rather than a full poll timeout. Comfortably longer than a healthy dongle's
# millisecond reply, short enough that a dead host still fails promptly.
MODBUS_PROBE_TIMEOUT = 3


def _normalize_redirect_uri(raw: str | None) -> str | None:
    """Return a redirect URI whose path is the OAuth callback, or ``None`` if unfixable.

    iSolarCloud must redirect the user back to Home Assistant's OAuth callback view,
    which is registered at :data:`OAUTH_CALLBACK_PATH` (``/api/sungrow_hass/callback``).
    Users occasionally paste just their Home Assistant base URL into the ``redirect_uri``
    field (e.g. ``http://192.168.0.218:8123``), which sends iSolarCloud to the HA
    homepage instead of the callback endpoint and silently drops the ``code`` query
    parameter (#340).

    Rules applied here:

    - Whitespace is stripped.
    - Trailing slashes on the base URL are collapsed.
    - If the URI already ends with :data:`OAUTH_CALLBACK_PATH`, it is returned as-is.
    - If it looks like a bare base URL (has a scheme and host, no path or just ``/``),
      the callback path is appended.
    - Anything else — a URI with an *incorrect* non-empty path, a value missing the
      scheme, or an empty string — is refused by returning ``None`` so the caller can
      surface a clear validation error rather than silently sending iSolarCloud a
      URI that would misroute the callback.
    """
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    # Require a scheme so we never silently accept ``example.com`` (no scheme -> Sungrow
    # would reject the redirect anyway, but the failure would be far from the input).
    if "://" not in text:
        return None
    if text.endswith(OAUTH_CALLBACK_PATH):
        return text
    # Split scheme + rest, then split host + path.
    scheme, rest = text.split("://", 1)
    if "/" in rest:
        host, path = rest.split("/", 1)
        path = "/" + path
    else:
        host = rest
        path = ""
    # Accept bare base URLs (``http://host:port`` or ``http://host:port/``) and auto-
    # append the callback path. Reject anything with a non-empty, non-slash path that
    # doesn't end in the callback — that's a mis-configuration a user should fix
    # deliberately, not one we should paper over.
    if path in ("", "/"):
        return f"{scheme}://{host}{OAUTH_CALLBACK_PATH}"
    return None


# Matches an OAuth ``code`` parameter anywhere in pasted input — including a bare
# ``code=...`` query string or fragment (``code=...``, ``?code=...``, ``#code=...``) that
# carries no scheme, which is how users paste only part of the address bar.
_CODE_PARAM_RE = re.compile(r"(?:^|[?&#])code=([^&#\s]*)")


def _extract_authorization_code(raw: str | None) -> str | None:
    """Pull the OAuth ``code`` out of whatever the user pasted, or ``None``.

    The manual-entry fallback accepts a bare code, a full redirect URL (query *or*
    fragment), or just the ``code=...`` query string / fragment copied straight out of
    the address bar.

    That last shape is what stranded users in #396: only inputs starting with the
    literal ``http`` were parsed, so a pasted ``code=E5s9st`` was trusted verbatim and
    sent to the token endpoint as the literal code ``"code=E5s9st"`` — which
    iSolarCloud rejects as an invalid authorization code. The scheme test was also
    case-sensitive, so an upper-case ``HTTP://`` URL was treated as a bare code.

    Returns ``None`` when the input is empty, or is a URL/query that carries no usable
    ``code`` parameter — callers surface a validation error rather than sending a
    value that cannot work. A value with a known non-``code`` shape (e.g. a URL with a
    different query) is refused rather than guessed at.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    match = _CODE_PARAM_RE.search(text)
    if match is not None:
        return unquote(match.group(1)) or None
    # No ``code`` parameter: a URL or a stray ``code=`` fragment means the user pasted
    # the wrong thing, so refuse it instead of sending the whole string as the code.
    if "code=" in text or "://" in text:
        return None
    return text


def _parse_winet_properties(props: dict[str, Any]) -> tuple[str | None, str | None]:
    """Extract ``(inverter_serial, model)`` from a WiNet-S mDNS TXT-record dict.

    The dongle advertises ``inverter=1;<type_code>;<serial>;1;<x>;<model>;...``. TXT
    values may arrive as ``bytes``; a missing/short field yields ``None``.
    """
    raw: Any = props.get("inverter")
    if isinstance(raw, bytes):
        raw = raw.decode(errors="replace")
    if not raw:
        return None, None
    parts = str(raw).split(";")
    serial = parts[2].strip() if len(parts) > 2 and parts[2].strip() else None
    model = parts[5].strip() if len(parts) > 5 and parts[5].strip() else None
    return serial, model


def _parse_extra_measure_points(raw: str | None) -> dict[str, str]:
    """Parse a comma-separated 'point_id=code' list into a mapping.

    Whitespace around entries is ignored; duplicate point_ids keep the last value.
    """
    out: dict[str, str] = {}
    if not raw:
        return out
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if "=" not in entry:
            raise vol.Invalid(f"Extra measure point '{entry}' must be in the form point_id=code")
        point_id, code = entry.split("=", 1)
        point_id = point_id.strip()
        code = code.strip()
        if not point_id or not code:
            raise vol.Invalid("point_id and code must not be empty")
        if not point_id.isdigit():
            raise vol.Invalid(f"point_id must be numeric, got '{point_id}'")
        out[point_id] = code
    return out


@dataclass(frozen=True)
class WinetDongle:
    """A single WiNet-S dongle discovered by :func:`async_discover_winet_dongles`.

    ``host`` is the reachable IPv4 address (as a string) the config flow can hand to
    Modbus. ``serial`` and ``model`` come from the dongle's ``inverter`` TXT record
    (see :func:`_parse_winet_properties`) — either may be ``None`` when the record is
    absent or truncated, which is fine: the identify step later reads the same fields
    from Modbus directly. ``mdns_name`` is the fully-qualified mDNS instance name so
    tests and diagnostics can distinguish two dongles that share a serial (rare, but
    possible with cloned firmware in a lab).
    """

    host: str
    serial: str | None
    model: str | None
    mdns_name: str | None


async def async_discover_winet_dongles(
    hass: HomeAssistant, *, timeout: float = DISCOVERY_BROWSE_TIMEOUT
) -> list[WinetDongle]:
    """Actively scan the LAN for WiNet-S dongles via HA's shared zeroconf instance.

    Runs an ephemeral :class:`AsyncServiceBrowser` on ``_http._tcp.local.`` for
    ``timeout`` seconds, filters for instance names starting with ``WiNet-WebServer``
    (case-insensitive — Sungrow ships mixed case), resolves each hit and returns a
    :class:`WinetDongle` per unique IPv4 record. On any zeroconf error, or when the
    integration is running in a test environment without zeroconf, returns an empty
    list so the caller can fall back to the manual IP step without a hard failure.

    The browser is cancelled before this function returns, so calling it repeatedly
    (e.g. from a wizard "Rescan" action) does not leak background tasks.
    """
    try:
        from homeassistant.components import zeroconf as ha_zc
        from zeroconf import IPVersion, ServiceStateChange
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo
    except ImportError:
        _LOGGER.debug("zeroconf not installed; local-modbus discovery unavailable")
        return []

    try:
        aiozc = await ha_zc.async_get_async_instance(hass)
    except Exception as err:  # pylint: disable=broad-except
        # In tests or when the zeroconf integration is disabled the instance getter
        # can raise. Fall back to "no discovery" rather than propagating, so the
        # manual IP path stays reachable.
        _LOGGER.debug("could not obtain zeroconf instance: %s", err)
        return []

    zc = aiozc.zeroconf
    seen_names: set[str] = set()

    def _handler(zeroconf: Any, service_type: str, name: str, state_change: Any) -> None:
        if state_change != ServiceStateChange.Added:
            return
        if name.lower().startswith("winet-webserver"):
            seen_names.add(name)

    browser = AsyncServiceBrowser(zc, ["_http._tcp.local."], handlers=[_handler])
    try:
        await asyncio.sleep(timeout)
    finally:
        await browser.async_cancel()

    results: list[WinetDongle] = []
    seen_hosts: set[str] = set()
    for name in sorted(seen_names):
        info = AsyncServiceInfo("_http._tcp.local.", name)
        try:
            if not await info.async_request(zc, 2500):
                continue
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.debug("could not resolve %s via mDNS: %s", name, err)
            continue
        addrs = info.ip_addresses_by_version(IPVersion.V4Only)
        if not addrs:
            continue
        host = str(addrs[0])
        # A dongle that answers on multiple interfaces can advertise the same host
        # more than once. Deduplicate — first hit wins, later ones are noise.
        if host in seen_hosts:
            continue
        seen_hosts.add(host)
        props = info.decoded_properties or {}
        serial, model = _parse_winet_properties(props)
        results.append(WinetDongle(host=host, serial=serial, model=model, mdns_name=info.server))
    return results


async def async_read_modbus_identity(host: str, port: int = DEFAULT_MODBUS_PORT) -> tuple[str | None, str | None]:
    """Best-effort read of ``(model_name, serial)`` from a Sungrow inverter over Modbus.

    Opens a short-lived :class:`SungrowModbusClient` against ``host:port`` and reads the
    full realtime input-register set once. Pulls the ``inverter_serial`` string (10
    ASCII registers at wire 4989) and the ``device_type_code`` u16 at wire 4999 out
    of the result, mapping the type code to a human-readable model name via the
    shared ``resolve_enum_value`` table used by the sensor pipeline.

    Returns ``(None, None)`` on any transport / decode failure, so the wizard can
    fall through to the manual-details form instead of aborting. Either component
    may be ``None`` independently when the register wasn't populated by the firmware
    (very old dongles), which is the "partial success" case the wizard surfaces.
    """
    identity, _ = await async_probe_modbus(host, port)
    return identity


async def async_probe_modbus(host: str, port: int = DEFAULT_MODBUS_PORT) -> tuple[tuple[str | None, str | None], bool]:
    """Read ``(model, serial)`` and detect whether the dongle encrypts (#574).

    Returns ``((model, serial), encrypted)``. An SG-D dongle accepts the connection but
    ignores plain frames, so the plain attempt is abandoned after
    :data:`MODBUS_PROBE_TIMEOUT` and retried over AES. A plain dongle answers that first
    attempt in milliseconds, so healthy hardware never pays for the second path.

    The bounded plain attempt only decides *which transport to try first*, never that a
    device is absent: a slow but plain dongle (a 7-block SH hybrid on a busy LAN) that
    misses the deadline is still read once more, unbounded, before the probe reports
    failure. That keeps this helper's contract identical to the pre-#574 identify read.

    A Modbus *exception response* counts as plain traffic — the dongle parsed the frame —
    so an unusual register can never switch the transport.
    """
    from ..measure_points import resolve_enum_value
    from ..modbus import SungrowModbusClient, SungrowModbusError

    data: dict[str, Any] | None = None
    encrypted = False
    # Order matters: a bounded plain attempt (fast on healthy plain hardware), then a
    # bounded AES attempt (an SG-D dongle), then one unbounded plain attempt so a slow
    # but plain dongle is never reported as absent.
    for request_encryption, bounded in ((False, True), (True, True), (False, False)):
        client = SungrowModbusClient(host, port=port, encrypted=request_encryption)
        try:
            try:
                if bounded:
                    async with asyncio.timeout(MODBUS_PROBE_TIMEOUT):
                        data = await client.async_read_realtime()
                else:
                    data = await client.async_read_realtime()
            except (SungrowModbusError, TimeoutError) as err:
                _LOGGER.debug(
                    "modbus identity read failed for %s:%s (encrypted=%s): %s",
                    host,
                    port,
                    request_encryption,
                    err,
                )
                continue
            # Trust the transport the client settled on, not the one requested: an AES
            # request to a dongle that answers the key request with a no-crypto sentinel
            # runs as plain traffic and must be recorded that way.
            encrypted = client.encrypted
            break
        finally:
            client.close()
    if data is None:
        return (None, None), False

    serial_raw = data.get("inverter_serial", {}).get("value")
    serial = str(serial_raw).strip() if serial_raw else None
    type_code_raw = data.get("device_type_code", {}).get("value")
    model: str | None = None
    if type_code_raw is not None:
        try:
            model = resolve_enum_value("device_type_code", int(type_code_raw))
        except ValueError, TypeError:
            model = None
    return (model or None, serial or None), encrypted
