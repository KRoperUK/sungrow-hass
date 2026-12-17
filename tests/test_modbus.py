"""Tests for the local Modbus transport (#159)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.sungrow.modbus import SungrowModbusClient, SungrowModbusError
from custom_components.sungrow.modbus_crypto import MAX_ENCRYPTED_READ_COUNT
from custom_components.sungrow.modbus_registers import (
    DAILY_YIELD_DIAG_CANDIDATE_ADDRESSES,
    DAILY_YIELD_DIAG_COUNT,
    DAILY_YIELD_DIAG_START,
    DEVICE_TYPE_CODE_TO_FAMILY,
    REGISTER_MAPS,
    SBR_BATTERY_INPUT_POINTS,
    SG_RS_INPUT_POINTS,
    SH_RT_INPUT_POINTS,
    ModbusPoint,
    block_bounds,
    block_partitions,
    daily_yield_diagnostic_dump,
    decode_registers,
    family_for_device_type_code,
    is_external_ems_mode,
    meter_appears_present,
    needs_derived_daily_yield,
    suppress_absent_meter_points,
    total_yield_point_for_family,
)

# ---------------------------------------------------------------------------
# Register decoding (pure functions)
# ---------------------------------------------------------------------------


def test_decode_types_and_scales():
    """u16/s16/u32/s32 decode with the right sign, word order (low first) and scale."""
    points = (
        ModbusPoint(0, "u16_scaled", "u16", 0.1, "Hz"),
        ModbusPoint(1, "s16_neg", "s16", 0.1, "°C"),
        ModbusPoint(2, "u32_low_first", "u32", 1, "Wh"),
        ModbusPoint(4, "s32_neg", "s32", 1, "W"),
    )
    # u16=499 -> 49.9 ; s16=65486 (=-50) -> -5.0 ; u32=[300,1] -> 300+65536 ; s32=[0,0xFFFF]=-65536
    registers = [499, 65486, 300, 1, 0, 0xFFFF]
    out = decode_registers(points, 0, registers)
    assert out["u16_scaled"]["value"] == 49.9
    assert out["s16_neg"]["value"] == -5.0
    assert out["u32_low_first"]["value"] == 300 + 65536
    assert out["s32_neg"]["value"] == -65536
    # Shape matches the cloud transport + carries the source marker.
    assert out["u16_scaled"] == {"code": "u16_scaled", "value": 49.9, "unit": "Hz", "source": "modbus"}


def test_decode_skips_points_outside_the_block():
    """A point whose registers fall outside the read block is skipped, not mis-decoded."""
    points = (ModbusPoint(10, "in", "u16", 1, None), ModbusPoint(99, "out", "u16", 1, None))
    out = decode_registers(points, 10, [42])
    assert "in" in out and out["in"]["value"] == 42
    assert "out" not in out


def test_decode_omits_nan_sentinel_values():
    """Points marked with nan_value are omitted when the raw register matches."""
    points = (
        ModbusPoint(0, "present", "u16", 0.1, "V"),
        ModbusPoint(1, "absent", "u16", 0.1, "V", nan_value=0xFFFF),
    )
    out = decode_registers(points, 0, [2404, 0xFFFF])
    assert "present" in out
    assert "absent" not in out


# ---------------------------------------------------------------------------
# String data_type support (#323)
# ---------------------------------------------------------------------------
# Sungrow packs ASCII fields (serial number, firmware version) in consecutive
# registers with two bytes per register, high byte first. The decoder must
# reconstruct the string, strip trailing NUL padding, and treat a fully empty
# field as "not populated" so unsupported firmwares don't produce empty sensors.


def test_string_point_register_count_uses_length():
    """A string ModbusPoint spans ``length`` registers, not the numeric-type fallback."""
    point = ModbusPoint(4989, "inverter_serial", "string", 1, None, length=10)
    assert point.register_count == 10


def test_string_point_rejects_zero_length():
    """A string with no declared length is a configuration error, not silent success."""
    point = ModbusPoint(4989, "bad", "string", 1, None)  # length defaults to 0
    with pytest.raises(ValueError, match="length"):
        _ = point.register_count


def test_decode_string_reads_big_endian_ascii():
    """Two ASCII bytes per register, high byte first — the mkaiser/Sungrow convention."""
    point = ModbusPoint(0, "inverter_serial", "string", 1, None, length=5)
    # 'A'=0x41, 'B'=0x42, ...
    registers = [0x4142, 0x4344, 0x4546, 0x4748, 0x494A]
    out = decode_registers((point,), 0, registers)
    assert out["inverter_serial"]["value"] == "ABCDEFGHIJ"
    # Strings are unitless and still tagged source=modbus.
    assert out["inverter_serial"]["unit"] is None
    assert out["inverter_serial"]["source"] == "modbus"


def test_decode_string_strips_trailing_nul_padding():
    """Sungrow pads short serials with NUL — never leak them into HA."""
    point = ModbusPoint(0, "inverter_serial", "string", 1, None, length=4)
    # "A12" + trailing NULs across two registers.
    registers = [0x4131, 0x3200, 0x0000, 0x0000]  # "A", "1", "2", NUL...
    out = decode_registers((point,), 0, registers)
    assert out["inverter_serial"]["value"] == "A12"


def test_decode_string_omitted_when_all_nul():
    """A fully NUL / empty field means the firmware doesn't expose the point."""
    point = ModbusPoint(0, "battery_firmware_version", "string", 1, None, length=4)
    registers = [0x0000] * 4
    out = decode_registers((point,), 0, registers)
    assert "battery_firmware_version" not in out


def test_decode_string_strips_non_printable_control_bytes():
    """Some firmwares leak zero-padding mid-string; those bytes get dropped cleanly."""
    point = ModbusPoint(0, "inverter_firmware_version", "string", 1, None, length=3)
    # "V1" + NUL + more real chars + NUL, imitating a corrupted mid-string zero.
    registers = [0x5631, 0x0056, 0x3200]  # 'V','1',NUL,'V','2',NUL
    out = decode_registers((point,), 0, registers)
    # Interior NULs are stripped; the printable characters remain.
    assert out["inverter_firmware_version"]["value"] == "V1V2"


def test_decode_string_survives_undecodable_bytes():
    """Non-ASCII bytes are silently dropped (support snapshots must still round-trip)."""
    point = ModbusPoint(0, "inverter_serial", "string", 1, None, length=3)
    # 0xFF is not valid ASCII; the decoder should ignore it, not raise.
    registers = [0x4142, 0xFFFF, 0x4344]  # "AB", <invalid>, "CD"
    out = decode_registers((point,), 0, registers)
    assert out["inverter_serial"]["value"] == "ABCD"


def test_decode_string_and_numeric_share_a_block():
    """A string point and neighbouring numeric points decode together in one block."""
    points = (
        ModbusPoint(0, "inverter_serial", "string", 1, None, length=3),
        ModbusPoint(4, "device_type_code", "u16", 1, None),
    )
    registers = [0x5347, 0x2D33, 0x2E36, 0, 3355]  # "SG-3.6" + padding + 3355
    out = decode_registers(points, 0, registers)
    assert out["inverter_serial"]["value"] == "SG-3.6"
    assert out["device_type_code"]["value"] == 3355


def test_block_partitions_counts_string_length_for_cap():
    """A 15-register string is charged 15 registers against the 125-cap accounting."""
    points = (
        ModbusPoint(1000, "big_string", "string", 1, None, length=15),
        ModbusPoint(1020, "neighbour", "u16", 1),
    )
    # With a 10-register cap the string alone exceeds the cap — verify the
    # partitioner then breaks between the two points rather than merging.
    blocks = block_partitions(points, max_block_size=10)
    assert all(count <= 15 for _, count in blocks), blocks  # cap is clamped up to point size
    # Two distinct blocks because the neighbour doesn't fit in the same read.
    assert len(blocks) == 2
    # But it MUST fit in the standard 100-register cap.
    blocks_default = block_partitions(points)
    assert len(blocks_default) == 1
    assert blocks_default[0][1] == 21  # 15 (string) + 5 (gap) + 1 (u16)


def test_block_bounds_includes_full_string_span():
    """block_bounds reports the trailing register of a string point too."""
    points = (
        ModbusPoint(4989, "inverter_serial", "string", 1, None, length=10),
        ModbusPoint(5030, "total_active_power", "s32", 1, "W"),
    )
    start, count = block_bounds(points)
    assert start == 4989
    assert start + count == 5032  # s32 ends at 5030+2


# ---------------------------------------------------------------------------
# ARM + DSP subsystem software strings (#333)
# ---------------------------------------------------------------------------
# The register audit reconciled our SG-RS + SH-RT maps against mkaiser and
# TCzerny. Both projects expose 15-register string fields at wires 4953
# (ARM software) and 4968 (DSP software); we surface them as diagnostic
# sensors that fall through the empty-string skip when unpopulated.


@pytest.mark.parametrize("map_name", ["sg_rs", "sh_rt"])
def test_arm_and_dsp_strings_present_in_family_maps(map_name):
    """Both string points appear in the SG-RS and SH-RT input maps (#333)."""
    from custom_components.sungrow.modbus_registers import REGISTER_MAPS

    codes = {p.code: p for p in REGISTER_MAPS[map_name]}
    for code, address, length in (
        ("arm_software_version", 4953, 15),
        ("dsp_software_version", 4968, 15),
    ):
        point = codes.get(code)
        assert point is not None, f"{code} missing from {map_name}"
        assert point.data_type == "string"
        assert point.address == address
        assert point.length == length


