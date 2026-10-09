# Troubleshooting

This page covers the most common problems reported with the Sungrow iSolarCloud
integration. Please read it before opening an issue.

## Enable debug logging

Add this to your `configuration.yaml`, restart Home Assistant, and reproduce the
problem:

```yaml
logger:
  default: info
  logs:
    custom_components.sungrow: debug
    pysolarcloud: debug
```

When sharing logs, **redact your App Key, App Secret, and any tokens.**

---

## "Invalid authentication" / "Operation failed" during setup

These are almost always caused by the App ID, redirect URI, or API approval, not
by the integration itself.

1. **Use only the numeric App ID.** In the iSolarCloud developer portal the
   application URL looks like `.../editApplication?id=1234`. Enter **`1234`** in
   the *App ID* field — not the whole URL.
2. **Your API access must be approved by Sungrow.** New applications sit in
   *pending approval* and authorization will fail until approved. This commonly
   takes about a week. You cannot proceed before approval.
3. **Enable OAuth 2.0** for your application in the developer portal.
4. **The redirect URI must match exactly** in three places: the developer portal,
   the value you enter in Home Assistant, and what gets used during the token
   exchange. Scheme (`http`/`https`), host/IP, and path must all match.
   - Local: `http://homeassistant.local:8123/api/sungrow_hass/callback`
   - Nabu Casa: `https://<your-id>.ui.nabu.casa/api/sungrow_hass/callback`
5. **The hub is created first, then you authorize it.** After you submit your
   credentials Home Assistant creates the hub and prompts you to *authorize* it
   (a reconfigure/authorize notification on the integration). Creating the hub
   first registers the `/api/sungrow_hass/callback` endpoint, so the redirect
   resolves even on a brand-new install (this is the fix for the *404 on the
   callback during a first-time setup*). Open the prompt and a *Waiting for
   authorization* screen appears; log in and approve the app and the code is
   captured automatically.
6. **Manual entry is the fallback.** If the redirect does not complete (for
   example the callback endpoint returns an error, or iSolarCloud strips the
   `flow_id` query parameter), the screen automatically switches to an *Enter
   Authorization Code* form after a short wait. Paste the `code` value from the
   URL bar there — or paste the whole redirect URL and the integration extracts
   the code for you. Make sure the base redirect URI still matches the developer
   portal exactly. Even once you're on this form, **finishing the login in your
   browser still completes setup automatically** — a redirect that lands late is
   no longer lost.

---

## Entities go "unavailable" after restarting / updating Home Assistant

**This is handled automatically by current versions.** Very old versions
(pre-0.3.0) did not persist the rotated refresh token, so after a restart the
stored token was already invalid and every entity went unavailable — the only
workaround was to delete and re-add the integration.

The integration now:

- Saves refreshed tokens back to the config entry automatically, so they
  survive restarts.
- If the stored credentials ever do become invalid, Home Assistant shows a
  **"Reconfigure"/reauth** prompt for the integration. Click it and re-authorize
  — you no longer need to delete and re-add the integration or lose your entity
  history.

If you are on a pre-0.3.0 version, please update first.

---

## Entities flicker to "unavailable" on a single bad poll

They shouldn't any more. A single failed poll (a momentary network drop or a
transient iSolarCloud 5xx) used to flip every entity for the plant to
*unavailable* until the next successful interval. The integration now keeps
serving the **last-known values through a short grace period (~15 minutes)** and
retries in the background, so a brief blip is invisible on your dashboards.
Entities only go unavailable if the failures persist beyond that window — which
usually points at a real, sustained outage or an auth/whitelist problem (see the
sections below).

How the coordinator reacts to each poll:

```mermaid
flowchart TD
    P["Poll iSolarCloud"] --> R{Result?}
    R -->|Success| OK["Serve fresh data<br/>restore interval · clear Repairs"]
    R -->|"Auth dead<br/>(E900/E912…)"| RA["Trigger re-authorization"]
    R -->|"Rate limit<br/>(E998/E999)"| BK["Back off interval (×2, ≤1 h)<br/>raise a Repair"]
    R -->|"Whitelist<br/>(E918/E919)"| WL["Raise a Repair"]
    R -->|"Transient<br/>(network · 5xx)"| GR{"Within ~15 min<br/>grace window?"}
    GR -->|Yes| KEEP["Keep last-known values<br/>(stay available)"]
    GR -->|No| UN["Mark entities unavailable"]
```

