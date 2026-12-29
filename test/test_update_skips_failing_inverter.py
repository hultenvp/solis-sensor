"""Unit tests for the update cycle when one inverter returns no data."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock


def _stub(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    sys.modules[name] = mod
    return mod


def _load_service():
    """Load service.py with Home Assistant replaced by stubs."""
    solis_dir = Path(__file__).resolve().parents[1] / "custom_components" / "solis"
    pkg = types.ModuleType("solis")
    pkg.__path__ = [str(solis_dir)]
    pkg.__package__ = "solis"
    sys.modules.setdefault("solis", pkg)

    dt_stub = types.SimpleNamespace(
        utcnow=lambda: datetime.now(timezone.utc),
        utc_from_timestamp=lambda ts: datetime.fromtimestamp(ts, timezone.utc),
    )
    _stub("homeassistant")
    _stub("homeassistant.core", HomeAssistant=object)
    _stub("homeassistant.helpers")
    _stub("homeassistant.helpers.aiohttp_client", async_get_clientsession=MagicMock())
    _stub("homeassistant.helpers.event", async_track_point_in_utc_time=MagicMock())
    _stub("homeassistant.util", dt=dt_stub)
    _stub("solis.control_const", ALL_CONTROLS={}, CONTROL_TYPES={})

    def load(name: str, filename: str):
        if f"solis.{name}" in sys.modules:
            return sys.modules[f"solis.{name}"]
        spec = importlib.util.spec_from_file_location(f"solis.{name}", solis_dir / filename)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = "solis"
        sys.modules[f"solis.{name}"] = mod
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    load("soliscloud_const", "soliscloud_const.py")
    load("ginlong_base", "ginlong_base.py")
    load("soliscloud_api", "soliscloud_api.py")
    return load("service", "service.py")


_service_mod = _load_service()
InverterService = _service_mod.InverterService
SoliscloudConfig = sys.modules["solis.soliscloud_api"].SoliscloudConfig
GinlongData = sys.modules["solis.ginlong_base"].GinlongData
INVERTER_SERIAL = sys.modules["solis.soliscloud_const"].INVERTER_SERIAL

REFRESH_OK = 300
REFRESH_NOK = 60


class UpdateSkipsFailingInverterTest(unittest.IsolatedAsyncioTestCase):
    def _service(self, data_by_serial: dict[str, GinlongData]) -> InverterService:
        config = SoliscloudConfig("https://www.soliscloud.com:13333", "user", "keyid", b"secret", "plant-1", "")
        service = InverterService(config, MagicMock(), REFRESH_OK, REFRESH_NOK)
        api = service._api
        api._is_online = True
        api._inverter_list = {"SN-OLD": "id-old", "SN-NEW": "id-new"}

        async def fetch_inverter_data(serial: str, controls: bool = True) -> GinlongData | None:
            if not api.is_online or api.inverters is None or serial not in api.inverters:
                return None
            return data_by_serial.get(serial)

        api.fetch_inverter_data = fetch_inverter_data
        service.update_devices = AsyncMock()
        service.schedule_update = MagicMock()
        return service

    async def test_inverter_without_data_does_not_block_the_next_one(self) -> None:
        data = GinlongData({INVERTER_SERIAL: "SN-NEW"})
        service = self._service({"SN-NEW": data})

        await service.async_update()

        service.update_devices.assert_awaited_once_with(data)
        self.assertTrue(service._api.is_online)
        service.schedule_update.assert_called_once_with(timedelta(seconds=REFRESH_OK))

    async def test_session_is_reset_when_no_inverter_returns_data(self) -> None:
        service = self._service({})

        await service.async_update()

        service.update_devices.assert_not_awaited()
        self.assertFalse(service._api.is_online)
        service.schedule_update.assert_called_once_with(timedelta(seconds=REFRESH_NOK))


if __name__ == "__main__":
    unittest.main()
