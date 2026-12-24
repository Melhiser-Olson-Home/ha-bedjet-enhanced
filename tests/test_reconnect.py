"""Tests for recovering from dropped Bluetooth connections."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from bleak.exc import BleakError
import pytest

from custom_components.bedjet.pybedjet import BedJet

from . import service_info


@pytest.fixture
async def device() -> BedJet:
    """Return a BedJet with an active connection."""
    device = BedJet(service_info().device)
    device._client = MagicMock(is_connected=True)
    return device


async def test_reconnects_on_unexpected_disconnect(device: BedJet) -> None:
    """Test a dropped connection is re-established right away."""
    with patch.object(device, "_ensure_connected", AsyncMock()) as connect:
        device._disconnected(device._client)
        assert device._client is None
        await device._reconnect_task
    connect.assert_awaited_once()


async def test_failed_reconnect_is_handled(device: BedJet) -> None:
    """Test a failed reconnect is left for the next update to retry."""
    with patch.object(device, "_ensure_connected", side_effect=BleakError("failed")):
        device._disconnected(device._client)
        await device._reconnect_task


async def test_no_reconnect_on_expected_disconnect(device: BedJet) -> None:
    """Test disconnecting on purpose doesn't trigger a reconnect."""
    device._expected_disconnect = True
    device._disconnected(device._client)
    assert device._reconnect_task is None


async def test_stale_client_keeps_active_connection(device: BedJet) -> None:
    """Test a late callback from an old client leaves the active one alone."""
    client = device._client
    device._disconnected(MagicMock())
    assert device._client is client
    assert device._reconnect_task is None


async def test_disconnect_cancels_pending_reconnect(device: BedJet) -> None:
    """Test unloading during a reconnect doesn't leave a connection behind."""
    with patch.object(device, "_ensure_connected", AsyncMock()) as connect:
        device._disconnected(device._client)
        task = device._reconnect_task
        await device.disconnect()
        await asyncio.gather(task, return_exceptions=True)
    assert task.cancelled()
    connect.assert_not_awaited()


@pytest.mark.parametrize(
    "method", ["_read_device_firmware", "_read_biorhythm_names", "_read_memory_names"]
)
async def test_reads_stop_when_disconnected(device: BedJet, method: str) -> None:
    """Test reads return instead of blocking the event loop."""
    device._client = None
    await getattr(device, method)()