def test_arm_and_dsp_strings_are_diagnostic():
    """LOCAL_IDENTITY_CODES gates the sensor layer's DIAGNOSTIC categorisation (#333)."""
    from custom_components.sungrow.modbus_registers import LOCAL_IDENTITY_CODES

    assert "arm_software_version" in LOCAL_IDENTITY_CODES
    assert "dsp_software_version" in LOCAL_IDENTITY_CODES


def test_arm_and_dsp_strings_decode_from_realistic_bytes():
    """A 15-register block round-trips into a printable version string."""
    from custom_components.sungrow.modbus_registers import SG_RS_INPUT_POINTS

    arm = next(p for p in SG_RS_INPUT_POINTS if p.code == "arm_software_version")
    # "SAPPHIRE-H_01011.95.12" — mkaiser doc example, packed high-byte first.
    text = "SAPPHIRE-H_01011.95.12"
    padded = text.ljust(arm.length * 2, "\x00")  # 30 bytes total for 15 regs
    registers = [(ord(padded[i]) << 8) | ord(padded[i + 1]) for i in range(0, arm.length * 2, 2)]
    out = decode_registers((arm,), arm.address, registers)
    assert out["arm_software_version"]["value"] == "SAPPHIRE-H_01011.95.12"
    assert out["arm_software_version"]["unit"] is None
    assert out["arm_software_version"]["source"] == "modbus"


def test_sg_rs_low_block_still_fits_after_arm_dsp_addition():
    """The SG-RS low block (4951..5035) stays comfortably under the 125-register cap (#333)."""
    from custom_components.sungrow.modbus_registers import SG_RS_INPUT_POINTS

    required = tuple(p for p in SG_RS_INPUT_POINTS if not p.optional)
    blocks = block_partitions(required)
    # A single low block covers everything from the protocol_version u32 at 4951
    # to the last required SG-RS point. It must fit under 125 registers so
    # pymodbus accepts it.
    assert len(blocks) == 1
    _, count = blocks[0]
    assert count <= 125


def test_sg_rs_optional_meter_points_never_widen_the_required_block():
    """Optional meter/load registers are read apart from the low block (#598).

    An SG firmware that lacks one of them answers Illegal Data Address for the whole
    request, so they must not share a read with the identity/yield/power points.
    """
    required = tuple(p for p in SG_RS_INPUT_POINTS if not p.optional)
    required_blocks = block_partitions(required)
    all_blocks = block_partitions(SG_RS_INPUT_POINTS)
    assert required_blocks[0] in all_blocks
    assert all_blocks == [required_blocks[0], (5082, 2), (5090, 2), (5215, 1)]


def _sg_point(code: str) -> ModbusPoint:
    return next(p for p in SG_RS_INPUT_POINTS if p.code == code)


def test_sg_rs_meter_and_load_points_decode_signed_low_word_first():
    """5082/5090 are s32 low-word-first; a negative reading (import) keeps its sign (#598)."""
    meter = _sg_point("meter_active_power")
    load = _sg_point("load_power")
    assert (meter.address, meter.data_type) == (5082, "s32")
    assert (load.address, load.data_type) == (5090, "s32")

    # -1500 W = 0xFFFFFA24, low word first.
    out = decode_registers((meter,), 5082, [0xFA24, 0xFFFF])
    assert out["meter_active_power"]["value"] == -1500
    assert out["meter_active_power"]["unit"] == "W"

    out = decode_registers((load,), 5090, [0x0834, 0x0000])
    assert out["load_power"]["value"] == 2100


def test_sg_rs_export_power_is_decoded_as_16_bit_until_verified():
    """5215 follows the reference's int16, not the reporter's s32 (#598)."""
    export = _sg_point("export_power_raw")
    assert (export.address, export.data_type) == (5215, "s16")

    assert decode_registers((export,), 5215, [0xFF38])["export_power_raw"]["value"] == -200
    # 0x7FFF is the not-available sentinel for a signed 16-bit register.
    assert decode_registers((export,), 5215, [0x7FFF]) == {}


def test_sg_rs_meter_points_are_optional_and_share_sh_codes():
    """All three new SG points are optional and reuse the canonical hybrid codes."""
    sh_codes = {p.code for p in SH_RT_INPUT_POINTS}
    for code in ("meter_active_power", "load_power", "export_power_raw"):
        assert _sg_point(code).optional is True
        assert code in sh_codes
    assert not any(p.optional for p in SH_RT_INPUT_POINTS)


def test_sg_rs_without_a_meter_drops_zero_load_and_export():
    """An SG with no meter answers 0 W; that must not surface as a real reading (#387)."""
    payload = {
        "total_active_power": _pt(3200, "W"),
        "meter_active_power": _pt(0, "W"),
        "load_power": _pt(0, "W"),
        "export_power_raw": _pt(0, "W"),
    }

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is False
    assert out == {"total_active_power": _pt(3200, "W")}


def test_sg_rs_live_meter_power_proves_the_meter_is_fitted():
    """Non-zero meter power is a positive presence signal, so load and export are kept (#598)."""
    payload = {
        "meter_active_power": _pt(-850, "W"),
        "load_power": _pt(0, "W"),
        "export_power_raw": _pt(850, "W"),
    }

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is True
    assert out == payload


def test_optional_points_merge_only_when_contiguous():
    near = (
        ModbusPoint(100, "a", "u16", 1, None),
        ModbusPoint(200, "b", "u16", 1, None, optional=True),
        ModbusPoint(201, "c", "u16", 1, None, optional=True),
        ModbusPoint(203, "d", "u16", 1, None, optional=True),
    )
    assert block_partitions(near) == [(100, 1), (200, 2), (203, 1)]


# ---------------------------------------------------------------------------
# Byte-BCD protocol version (#333)
# ---------------------------------------------------------------------------
# Wire 4951 is a u32 whose top three bytes are byte-BCD encoded — each byte
# carries two decimal digits (high nibble = tens, low nibble = units).
# Example from TCzerny: 0x01015300 → "V1.1.53".


def test_version_bcd_register_count_is_two():
    """A version_bcd point occupies two registers, like a u32."""
    point = ModbusPoint(4951, "protocol_version", "version_bcd", 1, None)
    assert point.register_count == 2


def test_decode_version_bcd_matches_documented_example():
    """0x01015300 decodes to 'V1.1.53' — the mkaiser/TCzerny worked example."""
    point = ModbusPoint(0, "protocol_version", "version_bcd", 1, None)
    # u32 low-word-first: 0x01015300 = low 0x5300, high 0x0101.
    registers = [0x5300, 0x0101]
    out = decode_registers((point,), 0, registers)
    assert out["protocol_version"]["value"] == "V1.1.53"
    assert out["protocol_version"]["unit"] is None
    assert out["protocol_version"]["source"] == "modbus"


def test_decode_version_bcd_omits_unpopulated_register():
    """An all-zero register means the firmware doesn't expose the version."""
    point = ModbusPoint(0, "protocol_version", "version_bcd", 1, None)
    out = decode_registers((point,), 0, [0, 0])
    assert "protocol_version" not in out


def test_decode_version_bcd_rejects_invalid_bcd_digits():
    """A byte whose nibble is > 9 isn't valid BCD — treat as unpopulated."""
    point = ModbusPoint(0, "protocol_version", "version_bcd", 1, None)
    # 0xAB as the "major" byte: high nibble A, low nibble B — not valid BCD.
    # Low word 0x0000, high word 0xAB01 -> u32 = 0xAB010000.
    registers = [0x0000, 0xAB01]
    out = decode_registers((point,), 0, registers)
    assert "protocol_version" not in out


def test_decode_version_bcd_handles_zero_minor_and_patch():
    """A version like V2.0.0 decodes even though minor and patch are zero bytes.

    The all-zero *raw* is treated as unpopulated, but a non-zero raw with zero
    minor / patch bytes must produce the correct version string.
    """
    point = ModbusPoint(0, "protocol_version", "version_bcd", 1, None)
    # 0x02000000 -> V2.0.0 (major=0x02, minor=0x00, patch=0x00).
    registers = [0x0000, 0x0200]
    out = decode_registers((point,), 0, registers)
    assert out["protocol_version"]["value"] == "V2.0.0"


def test_protocol_version_present_in_both_family_maps():
    """protocol_version appears in the SG-RS and SH-RT maps at wire 4951."""
    from custom_components.sungrow.modbus_registers import REGISTER_MAPS

    for family in ("sg_rs", "sh_rt"):
        codes = {p.code: p for p in REGISTER_MAPS[family]}
        point = codes.get("protocol_version")
        assert point is not None, f"protocol_version missing from {family}"
        assert point.data_type == "version_bcd"
        assert point.address == 4951


def test_protocol_version_is_diagnostic():
    """protocol_version is in LOCAL_IDENTITY_CODES so it lands under Diagnostic."""
    from custom_components.sungrow.modbus_registers import LOCAL_IDENTITY_CODES

    assert "protocol_version" in LOCAL_IDENTITY_CODES