---

## A "Repair" appeared: whitelist rejection or rate limit

The integration raises a Home Assistant **Repair** (Settings → System → Repairs)
when iSolarCloud rejects requests for a reason you can act on:

- **"iSolarCloud rejected the request (whitelist)" (E918/E919).** Your account or
  the IP address Home Assistant calls from is not on the API application's
  whitelist. Open the **iSolarCloud Developer Portal → your application** and add
  the IP/account to the whitelist (or disable the whitelist). The integration
  recovers automatically once the request is accepted, and the Repair clears
  itself.
- **"iSolarCloud API rate limit reached" (E998/E999).** You've exceeded the
  hourly/monthly call quota (the free plan allows ~2000 calls/hour). The
  integration **automatically backs off** — waiting the delay the API suggests
  when it gives one, otherwise doubling the effective polling interval, up to a
  1-hour cap — so it stops hammering the API, but to fix the
  root cause, **raise the polling interval** (Configure → Polling interval) and,
  if you have per-device sensors enabled, consider turning them off (each device
  type adds a call per poll). The Repair clears once the quota resets.
- **"Approaching the iSolarCloud API call limit".** This is the *proactive* early
  warning (raised **before** iSolarCloud starts rejecting anything). The integration
  now tracks the request rate it generates itself, tagged by call type, over a
  trailing hour; once that observed rate reaches ~80% of the ~2000 calls/hour budget
  it raises this Repair and names the biggest contributor (for example the *realtime
  plant poll* or, on the user-account transport, the *per-poll device-list fetch*).
  It's advisory only — nothing is throttled or dropped — so you have headroom to act
  before requests start failing (E999). Fix it the same way: **raise the polling
  interval** and, if you don't need them, turn off per-device sensors. The Repair
  clears automatically once the observed rate drops back under the threshold. The
  exact observed per-call-type rate is included in the **diagnostics download**
  (under each plant's `api_call_rate`) if you want to see which calls dominate.
- **"Dispatch keepalive stopped".** While a forced state is active — **Force charge**,
  **Force discharge** or **Stop** — the integration runs a background keepalive (the
  External-EMS heartbeat) that holds the inverter in that state. If that keepalive stops
  unexpectedly, the inverter times out of forced mode and the command silently stops
  being applied — so this Repair is raised. To recover, set **Battery Mode** to
  **Self-consumption** and then back to the mode you wanted, which restarts the
  keepalive; the Repair clears when the keepalive restarts or you leave forced mode.
  If it keeps recurring, enable debug logging (below) and open an issue with the log
  around the time it happened.
- **"Dispatch command was not applied".** After you command **Force charge**, **Force
  discharge** or **Stop**, the integration reads the inverter's Energy Management Mode
  back to confirm it actually entered **Forced** mode. If the write was accepted but the inverter
  stayed in **Self-consumption**, it re-sends the forced-mode command once; if it *still*
  hasn't switched, this Repair is raised — the command isn't taking effect. This can
  happen on some models/firmware or API plans. Try **Self-consumption** then **Force
  charge**/**Force discharge** again; if it persists, your account/model may not support
  cloud dispatch (some require External-EMS to be enabled). The Repair clears once a
  command is confirmed applied or you leave forced mode.
- **Forced charge/discharge ends on its own.** That is intentional. **Forced Dispatch
  Duration** (default **60 minutes**) auto-reverts a forced mode to **Self-consumption**
  so the command cannot silently persist across hours or restarts. Raise the duration if
  you need a longer window, or set it to **0** only if you deliberately want no
  auto-revert (not recommended). The `sungrow.set_battery_mode` service can also pass a
  one-shot `duration_minutes`.

---

## User-account (unofficial) login fails or shows "account or password incorrect"

The **Cloud (user account)** transport logs in with your normal iSolarCloud email/password
via the unofficial app/web API. If setup (or reauth) fails:

- **"account or password incorrect" — check the region first.** This is most often a
  **wrong region**, not a wrong password: logging in against the wrong regional gateway
  returns that message. Pick the region your account actually uses (the same one you log
  into on the iSolarCloud app/web). Repeated failed attempts can temporarily **lock the
  account**, so confirm the region before retrying.
- **Confirm the credentials** are exactly what works in the official app (no stray spaces).
- If it worked before and suddenly fails, the unofficial API may have changed — the
  transport is experimental. The developer **Cloud-only** transport is the robust option.
- Dispatch (number/select) is available on this transport when the plant’s devices accept
  parameter writes; battery-only controls still require an ESS/battery device. Prefer the
  developer Cloud-only transport for the official OpenAPI path and fullest device metrics.

---

## Sensors update too often / not often enough

The default polling interval is **5 minutes**. You can change it:

**Settings → Devices & Services → Sungrow → Configure → Polling interval.**

iSolarCloud typically allows ~2000 API calls/hour, so very low intervals across
many sensors can still be served, but a conservative interval is gentler on the
API and your account. If you do hit the quota, the integration automatically
backs off and raises a Repair — see [A "Repair" appeared](#a-repair-appeared-whitelist-rejection-or-rate-limit).

---

## The Energy dashboard can't use my sensors

The integration infers `device_class` and `state_class` from each sensor's unit (energy,
power, voltage, current, temperature, etc.). Energy sensors (`Wh`/`kWh`/`MWh`) are
exposed with `device_class: energy` and `state_class: total_increasing`, which the
Energy dashboard requires. If a specific sensor still isn't selectable, open an
issue with the sensor's unit and the `code` shown in its attributes.

### "state class total_increasing, but its state is not strictly increasing"

iSolarCloud computes some lifetime totals server-side rather than reading them off a
meter. **Total Load Consumption** is a balance of PV, grid and battery flows, and when the
server recomputes it the total can step *down* by a fraction of a kWh (e.g. 8635.66 →
8635.56). Home Assistant logs that warning, and would read the drop as a meter reset.

The integration holds the server-derived load totals (plant point `83124`, ESS device
points `13130` and `13137`) at their last good value through a small dip, and publishes
the real figure again once it climbs back past the held value, so no energy is lost
([#487](https://github.com/KRoperUK/sungrow-hass/issues/487)). They stay
`total_increasing`, so they remain Energy-dashboard sources. A drop of more than 10% isn't
treated as noise: it is passed through, so a genuine counter reset still reads as one.
Held readings are logged at debug level (see [Enable debug logging](#enable-debug-logging)).

The last good value is kept in memory, so the first reading after a Home Assistant restart
is accepted as-is. If the server happens to be mid-dip at that moment, the warning can
appear once.

### "The unit of … has changed" on a per-device sensor (user-account transport)

On the **Cloud (user account)** transport, per-device readings come from the device list,
completed by a per-device realtime call. That realtime call can return values with no unit,
in the point's documented base unit (e.g. inverter **Total Yield** `35255000` for 35255 kWh).
Overnight, when an inverter is asleep and the device list shows `--`, the sensor used to
switch to that unit-less value, so Home Assistant raised a statistics Repair (unit `kWh` →
none) and the lifetime yield read 1000× too high.

Unit-less backfilled points now take the documented catalog unit (`Wh` → shown as `kWh`),
so the unit stays put ([#588](https://github.com/KRoperUK/sungrow-hass/issues/588)). After
updating, the Repair can appear once more as the unit returns to `kWh`. A sensor that has
only ever recorded without a unit (such as Total Yield) has Wh-scale history. Relabelling
that history as `kWh` keeps it 1000× too high, so deleting the old statistics is the
cleaner choice.
If you never resolved the earlier Repair, it clears itself once the unit is back.

---

## A device (EV charger, meter, etc.) isn't showing up

The plant realtime endpoint only returns the point IDs the integration knows to
ask for, so hardware the upstream library hasn't catalogued — e.g. a **Sungrow
AC011E EV charger** ([#18](https://github.com/KRoperUK/sungrow-hass/issues/18)) —
won't create sensors automatically even though it appears in the iSolarCloud app.

First, check the [Model support matrix](model-support.md) — the value may be a known
limitation of your inverter model rather than a bug.

To help map it:

1. **Download diagnostics.** Go to **Settings → Devices & services → Sungrow
   iSolarCloud → ⋮ → Download diagnostics**. The JSON is redacted (no tokens or
   secrets) and now includes:
   - `all_devices` — every device on your plant, including the charger, with its
     `device_type` (unmapped hardware shows a raw numeric type).
   - `device_realtime` — a best-effort per-device realtime fetch for each device
     type, so any reachable charger points show up here.
   - `points_catalog` — a flattened, per-device list of **every point your hardware
     reports** (point ID, name, value, unit), so you can copy the IDs you want into
     **Extra measure points** without portal-spelunking.
2. **Attach that JSON to [#18](https://github.com/KRoperUK/sungrow-hass/issues/18)**
   so the point IDs can be added to the default mapping.
3. **Surface the device's own sensors.** Enable **Configure → Create per-device
   sensors**. Each discovered device is then polled for its own realtime points and
   gets sensors under its own device card. Combine with **Extra measure points**
   (`point_id=code`, e.g. `<id>=ev_charger_power`) if the charger's points aren't
   returned by default — recognised codes like `ev_charger_power` /
   `ev_charger_energy` get a friendly name automatically. Leave the option off if
   you only need plant-level data (it adds extra API calls).

---

## The battery / charge / discharge controls are missing

On a **PV-only plant** (solar panels and an inverter, no battery) the battery
dispatch controls are **intentionally hidden**. That includes **Charge/Discharge
Command**, **Charge/Discharge Power**, **SOC Upper/Lower Limit**, **Forced
Charging**, **Forced Charge Target SOC**, and **Battery First Mode**.

This is deliberate. Sending a charge/discharge command to an inverter that has no
battery can push it into **External-EMS ("Dispatched running") mode**, where the
inverter follows the (impossible) battery command and **stops generating** — one
report saw a battery-less inverter sit at a few watts all day until the command
was cleared. Hiding these controls removes the footgun. The integration decides
by looking for a battery/ESS device on the plant, so if you *do* have a battery
but the controls are missing, make sure the battery shows up as its own device in
the iSolarCloud app (and file an issue with a diagnostics dump).

Non-battery controls — **Export Limitation**, **Export Limit (Power/%)**, and
**Active Power Limiting** — remain available on PV-only plants.

---

## Local Modbus (WiNet-S)

These apply to a [local Modbus entry](local-modbus.md). Cloud-only setups are unaffected.
Cloud and local never merge values onto the same entities.

### The WiNet-S wasn't auto-discovered

Discovery uses **mDNS/zeroconf**, which does **not** cross subnets or VLANs by default.

- Make sure Home Assistant and the WiNet-S are on the **same network segment**. If they're
  on different VLANs/subnets, the discovery card won't appear.
- If discovery is dismissed, it reappears the next time the dongle is seen; you can also
  reload the integration or restart Home Assistant to re-trigger it.
- A **DHCP reservation** for the dongle keeps the host stable after setup.

### Local reads fail / "Cannot connect" over Modbus

The dongle is reachable for mDNS (port 80) but Modbus reads use **TCP port 502** (or the
port you configured for a Modbus proxy). If local sensors are unavailable:

- Confirm the WiNet-S IP is correct and **reachable on port 502** from the Home Assistant
  host (a firewall/VLAN ACL may block 502 even when the web UI on 80 is reachable). Behind
  a proxy, check the entry's port matches the proxy's listen port (**Reconfigure** shows it).
- The WiNet-S allows only a **limited number of Modbus TCP clients** — if another tool
  (another HA integration, evcc, a Modbus poller, node-RED) already holds the connection,
  reads here can fail intermittently. Close the other client, or put a Modbus proxy in
  front of the dongle and point every client — this entry included, via its **port** — at
  the proxy (see [Local Modbus → Using a Modbus proxy](local-modbus.md#using-a-modbus-proxy-custom-port)).
- If the dongle's IP changed, rediscovery updates the stored host, or use **Reconfigure**
  on the local entry.

### Local setup fails on an SG-D inverter (encrypted Modbus)

The **SG-D** series (SG3K-D, SG5K-D, SG8K-D) and some newer dongles do not speak plain
Modbus TCP — they wrap every frame in an AES-128 envelope, so a plain client connects but
never gets an answer. The setup wizard detects this by retrying over the encrypted
transport and stores the result on the entry, so a fresh setup normally Just Works. If an
existing local entry was created before that support landed, it is still pinned to plain
Modbus:

- Open **Reconfigure** on the local entry and save it unchanged — it re-reads the
  transport at the current endpoint and stores the result. Re-adding the entry
  (**Settings → Devices & Services → Add Integration → Sungrow → Modbus Only**) also
  works.
- A plain Modbus **proxy** in the path will break encrypted hardware: point the entry at
  the dongle or the inverter's LAN port directly.
- Diagnostics for the entry include `modbus_diagnostics.encrypted`, which reports which
  transport is in use — useful when reporting a problem.

### The Ethernet port on the inverter appears dead

On several Sungrow inverter models the **internal LAN port is disabled by default**
and has to be turned on from the iSolarCloud app before Modbus TCP is reachable:

1. Open the **iSolarCloud** mobile app.
2. **Support** → **Local Access** and sign in with the installer credentials
   (`admin` / `pw8888` — these are fixed by Sungrow and the same for every unit).
3. **More** → **Communication Settings** → toggle **Inverter ETH port** on.
4. Give the inverter a minute to acquire an IP, then check your router for the
   new lease. Discovery in Home Assistant should pick it up on the next scan.

For stability, **the internal LAN port is preferred over the WiNet-S dongle** where
both are available — the dongle's firmware is still catching up with the LAN path
in Sungrow's own tooling.

*(Documented by the community for the yaml-based
[Sungrow SHx Modbus project](https://github.com/mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant/blob/main/doc/faq.md);
same procedure applies here since the underlying protocol is Modbus TCP.)*

### WiNet-S drops connections or reads flap in and out

The WiNet-S dongle is known to close idle Modbus TCP sessions, and pymodbus does not
always recover cleanly on the next poll. The integration reconnects once per read and
serialises requests over one socket to keep the dongle happy — but if reads still
flap in and out, a stateful **Modbus proxy** in front of the dongle is the standard
community workaround:

- Install [`Akulatraxas/ha-modbusproxy`](https://github.com/Akulatraxas/ha-modbusproxy)
  from HACS (Add-on Store on HAOS / Supervised, or as a Docker sidecar on Container).
- Point the proxy `upstreamhost` at the WiNet-S IP, leave the port at `502`.
- **Reconfigure** the local Sungrow entry and enter the proxy's host and **Modbus TCP
  port** instead of the WiNet-S address. The proxy holds one persistent connection to the dongle and
  multiplexes clients cleanly.

If reads recover with the proxy but not without it, the fault is in the dongle's
TCP handling — nothing the integration can fix on its own.

*(Approach borrowed from the same
[community FAQ](https://github.com/mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant/blob/main/doc/faq.md#modbus-connection-issues).)*

### After a power cut the inverter has no IP address

Some inverters only acquire a DHCP lease after a **full cold-boot**, not just an AC
cycle. If the LAN port is enabled but the router shows no lease:

1. Switch **AC** off at the isolator, wait 10 seconds.
2. Switch the **battery** off (if fitted), wait 10 seconds.
3. Switch the **DC** disconnect on the side of the inverter, wait **two minutes**
   for the capacitors to bleed down.
4. Restore power **in reverse order** — DC → battery → AC — and give the
   inverter about 5 minutes to boot before checking your router.

*(Sequence from the [community FAQ](https://github.com/mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant/blob/main/doc/faq.md#properly-restart-your-inverter).)*

### Local `daily_yield` vs cloud daily yield

Local SG-RS firmware often does not reset the daily register at midnight. The local entry
**derives** calendar-day yield from lifetime `total_yield`. Cloud daily remains the
iSolarCloud figure. They can differ — that is expected with two independent sources.
Prefer the cloud daily entity or the local derived entity deliberately in Energy /
automations.

Optional debug: enable **Expose raw Modbus daily_yield register dump** on the **local**
entry options, then copy `attributes.daily_yield_diagnostic` from Dev Tools if you need to
file a register-map issue.

### My inverter model isn't read over Modbus

Local Modbus maps the **SG-RS / SG-RT** single- and three-phase string inverters and
the **SH-RS / SH-RT** hybrid families. Family is auto-detected from the device-type
register (5000) or the configured model string. Dedicated meter maps aren't wired yet
([#219](https://github.com/KRoperUK/sungrow-hass/issues/219)) — use the **cloud** entry
for those metrics. An SBR/SBH battery can be read locally as an experimental, opt-in
extra; see [SBR / SBH battery pack](local-modbus.md#sbr-sbh-battery-pack-experimental).

If a model in a supported family isn't detected, the diagnostics dump for the local
entry includes the raw `device_type_code` and the resolved family; that's the fastest
way to file a mapping issue.

### No grid or house-load data over local Modbus

`load_power`, `daily_imported_energy`, `daily_exported_energy` and the `meter_*` points
all come from the **external grid meter** (a CT clamp or DTSU666), not from the inverter
itself. With no meter wired or commissioned, the inverter answers those registers with
`0` rather than the "not available" sentinel — indistinguishable from a real reading.

Rather than publish a permanent and entirely plausible `0 kWh` of import/export into the
Energy dashboard, the integration omits those points when it detects no meter, so the
entities read `unknown` — or are never created, if they never had a value. Detection uses
meter **voltage**: a wired meter always reports a live grid voltage even at zero power
flow. Only zero values are dropped, so if your firmware doesn't expose meter voltage but
does count import/export, those counters are kept.

If your meter **is** fitted and the lifetime `total_imported_energy` /
`total_exported_energy` counters work but `daily_imported_energy` /
`daily_exported_energy` is stuck at `0` or missing, the integration derives the daily
figures from the lifetime ones (`total − start-of-day`) and takes the register over
entirely. Those entities carry `source: modbus_derived` and — because the derived value is
ours, monotonic within the day and reset at local midnight — are published as
`device_class: energy`, `state_class: total_increasing`, so they can be selected directly
as **Grid consumption** / **Return to grid** on the Energy dashboard. This is the widely
reported case where the daily register reads `0` while the lifetime totals are correct
(e.g. [mkaiser#529](https://github.com/mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant/issues/529))
— the same register map, so the register addresses line up with that project.

There are two setups where the *lifetime* counters are empty too, and the derived sensors
cannot appear — there is genuinely no local grid data to work from:

- **iHomeManager / external EMS.** When the inverter reports `Running in External EMS
  mode` (wire register 12999 = `0x4000`, local `running_state_raw`), an iHomeManager
  on RS485-1 owns metering and the DTSU666 feeds it rather than the inverter — so the
  inverter's `5600-5606` / `5740-5745` / `13009-13010` registers stay at the
  `0xFFFF`/`0x7FFF` sentinels (or plain `0` / rejected blocks via WiNet-S) even though
  the meter is wired and live
  ([#519](https://github.com/KRoperUK/sungrow-hass/issues/519),
  [mkaiser#651](https://github.com/mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant/issues/651)).
  The local entry logs an explicit iHomeManager hint in this state and records
  `modbus_diagnostics.external_ems: true`. Read the iHM directly instead: enable
  **Modbus TCP port 503** in its config WLAN UI and poll it (unit 247, e.g. grid total
  active power at 8156) alongside this integration, e.g. via ha-modbus-manager's
  "Sungrow iHomeManager EMS" template. Use port 503 for EMS metering — port 502 on
  the iHM serves the wallbox line when a charger is attached.
- **Firmware that never populates them.** Some SH hardware reports `0` for both the daily
  *and* the lifetime import/export registers
  ([mkaiser#364](https://github.com/mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant/issues/364)).

In both cases use a **cloud** entry for grid figures.

Check `modbus_diagnostics.meter_present` (and `external_ems`) in the local entry's
diagnostics download:

- `false` — no meter detected. PV, battery and inverter-output metrics still work; use
  the **cloud** entry for grid import/export, which iSolarCloud computes server-side.
- `true` but the values still look wrong — that's a register-mapping problem worth
  reporting. Attach the diagnostics download.

Note that `total_active_power` is the inverter's AC output, not house consumption, and
`battery_power` shows the battery covering load. A house drawing 411 W entirely from the
battery will show `total_active_power: 411` with no grid import at all — that is correct,
not a missing-data symptom.

---

## "Unable to import component: cannot import name 'UserAuth' from 'pysolarcloud'"

This is not an integration bug — it means the **generic `pysolarcloud` package from PyPI
is installed alongside** the `sungrow-isolarcloud` fork this integration depends on. Both
ship a module named `pysolarcloud`, so the import resolves to the wrong one (the generic
package has no `UserAuth`, which the `cloud_user` transport needs).

It typically appears after a Home Assistant update rebuilds the Python environment and
re-resolves dependencies — most often if you also run another Sungrow integration that
declares the generic `pysolarcloud`.

To fix:

1. Remove the conflicting integration (or its requirement) so only
   `sungrow-isolarcloud` provides `pysolarcloud`, then restart Home Assistant.
2. Re-install/update this integration via HACS so its pinned
   `sungrow-isolarcloud==…` (see `manifest.json`) is reinstalled, then restart.

If it persists, open an issue with your installed packages — `pip list | grep -i
solarcloud` from the Home Assistant environment shows which distributions are present.

---

## Still stuck?

Open a [bug report](https://github.com/KRoperUK/sungrow-hass/issues/new/choose)
with your integration version, Home Assistant version, gateway region, and debug
logs (tokens redacted).