def test_block_bounds_covers_all_points_in_one_read():
    """block_bounds spans from the lowest address to past the highest (incl. 32-bit width)."""
    points = (
        ModbusPoint(10, "first", "u16", 1),
        ModbusPoint(20, "wide", "u32", 1),
        ModbusPoint(40, "last", "u16", 1),
    )
    start, count = block_bounds(points)
    assert start == 10
    assert start + count == 41


def test_block_partitions_splits_wide_gaps():
    """Wide address gaps are split into separate reads."""
    points = (
        ModbusPoint(10, "low", "u16", 1),
        ModbusPoint(300, "high", "u16", 1),
        ModbusPoint(310, "higher", "u16", 1),
    )
    blocks = block_partitions(points, max_gap=256)
    assert blocks == [(10, 1), (300, 11)]


def test_block_partitions_keeps_nearby_points_together():
    """Nearby points are kept in a single block."""
    points = (
        ModbusPoint(10, "a", "u16", 1),
        ModbusPoint(12, "b", "u16", 1),
        ModbusPoint(15, "c", "u32", 1),
    )
    blocks = block_partitions(points, max_gap=256)
    assert blocks == [(10, 7)]


def test_sh_rt_map_partitions_stay_under_modbus_count_cap():
    """The SH-RT map partitions into reads small enough for a single Modbus request (#318).

    Before this fix, points 4999..5241 collapsed into a single 243-register block
    that pymodbus refuses to send (spec cap = 125). Every block must now fit and
    the map must still cover the full register range from the serial-number
    block up past the high hybrid registers.
    """
    blocks = block_partitions(SH_RT_INPUT_POINTS)
    # Every read must be within the Modbus function-4 protocol limit.
    assert blocks, "expected at least one block"
    assert all(count <= 125 for _, count in blocks), blocks
    # First block starts at or before the device-type register 4999 (the serial
    # at 4989 pulls the block start down when local identity strings are mapped).
    assert blocks[0][0] <= 4999
    # Full range still covered: last block must reach the high hybrid registers.
    # 13279 + 15 = 13294 for the battery firmware string, or 13047 for the last
    # numeric point on models that don't expose the firmware strings.
    assert max(start + count for start, count in blocks) >= 13046


def test_block_partitions_enforces_max_block_size():
    """A cluster larger than ``max_block_size`` is split into multiple reads."""
    # 200 contiguous u16 points would be one block by gap alone, but must be
    # split when ``max_block_size`` is enforced.
    points = tuple(ModbusPoint(1000 + i, f"p{i}", "u16", 1) for i in range(200))
    blocks = block_partitions(points, max_block_size=100)
    assert len(blocks) >= 2
    assert all(count <= 100 for _, count in blocks)
    # No point is dropped: registers [1000, 1200) are all covered.
    covered = {addr for start, count in blocks for addr in range(start, start + count)}
    assert covered == {1000 + i for i in range(200)}


def test_block_partitions_clamps_to_modbus_protocol_max():
    """``max_block_size`` cannot exceed the 125-register Modbus function-4 cap."""
    # Ask for a huge cap; the function must still keep every block <= 125.
    points = tuple(ModbusPoint(1000 + i, f"p{i}", "u16", 1) for i in range(300))
    blocks = block_partitions(points, max_block_size=10_000)
    assert all(count <= 125 for _, count in blocks), blocks


# ---------------------------------------------------------------------------
# Register-map safety (regression guard for #318)
# ---------------------------------------------------------------------------
# These tests are parametrized over every family in ``REGISTER_MAPS`` so a new
# map added later cannot silently reintroduce the 243-register block that
# pymodbus refuses to send. If someone extends SH-RT with points that widen the
# 4999..5241 cluster past 125 again, the guard here trips before it ever hits
# a user's WiNet-S.


@pytest.mark.parametrize("family", sorted(REGISTER_MAPS.keys()))
def test_every_register_map_partitions_within_modbus_cap(family):
    """Every family's map splits into reads that fit a single Modbus request (#318)."""
    points = REGISTER_MAPS[family]
    blocks = block_partitions(points)
    for start, count in blocks:
        assert 1 <= count <= 125, f"{family}: block {(start, count)} exceeds Modbus cap"


@pytest.mark.parametrize("family", sorted(REGISTER_MAPS.keys()))
def test_every_register_map_point_is_covered_by_a_block(family):
    """Partitioning never drops a point: each address range sits inside one block (#318)."""
    points = REGISTER_MAPS[family]
    blocks = block_partitions(points)
    for point in points:
        point_end = point.address + point.register_count
        covered = any(start <= point.address and point_end <= start + count for start, count in blocks)
        assert covered, f"{family}: point {point.code}@{point.address} not covered by any block"


def _capped_modbus_client_cls(*, cap: int = 125):
    """Fake pymodbus client that mirrors the real 125-register-per-request cap.

    Any read whose ``count`` exceeds ``cap`` is returned as an error response with
    the exact message shape pymodbus surfaces (``1 < count N < 125 !``), so the
    end-to-end test reproduces the failure users hit in #318 rather than silently
    passing when a map explodes.
    """
    inner = MagicMock()
    inner.connected = True
    inner.connect = AsyncMock(return_value=True)
    inner.close = MagicMock()
    inner.requested = []

    async def _read(address, count, device_id):
        inner.requested.append((address, count))
        result = MagicMock()
        if count > cap:
            result.isError.return_value = True
            result.__str__ = lambda _s: f"1 < count {count} < {cap} !"
        else:
            result.isError.return_value = False
            result.registers = [0] * count
        return result

    inner.read_input_registers = AsyncMock(side_effect=_read)
    cls = MagicMock(return_value=inner)
    return cls, inner


@pytest.mark.parametrize("family", sorted(REGISTER_MAPS.keys()))
async def test_read_realtime_never_asks_pymodbus_for_more_than_the_cap(family):
    """End-to-end: reading each family never triggers pymodbus's 125-register rejection (#318).

    This is the regression that would have caught the SH10RS crash before release:
    on the buggy code path the SH-RT/SH-RS map produced a 243-register read that
    a cap-enforcing fake pymodbus rejects with ``1 < count 243 < 125 !`` — exactly
    the error users reported.
    """
    cls, inner = _capped_modbus_client_cls(cap=125)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", model=family)
        _skip_family_detect(client)
        # Should not raise: every block read must fit under 125 registers.
        await client.async_read_realtime()
    assert inner.requested, f"{family}: expected at least one read"
    assert all(count <= 125 for _, count in inner.requested), (
        f"{family}: pymodbus would reject reads {[c for _, c in inner.requested if c > 125]}"
    )


def test_sg_rs_low_block_decodes_a_realistic_frame():
    """A realistic SG-RS low-register frame decodes to sane, correctly-scaled values."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count

    def put(addr, *values):
        for i, v in enumerate(values):
            regs[addr - start + i] = v

    put(4999, 9732)  # device type
    put(5002, 389)  # daily yield 38.9 kWh
    put(5003, 6305, 0)  # total yield 6305 kWh (u32 low-first)
    put(5007, 472)  # internal temp 47.2 C
    put(5016, 300, 0)  # total DC power 300 W
    put(5018, 2404)  # phase A voltage 240.4 V
    put(5030, 259, 0)  # total active power 259 W
    put(5035, 499)  # grid frequency 49.9 Hz

    out = decode_registers(low_points, start, regs)
    assert out["daily_yield"]["value"] == 38.9
    assert out["total_yield"]["value"] == 6305
    assert out["internal_temperature"]["value"] == 47.2
    assert out["total_dc_power"]["value"] == 300
    assert out["phase_a_voltage"]["value"] == 240.4
    assert out["total_active_power"]["value"] == 259
    assert out["grid_frequency"]["value"] == 49.9  # regression: scale is ×0.1, not ×0.01


def test_family_for_device_type_code_maps_known_codes():
    """Known device-type codes resolve to a register-map family."""
    for code, family in DEVICE_TYPE_CODE_TO_FAMILY.items():
        assert family_for_device_type_code(code) == family
    # Spot-check SH hybrids from the mkaiser device-type map (#219).
    assert family_for_device_type_code(0x0E03) == "sh_rt"  # SH10RT
    assert family_for_device_type_code(0x0D0F) == "sh_rs"  # SH5.0RS
    # SG family — every documented SG-RS / SG-RT variant now resolves (#330).
    assert family_for_device_type_code(0x2603) == "sg_rs"  # SG3.0RS
    assert family_for_device_type_code(0x2604) == "sg_rs"  # SG3.6RS
    assert family_for_device_type_code(0x2609) == "sg_rs"  # SG10RS
    assert family_for_device_type_code(0x2430) == "sg_rt"  # SG5.0RT
    assert family_for_device_type_code(0x2433) == "sg_rt"  # SG10RT
    assert family_for_device_type_code(0x2437) == "sg_rt"  # SG20RT
    # MG hybrids fill out the small-hybrid family (#330).
    assert family_for_device_type_code(0x0D29) == "sh_rs"  # MG8RL
    assert family_for_device_type_code(0x0D2A) == "sh_rs"  # MG10RL


def test_family_for_device_type_code_returns_none_for_unknown():
    """Unknown codes return None so callers can fall back."""
    assert family_for_device_type_code(99999) is None
    assert family_for_device_type_code(None) is None


def test_register_maps_cover_all_model_families():
    """Every ModelFamily that has a map key is registered (#219)."""
    assert set(REGISTER_MAPS) >= {"sg_rs", "sg_rt", "sh_rs", "sh_rt"}
    assert REGISTER_MAPS["sg_rt"] is REGISTER_MAPS["sg_rs"]
    assert REGISTER_MAPS["sh_rs"] is REGISTER_MAPS["sh_rt"]


# ---------------------------------------------------------------------------
# SungrowModbusClient (pymodbus mocked)
# ---------------------------------------------------------------------------


def _mock_client_cls(registers, *, connected=True, connect_ok=True, is_error=False):
    """Patch AsyncModbusTcpClient with a stub whose read returns ``registers``.

    The mock always returns the same register list regardless of the requested
    address/count, which is good enough for the tests that only look at one
    specific offset.
    """
    inner = MagicMock()
    inner.connected = connected
    inner.connect = AsyncMock(return_value=connect_ok)
    result = MagicMock()
    result.isError.return_value = is_error
    result.registers = registers
    inner.read_input_registers = AsyncMock(return_value=result)
    inner.close = MagicMock()
    cls = MagicMock(return_value=inner)
    return cls, inner


def _skip_family_detect(client: SungrowModbusClient) -> None:
    """Mark family detection done so tests can focus on a single read path."""
    client._family_detected = True  # noqa: SLF001


async def test_read_realtime_returns_decoded_points():
    """A successful read yields the decoded SG-RS points tagged source=modbus."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count
    regs[5035 - start] = 499  # grid frequency
    cls, inner = _mock_client_cls(regs)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        # Restrict to the low block so the test only exercises one read.
        client.model = "_test_sg_rs_low"
        with patch.dict("custom_components.sungrow.modbus.REGISTER_MAPS", {"_test_sg_rs_low": low_points}, clear=False):
            data = await client.async_read_realtime()
    assert data["grid_frequency"]["value"] == 49.9
    assert data["grid_frequency"]["source"] == "modbus"
    inner.read_input_registers.assert_awaited_once()


async def test_read_connects_when_not_connected():
    """The client connects before reading if the socket isn't up yet."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    cls, inner = _mock_client_cls([0] * count, connected=False)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        _skip_family_detect(client)
        client.model = "_test_sg_rs_low"
        with patch.dict("custom_components.sungrow.modbus.REGISTER_MAPS", {"_test_sg_rs_low": low_points}, clear=False):
            await client.async_read_realtime()
    inner.connect.assert_awaited_once()


async def test_connect_failure_raises():
    """A failed connect raises SungrowModbusError after a recreate attempt."""
    cls, _ = _mock_client_cls([], connected=False, connect_ok=False)
    with (
        patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls),
        pytest.raises(SungrowModbusError, match="Could not connect"),
    ):
        await SungrowModbusClient("10.0.0.1").async_read_realtime()


@pytest.mark.parametrize(
    ("host", "failure", "expected"),
    [
        ("10.0.0.1", None, "Could not connect"),
        (
            "192.168.7.42",
            ConnectionRefusedError("[Errno 111] Connect call failed ('192.168.7.42', 502)"),
            "Connect call failed",
        ),
        (
            "winet-s.lan",
            ConnectionRefusedError("[Errno 111] Connect call failed ('172.16.4.9', 502)"),
            "Connect call failed",
        ),
        ("10.0.0.1", ConnectionError("Not connected[AsyncModbusTcpClient(10.0.0.1:502)]"), "Not connected"),
    ],
)
async def test_last_error_in_diagnostics_has_no_host_or_port(host, failure, expected):
    """Recorded errors omit the LAN host/port but stay identifiable (#533)."""
    if failure is None:
        cls, _ = _mock_client_cls([], connected=False, connect_ok=False)
    else:
        cls, inner = _mock_client_cls([])
        inner.read_input_registers = AsyncMock(side_effect=failure)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient(host)
        _skip_family_detect(client)
        with pytest.raises(SungrowModbusError):
            await client.async_read_realtime()
    last_error = client.modbus_diagnostics["last_error"]
    for leaked in (host, "192.168.7.42", "172.16.4.9", "502"):
        assert leaked not in last_error
    assert "<host>" in last_error
    # The underlying failure is still recognisable from the message.
    assert expected in last_error


async def test_connect_failure_recreates_and_succeeds():
    """When the first connect() fails, a fresh client is opened and the read continues."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count
    regs[5035 - start] = 501

    dead = MagicMock()
    dead.connected = False
    dead.connect = AsyncMock(return_value=False)
    dead.close = MagicMock()

    healthy = MagicMock()
    healthy.connected = False
    healthy.connect = AsyncMock(return_value=True)
    healthy.close = MagicMock()
    ok = MagicMock()
    ok.isError.return_value = False
    ok.registers = regs
    healthy.read_input_registers = AsyncMock(return_value=ok)

    # __init__ builds dead; ensure_connected recreates → healthy.
    cls = MagicMock(side_effect=[dead, healthy])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        _skip_family_detect(client)
        client.model = "_test_connect_heal"
        with patch.dict(
            "custom_components.sungrow.modbus.REGISTER_MAPS",
            {"_test_connect_heal": low_points},
            clear=False,
        ):
            data = await client.async_read_realtime()
    assert data["grid_frequency"]["value"] == 50.1
    dead.connect.assert_awaited()
    dead.close.assert_called()
    healthy.connect.assert_awaited()
    healthy.read_input_registers.assert_awaited()


async def test_read_error_raises_and_drops_connection():
    """A Modbus error result raises and closes the connection so the next read reconnects."""
    cls, inner = _mock_client_cls([0] * 37, is_error=True)
    with (
        patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls),
        pytest.raises(SungrowModbusError, match="failed"),
    ):
        client = SungrowModbusClient("10.0.0.1")
        _skip_family_detect(client)
        client.model = "_test_error"
        with patch.dict(
            "custom_components.sungrow.modbus.REGISTER_MAPS",
            {"_test_error": (ModbusPoint(0, "x", "u16", 1),)},
            clear=False,
        ):
            await client.async_read_realtime()
    # Permanent (non-connection) protocol error still force-disconnects once.
    assert inner.close.call_count >= 1


async def test_not_connected_error_reconnects_and_succeeds():
    """A mid-session 'Not connected' error recreates the client and retries once."""
    from pymodbus.exceptions import ConnectionException

    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count
    regs[5035 - start] = 499

    first = MagicMock()
    first.connected = True
    first.connect = AsyncMock(return_value=True)
    first.close = MagicMock()
    first.read_input_registers = AsyncMock(side_effect=ConnectionException("Not connected[AsyncModbusTcpClient]"))

    second = MagicMock()
    second.connected = False
    second.connect = AsyncMock(return_value=True)
    second.close = MagicMock()
    ok = MagicMock()
    ok.isError.return_value = False
    ok.registers = regs
    second.read_input_registers = AsyncMock(return_value=ok)

    cls = MagicMock(side_effect=[first, second])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        _skip_family_detect(client)
        client.model = "_test_reconnect"
        # Replace the client created in __init__ with our first mock.
        client._client = first  # noqa: SLF001
        with patch.dict(
            "custom_components.sungrow.modbus.REGISTER_MAPS",
            {"_test_reconnect": low_points},
            clear=False,
        ):
            data = await client.async_read_realtime()
    assert data["grid_frequency"]["value"] == 49.9
    first.close.assert_called()
    second.connect.assert_awaited()
    second.read_input_registers.assert_awaited()


async def test_stale_connected_flag_still_reconnects_after_failure():
    """After a connection failure the next poll can open a fresh socket."""
    from pymodbus.exceptions import ConnectionException

    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count
    regs[5035 - start] = 500

    dead = MagicMock()
    dead.connected = True  # stale flag: thinks it's up
    dead.connect = AsyncMock(return_value=True)
    dead.close = MagicMock()
    dead.read_input_registers = AsyncMock(side_effect=ConnectionException("Not connected[x]"))

    healthy = MagicMock()
    healthy.connected = False
    healthy.connect = AsyncMock(return_value=True)
    healthy.close = MagicMock()
    ok = MagicMock()
    ok.isError.return_value = False
    ok.registers = regs
    healthy.read_input_registers = AsyncMock(return_value=ok)

    # __init__ constructs once; recreate after the failed read constructs ``healthy``.
    cls = MagicMock(side_effect=[MagicMock(), healthy])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("192.168.1.93")
        _skip_family_detect(client)
        client.model = "_test_stale"
        client._client = dead  # noqa: SLF001
        with patch.dict(
            "custom_components.sungrow.modbus.REGISTER_MAPS",
            {"_test_stale": low_points},
            clear=False,
        ):
            data = await client.async_read_realtime()
    assert data["grid_frequency"]["value"] == 50.0


def test_decode_omits_zero_optional_channels():
    """Optional phase/MPPT channels that report 0 are omitted (unavailable in HA)."""
    points = (
        ModbusPoint(0, "phase_b_voltage", "u16", 0.1, "V", nan_value=0xFFFF, omit_zero=True),
        ModbusPoint(1, "mppt1_current", "u16", 0.1, "A"),  # zero is legitimate at night
    )
    out = decode_registers(points, 0, [0, 0])
    assert "phase_b_voltage" not in out
    assert out["mppt1_current"]["value"] == 0.0


async def test_unsupported_address_block_is_skipped_but_other_blocks_return_data():
    """An Illegal Data Address (exception_code=2) block is skipped; other blocks are decoded."""
    test_points = (
        ModbusPoint(0, "ok", "u16", 1),
        # Far enough away to force a second read block.
        ModbusPoint(300, "also_unsupported", "u16", 1),
    )
    cls, inner = _mock_client_cls([], is_error=True)

    def side_effect(address, count, device_id):
        result = MagicMock()
        result.isError.return_value = True
        if address == 0:
            result.__str__ = lambda _s: "ExceptionResponse(dev_id=1, function_code=132, exception_code=2)"
        else:
            result.__str__ = lambda _s: "ExceptionResponse(dev_id=1, function_code=132, exception_code=4)"
        return result

    inner.read_input_registers = AsyncMock(side_effect=side_effect)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        _skip_family_detect(client)
        client.model = "_test_skip"
        with (
            patch.dict(
                "custom_components.sungrow.modbus.REGISTER_MAPS",
                {"_test_skip": test_points},
                clear=False,
            ),
            pytest.raises(SungrowModbusError, match="exception_code=4"),
        ):
            await client.async_read_realtime()
    # The illegal-address block was skipped; the second block raised a different error.
    assert inner.read_input_registers.await_count == 2


async def test_sg_rs_firmware_without_meter_registers_keeps_the_low_block():
    """A firmware that rejects 5082/5090/5215 still returns every required point (#598).

    The optional registers are read in their own requests, so Illegal Data Address on
    them skips just those blocks instead of discarding the identity/yield/power block.
    """

    def side_effect(address, count, device_id):
        result = MagicMock()
        if address >= 5082:
            result.isError.return_value = True
            result.__str__ = lambda _s: "ExceptionResponse(dev_id=1, function_code=132, exception_code=2)"
        else:
            result.isError.return_value = False
            regs = [0] * count
            regs[5035 - address] = 499
            result.registers = regs
        return result

    cls, inner = _mock_client_cls([])
    inner.read_input_registers = AsyncMock(side_effect=side_effect)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        _skip_family_detect(client)
        client.model = "sg_rs"
        data = await client.async_read_realtime()

    assert data["grid_frequency"]["value"] == 49.9
    assert {"meter_active_power", "load_power", "export_power_raw"}.isdisjoint(data)
    assert client.modbus_diagnostics["skipped_blocks"] == [
        {"start": 5082, "count": 2},
        {"start": 5090, "count": 2},
        {"start": 5215, "count": 1},
    ]


async def test_unknown_model_raises():
    """An unmapped model raises rather than silently returning nothing."""
    cls, _ = _mock_client_cls([])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", model="sh_hybrid_not_yet_mapped")
        _skip_family_detect(client)
        with pytest.raises(SungrowModbusError, match="register map"):
            await client.async_read_realtime()


async def test_read_passes_configured_unit_as_device_id():
    """The configured unit id is forwarded to pymodbus as device_id."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    cls, inner = _mock_client_cls([0] * count)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=3)
        _skip_family_detect(client)
        client.model = "_test_sg_rs_low"
        with patch.dict("custom_components.sungrow.modbus.REGISTER_MAPS", {"_test_sg_rs_low": low_points}, clear=False):
            await client.async_read_realtime()
    assert inner.read_input_registers.await_args.kwargs["device_id"] == 3


async def test_family_auto_detection_reads_device_type_code_and_switches_map():
    """On first read the client detects family from register 5000 and switches maps."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count
    regs[4999 - start] = 9732  # SG-RS device-type code
    regs[5035 - start] = 499  # grid frequency
    cls, inner = _mock_client_cls(regs)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        # Restrict to low block to keep the test focused on one read after detection.
        with patch.dict("custom_components.sungrow.modbus.REGISTER_MAPS", {"sg_rs": low_points}, clear=False):
            data = await client.async_read_realtime()
    assert client.model == "sg_rs"
    assert data["grid_frequency"]["value"] == 49.9
    # First call is family detection, second call is the block read.
    assert inner.read_input_registers.await_count == 2


async def test_family_auto_detection_falls_back_to_configured_model_for_unknown_code():
    """An unknown device-type code keeps the configured model."""
    low_points = tuple(p for p in SG_RS_INPUT_POINTS if p.address < 6000 and not p.optional)
    start, count = block_bounds(low_points)
    regs = [0] * count
    regs[4999 - start] = 12345  # Unknown device-type code
    regs[5035 - start] = 499
    cls, inner = _mock_client_cls(regs)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", model="sg_rs")
        with patch.dict("custom_components.sungrow.modbus.REGISTER_MAPS", {"sg_rs": low_points}, clear=False):
            await client.async_read_realtime()
    assert client.model == "sg_rs"
    assert inner.read_input_registers.await_count == 2


def _zero_register_side_effect(device_type_code: int):
    """A read that returns zeros, with ``device_type_code`` at register 4999."""

    def side_effect(address, count, device_id):
        result = MagicMock()
        result.isError.return_value = False
        result.registers = [0] * count
        if address == 4999 and count == 1:
            result.registers[0] = device_type_code
        return result

    return side_effect


async def test_sh25t_zero_mppt3_is_available_at_night():
    """A known three-tracker SH25T keeps MPPT3 when its night-time reading is zero."""
    cls, inner = _mock_client_cls([])
    inner.read_input_registers = AsyncMock(side_effect=_zero_register_side_effect(3624))  # SH25T

    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", model="SH25T")
        data = await client.async_read_realtime()

    assert data["mppt3_voltage"]["value"] == 0.0
    assert data["mppt3_current"]["value"] == 0.0
    assert "mppt4_voltage" not in data
    assert "mppt4_current" not in data
    # Un-suppressing zeros is scoped to MPPT trackers: the other zero-suppressed points
    # in the shared three-phase map (phase B/C voltage) stay hidden.
    assert "phase_b_voltage" not in data
    assert "phase_c_voltage" not in data
    # The gate is reported for support triage.
    assert client.modbus_diagnostics["dropped_mppt_points"] == ["mppt4_voltage", "mppt4_current"]


async def test_three_tracker_string_model_keeps_zero_mppt3():
    """The model gate works for the string families too, not only SH hybrids."""
    cls, inner = _mock_client_cls([])
    inner.read_input_registers = AsyncMock(side_effect=_zero_register_side_effect(9737))  # SG10RS

    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        data = await SungrowModbusClient("10.0.0.1", model="SG10RS").async_read_realtime()

    assert data["mppt3_voltage"]["value"] == 0.0
    assert data["mppt3_current"]["value"] == 0.0
    assert "phase_b_voltage" not in data
    assert "phase_c_voltage" not in data


async def test_two_tracker_model_reports_every_dropped_mppt_point():
    """Every MPPT point the model lacks is listed in modbus_diagnostics, for triage."""
    cls, inner = _mock_client_cls([])
    inner.read_input_registers = AsyncMock(side_effect=_zero_register_side_effect(3587))  # SH10RT

    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", model="SH10RT")
        await client.async_read_realtime()

    assert client.modbus_diagnostics["dropped_mppt_points"] == [
        "mppt3_voltage",
        "mppt3_current",
        "mppt4_voltage",
        "mppt4_current",
    ]


@pytest.mark.parametrize(
    ("configured_model", "device_type_code"),
    [
        ("SH10RT", 3587),  # Known two-tracker model.
        ("unknown-hybrid", 3624),  # Unknown model keeps conservative zero suppression.
        ("SH25T", 9732),  # Stale configured family must not override detected SG-RS.
    ],
)
async def test_zero_extra_mppts_stay_hidden_without_matching_model_capability(configured_model, device_type_code):
    """Only a known model matching the detected family can make zero MPPTs available."""
    cls, inner = _mock_client_cls([])

    def side_effect(address, count, device_id):
        result = MagicMock()
        result.isError.return_value = False
        result.registers = [0] * count
        if address == 4999 and count == 1:
            result.registers[0] = device_type_code
        return result

    inner.read_input_registers = AsyncMock(side_effect=side_effect)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        data = await SungrowModbusClient("10.0.0.1", model=configured_model).async_read_realtime()

    assert "mppt3_voltage" not in data
    assert "mppt3_current" not in data
    assert "mppt4_voltage" not in data
    assert "mppt4_current" not in data


# ---------------------------------------------------------------------------
# #223 diagnostic dump
# ---------------------------------------------------------------------------


def test_daily_yield_diagnostic_dump_lists_every_candidate_address_and_scale():
    """The dump enumerates every (candidate address, candidate scale) so a daytime
    re-capture can pick the right mapping without guessing (#223).
    """
    registers = [0] * DAILY_YIELD_DIAG_COUNT
    registers[5000 - DAILY_YIELD_DIAG_START] = 10  # address 5000
    registers[5002 - DAILY_YIELD_DIAG_START] = 640  # address 5002 (current mapping)
    registers[5003 - DAILY_YIELD_DIAG_START] = 6330  # address 5003
    dump = daily_yield_diagnostic_dump(registers, DAILY_YIELD_DIAG_START)
    assert dump["start"] == DAILY_YIELD_DIAG_START
    assert dump["raw"]["5002"] == 640
    assert dump["raw"]["5003"] == 6330
    # The current mapping is echoed for one-glance comparison with the live entity.
    assert dump["current_mapping"] == {"address": 5002, "raw": 640, "scale": 0.1, "unit": "kWh"}
    # ...and labelled as an annotation, because on SG-RS the sensor value is derived
    # from total_yield − baseline and so deliberately won't equal raw * scale (#400).
    assert dump["daily_yield_source"] == "derived_total_minus_baseline"
    # Every (address, scale) candidate the diagnostic tracks is present.
    candidate_pairs = {(c["address"], c["scale"]) for c in dump["candidates"]}
    for address in DAILY_YIELD_DIAG_CANDIDATE_ADDRESSES:
        for scale, _ in ((0.1, "kWh"), (0.01, "kWh"), (1.0, "Wh"), (10.0, "—")):
            assert (address, scale) in candidate_pairs


def test_total_yield_diagnostic_decodes_the_lifetime_total_under_every_candidate_scale():
    """One diagnostics download must answer the #400 scale question (#435).

    #400 asked whether SG-RS wire 5003 is x1 or x0.1 kWh, and it could not be settled from
    the report because the raw value, the daily register beside it and the app's own figure
    are all needed -- only the reporter can see the last one. So the lifetime total is
    decoded under every candidate scale here.
    """
    registers = [0] * DAILY_YIELD_DIAG_COUNT
    registers[5003 - DAILY_YIELD_DIAG_START] = 16064  # low word
    registers[5004 - DAILY_YIELD_DIAG_START] = 0  # high word

    dump = daily_yield_diagnostic_dump(registers, DAILY_YIELD_DIAG_START)

    total = dump["total"]
    assert total["address"] == 5003
    assert total["raw_words"] == [16064, 0]
    assert total["raw"] == 16064
    by_scale = {c["scale"]: c["value"] for c in total["candidates"]}
    assert by_scale[0.1] == 1606.4  # the reporter's expectation
    assert by_scale[1.0] == 16064.0  # the mapping currently in force


def test_total_yield_diagnostic_annotates_the_mapping_in_force():
    """The dump echoes the family's own total_yield mapping, so no cross-checking is needed."""
    registers = [0] * DAILY_YIELD_DIAG_COUNT
    registers[5003 - DAILY_YIELD_DIAG_START] = 6305
    registers[5004 - DAILY_YIELD_DIAG_START] = 0

    point = total_yield_point_for_family("sg_rs")
    assert point is not None
    dump = daily_yield_diagnostic_dump(registers, DAILY_YIELD_DIAG_START, total_point=point)

    assert dump["total"]["current_mapping"] == {"address": 5003, "scale": 1, "unit": "kWh", "value": 6305.0}
    # A family with no total_yield point in range simply omits the section.
    assert daily_yield_diagnostic_dump([], DAILY_YIELD_DIAG_START)["total"] == {}


# Codes deliberately defined more than once inside a single family map. ``decode_registers``
# keys its result by code and lets the last definition win, so a duplicate is only safe when
# it is declared here with the register that must win — otherwise the sensor value depends on
# map ordering, which is how a wrong scale reaches users (see #427).
DELIBERATE_DUPLICATE_CODES: dict[str, int] = {
    # Legacy low-block frequency (x0.1 Hz) backed by the preferred hybrid register (x0.01 Hz).
    "grid_frequency": 5241,
    # Same quantity, same scale, read from both the low block and the 13xxx block on hybrids.
    "total_active_power": 13033,
}


def test_register_maps_have_no_undeclared_duplicate_codes():
    """A code defined twice in one family must be declared and must resolve predictably (#427).

    The per-device merge is a plain dict assignment, so two points sharing a code fight over
    one entity and the loser's value is discarded silently. The cases in
    :data:`DELIBERATE_DUPLICATE_CODES` are intentional; anything else is a map bug.
    """
    for family, points in REGISTER_MAPS.items():
        by_code: dict[str, list[ModbusPoint]] = {}
        for point in points:
            by_code.setdefault(point.code, []).append(point)
        for code, rows in by_code.items():
            if len(rows) < 2:
                continue
            assert code in DELIBERATE_DUPLICATE_CODES, (
                f"{family}: {code} is defined {len(rows)} times; if that is deliberate, declare "
                f"which register wins in DELIBERATE_DUPLICATE_CODES"
            )
            # Last definition wins in decode_registers — assert that is the declared winner,
            # so reordering the map cannot silently flip a value to a different scale.
            assert rows[-1].address == DELIBERATE_DUPLICATE_CODES[code], (
                f"{family}: {code} resolves to address {rows[-1].address}, "
                f"not the declared winner {DELIBERATE_DUPLICATE_CODES[code]}"
            )


def test_grid_frequency_prefers_the_hybrid_register_and_falls_back():
    """The SH maps define grid_frequency twice at different scales; the hybrid one must win.

    5035 carries the legacy x0.1 Hz scale and 5241 the preferred x0.01 Hz scale. Getting this
    backwards is a 10x error on a live sensor that would be easy to miss, so the precedence is
    pinned here rather than left to map order (#427).
    """
    points = tuple(p for p in SH_RT_INPUT_POINTS if p.code == "grid_frequency")
    assert {p.address for p in points} == {5035, 5241}
    start = min(p.address for p in points)

    registers = [0] * (max(p.address + p.register_count for p in points) - start)
    registers[5035 - start] = 500  # legacy scale -> 50.0 Hz
    registers[5241 - start] = 5001  # preferred scale -> 50.01 Hz

    decoded = decode_registers(points, start, registers)
    assert decoded["grid_frequency"]["value"] == 50.01  # 5241 wins over the earlier 5035

    # A block that stops short of 5241 (or a firmware that omits it) must fall back to 5035
    # rather than reporting nothing.
    fallback = decode_registers(points, start, registers[: 5036 - start])
    assert fallback["grid_frequency"]["value"] == 50.0


def test_daily_yield_diagnostic_dump_surfaces_current_mapping_match():
    """When the current mapping matches the live value, the candidate list shows it (#223)."""
    registers = [0] * DAILY_YIELD_DIAG_COUNT
    registers[5002 - DAILY_YIELD_DIAG_START] = 640  # 640 * 0.1 = 64.0 kWh (current mapping)
    dump = daily_yield_diagnostic_dump(registers, DAILY_YIELD_DIAG_START)
    # The 0.1-scale candidate at address 5002 is exactly the value the live entity would show.
    matching = [c for c in dump["candidates"] if c["address"] == 5002 and c["scale"] == 0.1]
    assert matching and matching[0]["value"] == 64.0


def test_daily_yield_diagnostic_dump_handles_partial_block():
    """A truncated block is accepted: only the present addresses show up (#223)."""
    registers = [0, 0, 0]  # 4999..5001 only
    registers[5001 - DAILY_YIELD_DIAG_START] = 7
    dump = daily_yield_diagnostic_dump(registers, DAILY_YIELD_DIAG_START)
    assert dump["raw"]["5001"] == 7
    # No candidates past the block end.
    assert not any(c["address"] >= 5002 for c in dump["candidates"])


async def test_modbus_client_diagnostic_dump_reads_diag_window():
    """The Modbus client surfaces the diagnostic by reading the dedicated #223 window."""
    registers = [0] * DAILY_YIELD_DIAG_COUNT
    registers[5002 - DAILY_YIELD_DIAG_START] = 640
    cls, inner = _mock_client_cls(registers, connected=True)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1")
        diag = await client.async_read_daily_yield_diagnostic()
    # The window the diagnostic cares about was read.
    inner.read_input_registers.assert_awaited_once()
    assert inner.read_input_registers.await_args.args[0] == DAILY_YIELD_DIAG_START
    assert inner.read_input_registers.await_args.kwargs["count"] == DAILY_YIELD_DIAG_COUNT
    # The current-mapping entry ties the read back to the existing decode.
    assert diag["current_mapping"] == {"address": 5002, "raw": 640, "scale": 0.1, "unit": "kWh"}


async def test_modbus_client_diagnostic_dump_raises_on_read_error():
    """A Modbus read error surfaces as SungrowModbusError so the caller can keep the
    previous diagnostic instead of clearing evidence the user is collecting (#223).
    """
    cls, inner = _mock_client_cls([0] * DAILY_YIELD_DIAG_COUNT, is_error=True)
    with (
        patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls),
        pytest.raises(SungrowModbusError, match="failed"),
    ):
        await SungrowModbusClient("10.0.0.1").async_read_daily_yield_diagnostic()
    inner.close.assert_called_once()


# ---------------------------------------------------------------------------
# Absent grid meter must not publish plausible zeros (issue #387)
# ---------------------------------------------------------------------------


def _pt(value, unit=None):
    return {"value": value, "unit": unit, "source": "modbus"}


# The meter-relevant subset of the SH10RS payload attached to #387, where every block
# read cleanly (skipped_blocks == [], last_error is None) yet every meter-fed register
# answered 0 while the inverter's own registers were healthy.
_REPORTER_PAYLOAD = {
    "meter_active_power": _pt(0, "W"),
    "meter_phase_a_voltage": _pt(0.0, "V"),
    "meter_phase_b_voltage": _pt(0.0, "V"),
    "meter_phase_c_voltage": _pt(0.0, "V"),
    "meter_phase_a_current": _pt(0.0, "A"),
    "load_power": _pt(0, "W"),
    "export_power_raw": _pt(0, "W"),
    "daily_imported_energy": _pt(0.0, "kWh"),
    "total_imported_energy": _pt(0.0, "kWh"),
    "daily_exported_energy": _pt(0.0, "kWh"),
    "total_exported_energy": _pt(0.0, "kWh"),
    # Healthy inverter-internal points that must survive untouched.
    "total_active_power": _pt(411, "W"),
    "battery_power": _pt(411, "W"),
    "daily_pv_generation": _pt(31.3, "kWh"),
    "battery_level": _pt(80.6, "%"),
    "phase_a_voltage": _pt(239.6, "V"),
}


def test_absent_meter_suppresses_zero_grid_points():
    """With no meter fitted, zero-valued meter-derived points are dropped, not published.

    A permanent 0 kWh import/export is worse than no sensor: it silently tells the
    Energy dashboard the house never drew from or fed the grid.
    """
    out, meter_present = suppress_absent_meter_points(dict(_REPORTER_PAYLOAD))

    assert meter_present is False
    for code in ("load_power", "daily_imported_energy", "total_exported_energy", "meter_active_power"):
        assert code not in out


def test_absent_meter_keeps_healthy_inverter_points():
    """Suppression is scoped to meter-derived codes only."""
    out, _ = suppress_absent_meter_points(dict(_REPORTER_PAYLOAD))

    assert out["total_active_power"]["value"] == 411
    assert out["battery_power"]["value"] == 411
    assert out["daily_pv_generation"]["value"] == 31.3
    assert out["battery_level"]["value"] == 80.6
    assert out["phase_a_voltage"]["value"] == 239.6


def test_live_meter_keeps_genuine_zero_readings():
    """A fitted meter reading exactly zero is a real measurement and is kept.

    Balanced flow, or the start of a day before any import, must still report 0.
    """
    payload = {
        "meter_phase_a_voltage": _pt(240.1, "V"),
        "daily_exported_energy": _pt(0.0, "kWh"),
        "load_power": _pt(411, "W"),
    }

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is True
    assert out == payload


def test_missing_presence_registers_assume_meter_present():
    """A family that never exposes meter voltage is not mistaken for having no meter."""
    payload = {"daily_imported_energy": _pt(0.0, "kWh"), "total_imported_energy": _pt(16.3, "kWh")}

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is True
    assert out == payload


def test_absent_meter_still_keeps_non_zero_counters():
    """Only zeros are dropped, so working counters survive a missing presence register.

    Conservative on purpose: hiding real data would be a worse failure than surfacing
    a zero, so a firmware that counts import/export without exposing meter voltage
    keeps its counters.
    """
    payload = {
        "meter_phase_a_voltage": _pt(0.0, "V"),
        "total_imported_energy": _pt(16.3, "kWh"),
        "daily_imported_energy": _pt(0.0, "kWh"),
    }

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is False
    assert out["total_imported_energy"]["value"] == 16.3
    assert "daily_imported_energy" not in out


def test_meter_presence_tolerates_unparseable_values():
    """A non-numeric presence value is treated as "present" rather than crashing."""
    assert meter_appears_present({"meter_phase_a_voltage": _pt("n/a", "V")}) is True


def test_live_meter_power_signals_presence_despite_zero_voltage():
    """Non-zero meter power proves a meter is fitted even when 5740-5745 read 0 (#519).

    Some SH firmware populates the aggregate meter power registers over local Modbus
    but leaves the per-phase voltage/current registers at a plain 0 rather than the
    not-available sentinel. The DTSU666 reporting live power is unambiguous presence.
    """
    assert (
        meter_appears_present(
            {
                "meter_active_power": _pt(1301, "W"),
                "meter_phase_a_voltage": _pt(0.0, "V"),
                "meter_phase_b_voltage": _pt(0.0, "V"),
                "meter_phase_c_voltage": _pt(0.0, "V"),
            }
        )
        is True
    )


def test_zero_meter_power_alone_is_not_a_presence_signal():
    """A meter at exactly 0 W is indistinguishable from no meter, so power=0 proves nothing."""
    assert (
        meter_appears_present(
            {
                "meter_active_power": _pt(0, "W"),
                "meter_phase_a_voltage": _pt(0.0, "V"),
            }
        )
        is False
    )


def test_live_meter_via_power_drops_dead_phase_vi_but_keeps_counters():
    """#519: meter present via power, per-phase V/I read a plain 0.

    The meter is present (power and energy counters are kept), but the per-phase
    voltage/current registers that read a plain 0 are dropped — a live grid phase is
    never genuinely 0 V/0 A, so surfacing ``0 V`` would be a misleading reading rather
    than an honest ``unavailable``.
    """
    payload = {
        "meter_active_power": _pt(1301, "W"),
        "meter_phase_a_active_power": _pt(316, "W"),
        "meter_phase_a_voltage": _pt(0.0, "V"),
        "meter_phase_b_voltage": _pt(0.0, "V"),
        "meter_phase_c_voltage": _pt(0.0, "V"),
        "meter_phase_a_current": _pt(0.0, "A"),
        "meter_phase_b_current": _pt(0.0, "A"),
        "meter_phase_c_current": _pt(0.0, "A"),
        "total_imported_energy": _pt(16.3, "kWh"),
        "daily_imported_energy": _pt(0.0, "kWh"),
    }

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is True
    # Live aggregate power survives; so do the energy counters (a genuine 0 today kept).
    assert out["meter_active_power"]["value"] == 1301
    assert out["meter_phase_a_active_power"]["value"] == 316
    assert out["total_imported_energy"]["value"] == 16.3
    assert out["daily_imported_energy"]["value"] == 0.0
    # The dead per-phase voltage/current registers are dropped, not published as 0.
    for code in (
        "meter_phase_a_voltage",
        "meter_phase_b_voltage",
        "meter_phase_c_voltage",
        "meter_phase_a_current",
        "meter_phase_b_current",
        "meter_phase_c_current",
    ):
        assert code not in out


def test_live_meter_via_power_keeps_real_phase_voltage():
    """When the per-phase registers do carry live values, they are kept alongside power."""
    payload = {
        "meter_active_power": _pt(1301, "W"),
        "meter_phase_a_voltage": _pt(232.5, "V"),
        "meter_phase_a_current": _pt(1.36, "A"),
    }

    out, meter_present = suppress_absent_meter_points(dict(payload))

    assert meter_present is True
    assert out == payload


async def test_read_realtime_records_meter_presence_diagnostic():
    """``modbus_diagnostics["meter_present"]`` exposes the decision for triage."""
    client = SungrowModbusClient("10.0.0.9", model="sh_rt")
    with (
        patch.object(client, "_async_ensure_family", AsyncMock(return_value=None)),
        patch.object(client, "_read_input", AsyncMock(return_value=[0] * 120)),
    ):
        await client.async_read_realtime()

    # An all-zero read looks exactly like a hybrid with no meter fitted.
    assert client.modbus_diagnostics["meter_present"] is False
    assert client.modbus_diagnostics["external_ems"] is False


def test_external_ems_mode_detected_from_running_state():
    """Wire 12999 = 0x4000 means an iHomeManager owns metering (#519)."""
    assert is_external_ems_mode({"running_state_raw": _pt(0x4000, None)}) is True
    assert is_external_ems_mode({"running_state_raw": _pt(0x0000, None)}) is False
    assert is_external_ems_mode({}) is False
    assert is_external_ems_mode({"running_state_raw": _pt("n/a", None)}) is False


async def test_read_realtime_flags_external_ems_in_diagnostics(caplog):
    """Absent meter + External EMS logs the iHomeManager hint (#519)."""
    import logging

    client = SungrowModbusClient("10.0.0.9", model="sh_rt")
    decoded = {
        "meter_phase_a_voltage": {
            "code": "meter_phase_a_voltage",
            "value": 0.0,
            "unit": "V",
            "source": "modbus",
        },
        "running_state_raw": {
            "code": "running_state_raw",
            "value": 0x4000,
            "unit": None,
            "source": "modbus",
        },
    }
    with (
        patch.object(client, "_async_ensure_family", AsyncMock(return_value=None)),
        patch.object(client, "_read_input", AsyncMock(return_value=[0] * 120)),
        patch(
            "custom_components.sungrow.modbus.decode_registers",
            return_value=dict(decoded),
        ),
        caplog.at_level(logging.DEBUG, logger="custom_components.sungrow.modbus"),
    ):
        await client.async_read_realtime()

    assert client.modbus_diagnostics["meter_present"] is False
    assert client.modbus_diagnostics["external_ems"] is True
    assert "iHomeManager" in caplog.text


# ---------------------------------------------------------------------------
# Cross-family code parity (issue #382)
# ---------------------------------------------------------------------------


def test_every_sg_code_exists_in_the_sh_map():
    """No point code may exist on the SG map but be missing from the SH map.

    Regression guard for #382: when the SH hybrid map landed it named wire
    13001/13002 ``daily_pv_generation`` / ``total_pv_generation`` while the SG map
    called the equivalent registers ``daily_yield`` / ``total_yield``. Because
    ``decode_registers`` only emits keys present in the active map, every SH install
    silently stopped producing ``daily_yield``/``total_yield``, leaving the existing
    entities registered but permanently "unavailable".

    A shared code means a dashboard, automation or Energy-dashboard config keeps
    working when a user changes inverter family.
    """
    sg_codes = {p.code for p in SG_RS_INPUT_POINTS}
    sh_codes = {p.code for p in SH_RT_INPUT_POINTS}
    missing = sg_codes - sh_codes
    assert not missing, f"codes present on SG but missing from SH: {sorted(missing)}"


def test_canonical_yield_codes_present_in_every_family_map():
    """``daily_yield``/``total_yield`` back every register map.

    The derived-daily-yield override and the #223 raw-register diagnostic are both
    keyed on these codes, so a family that omits them silently disables that
    machinery as well as the entities.
    """
    for family, points in REGISTER_MAPS.items():
        codes = {p.code for p in points}
        assert "daily_yield" in codes, f"{family} map has no daily_yield point"
        assert "total_yield" in codes, f"{family} map has no total_yield point"


def test_sh_yield_points_read_the_pv_generation_registers():
    """The SH canonical yield codes decode wire 13001/13002 at 0.1 kWh resolution."""
    by_code = {p.code: p for p in SH_RT_INPUT_POINTS}
    assert by_code["daily_yield"].address == 13001
    assert by_code["daily_yield"].data_type == "u16"
    assert by_code["daily_yield"].scale == 0.1
    assert by_code["total_yield"].address == 13002
    assert by_code["total_yield"].data_type == "u32"
    assert by_code["total_yield"].scale == 0.1


def test_needs_derived_daily_yield_only_for_string_families():
    """Only the SG families need ``daily_yield`` derived from the lifetime total.

    SH hybrids reset wire 13001 at local midnight, so overriding it would
    under-report until the first midnight after install (#382).
    """
    assert needs_derived_daily_yield("sg_rs") is True
    assert needs_derived_daily_yield("sg_rt") is True
    assert needs_derived_daily_yield("sh_rt") is False
    assert needs_derived_daily_yield("sh_rs") is False
    # An undetected family keeps the historical behaviour.
    assert needs_derived_daily_yield(None) is True


def test_sh_map_decodes_canonical_yield_codes():
    """A live-shaped SH read surfaces daily_yield/total_yield, not *_pv_generation."""
    # Wire 13001 = 313 (31.3 kWh), 13002/13003 = 14920 (1492.0 kWh) low word first.
    registers = [0] * 6
    registers[13001 - 13000] = 313
    registers[13002 - 13000] = 14920 & 0xFFFF
    registers[13003 - 13000] = 14920 >> 16
    points = tuple(p for p in SH_RT_INPUT_POINTS if p.code in ("daily_yield", "total_yield"))

    out = decode_registers(points, 13000, registers)

    assert out["daily_yield"]["value"] == 31.3
    assert out["total_yield"]["value"] == 1492.0
    assert "daily_pv_generation" not in out
    assert "total_pv_generation" not in out


# ---------------------------------------------------------------------------
# Public probe reads (async_read_input / async_read_holding) — #488
# ---------------------------------------------------------------------------


async def test_async_read_input_returns_raw_words():
    """async_read_input returns the raw 16-bit words under the lock, no decoding."""
    cls, inner = _mock_client_cls([111, 222, 333])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        words = await client.async_read_input(4999, 3)
    assert words == [111, 222, 333]
    inner.read_input_registers.assert_awaited_once_with(4999, count=3, device_id=1)


async def test_async_read_input_unit_override_does_not_mutate_configured_unit():
    """A per-call unit override is passed through but the client's unit is unchanged."""
    cls, inner = _mock_client_cls([7])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        await client.async_read_input(13000, 1, unit=200)
    inner.read_input_registers.assert_awaited_once_with(13000, count=1, device_id=200)
    assert client.unit == 1  # the configured poll unit is untouched


async def test_async_read_holding_returns_raw_words():
    """async_read_holding reads FC3 registers and returns the raw words."""
    cls, inner = _mock_client_cls([42])
    inner.read_holding_registers = AsyncMock(return_value=inner.read_input_registers.return_value)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        words = await client.async_read_holding(13049, 1, unit=5)
    assert words == [42]
    inner.read_holding_registers.assert_awaited_once_with(13049, count=1, device_id=5)


async def test_async_read_input_serialises_against_a_held_lock():
    """A probe read waits on the client lock, so it can't collide with the poll."""
    import asyncio

    cls, inner = _mock_client_cls([1])
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        await client._lock.acquire()  # noqa: SLF001 - simulate an in-flight poll
        task = asyncio.ensure_future(client.async_read_input(4999, 1))
        await asyncio.sleep(0)  # let the task reach the lock
        assert not task.done()  # blocked while the "poll" holds the lock
        inner.read_input_registers.assert_not_awaited()
        client._lock.release()  # noqa: SLF001
        words = await task
    assert words == [1]


# ---------------------------------------------------------------------------
# Encrypted reply ceiling (#579 follow-up)
# ---------------------------------------------------------------------------


def _counting_client(encrypted: bool):
    """Stub client that records each (address, count) read and returns that many words."""
    inner = MagicMock()
    inner.connected = True
    inner.connect = AsyncMock(return_value=True)

    def _result(address, *, count, device_id):
        result = MagicMock()
        result.isError.return_value = False
        result.registers = list(range(count))
        return result

    reads: list[tuple[int, int]] = []

    def _read(address, *, count, device_id):
        reads.append((address, count))
        return _result(address, count=count, device_id=device_id)

    inner.read_input_registers = AsyncMock(side_effect=_read)
    inner.read_holding_registers = AsyncMock(side_effect=_read)
    inner.close = MagicMock()
    cls = MagicMock(return_value=inner)
    return cls, reads


@pytest.mark.parametrize("count", [123, 124, 125])
async def test_encrypted_read_splits_at_the_reply_ceiling(count):
    """A wide read on the AES transport is split so the reply fits its 1-byte length.

    The SG-D envelope encodes the reply length in one byte, so a read of 124 or more
    registers has no representable reply (frame would exceed 255 bytes). Plain Modbus
    allows 125, so the diagnostics probe exposes a range the encrypted transport cannot
    answer in one request.
    """
    cls, reads = _counting_client(encrypted=True)
    with patch("custom_components.sungrow.modbus.SungrowEncryptedTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1, encrypted=True)
        _skip_family_detect(client)
        words = await client.async_read_input(4999, count)

    assert len(words) == count, "the caller still gets a contiguous block"
    assert all(span <= MAX_ENCRYPTED_READ_COUNT for _, span in reads)
    # Addresses advance contiguously across the split.
    expected_start = 4999
    for start, span in reads:
        assert start == expected_start
        expected_start += span
    assert sum(span for _, span in reads) == count


async def test_plain_read_of_125_is_one_request():
    """A plain dongle keeps the single-request path: no splitting, no extra latency."""
    cls, reads = _counting_client(encrypted=False)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1, encrypted=False)
        _skip_family_detect(client)
        words = await client.async_read_input(4999, 125)

    assert len(words) == 125
    assert reads == [(4999, 125)]


# ---------------------------------------------------------------------------
# SBR / SBH battery pack read at its own slave id (#334)
# ---------------------------------------------------------------------------


async def test_read_sbr_battery_decodes_at_given_unit():
    """The SBR read decodes the 107xx block at the requested slave and names the points."""
    start, count = block_bounds(SBR_BATTERY_INPUT_POINTS)
    regs = [0] * count
    regs[10743 - start] = 1000  # SOC 0.1% -> 100.0 %
    regs[10740 - start] = 2010  # voltage 0.1 V -> 201.0 V
    regs[10741 - start] = 0xFFF6  # current s16 -1.0 A (-10 * 0.1)
    cls, inner = _mock_client_cls(regs)
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        data = await client.async_read_sbr_battery(200)

    # Read was addressed to the SBR slave, not the inverter unit.
    assert inner.read_input_registers.await_args.kwargs["device_id"] == 200
    assert data["sbr_battery_soc"]["value"] == 100.0
    assert data["sbr_battery_voltage"]["value"] == 201.0
    assert data["sbr_battery_current"]["value"] == -1.0
    assert data["sbr_battery_soc"]["source"] == "modbus"
    assert data["sbr_battery_soc"]["name"] == "Battery SOC"


async def test_read_sbr_battery_skips_unsupported_block():
    """An Illegal-Data-Address reply (dongle not proxying the slave) yields no points, not a crash."""
    cls, inner = _mock_client_cls([], is_error=True)
    inner.read_input_registers = AsyncMock(side_effect=SungrowModbusError("Illegal Data Address"))
    with patch("custom_components.sungrow.modbus.AsyncModbusTcpClient", cls):
        client = SungrowModbusClient("10.0.0.1", unit=1)
        _skip_family_detect(client)
        with patch("custom_components.sungrow.modbus._is_unsupported_address", return_value=True):
            data = await client.async_read_sbr_battery(200)
    assert data == {}
