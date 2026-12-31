"""Unit tests for the datalogger signal strength read from collectorDetail."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from test_inverter_list_last_good import (
    CONTENT,
    MESSAGE,
    STATUS_CODE,
    SUCCESS,
    SoliscloudAPI,
    _api_mod,
    _config,
)

INVERTER_DETAIL = _api_mod.INVERTER_DETAIL
PLANT_DETAIL = _api_mod.PLANT_DETAIL
COLLECTOR_DETAIL = _api_mod.COLLECTOR_DETAIL
DATALOGGER_SIGNAL_STRENGTH = _api_mod.DATALOGGER_SIGNAL_STRENGTH


def _ok(data: dict | None) -> dict:
    return {SUCCESS: True, CONTENT: {"code": "0", "msg": "success", "data": data}, STATUS_CODE: 200, MESSAGE: ""}


def _inverter_detail(collector_id: str | None = "1234567890123456789") -> dict:
    data = {"sn": "SN1", "id": "id1", "stationId": "plant-1", "hmiVersionAll": "4b00", "pac": 1.0}
    if collector_id is not None:
        data["collectorId"] = collector_id
    return _ok(data)


class DataloggerSignalStrengthTest(unittest.IsolatedAsyncioTestCase):
    def _api(self, responses: dict) -> tuple[SoliscloudAPI, AsyncMock]:
        api = SoliscloudAPI(_config())
        api._is_online = True
        api._inverter_list = {"SN1": "id1"}
        post = AsyncMock(side_effect=lambda path, params, csrf=False: responses[path])
        api._post_data_json = post
        return api, post

    async def test_signal_strength_read_from_collector_detail(self) -> None:
        api, post = self._api(
            {
                INVERTER_DETAIL: _inverter_detail(),
                PLANT_DETAIL: _ok({"sno": "Test Station"}),
                COLLECTOR_DETAIL: _ok({"rssi": -67, "rssiLevel": 2}),
            }
        )
        with patch.object(_api_mod.asyncio, "sleep", AsyncMock()):
            data = await api.fetch_inverter_data("SN1")

        self.assertEqual(getattr(data, DATALOGGER_SIGNAL_STRENGTH), -67)
        post.assert_any_await(COLLECTOR_DETAIL, {"id": "1234567890123456789"})

    async def test_collector_detail_failure_keeps_inverter_data(self) -> None:
        failed = {
            SUCCESS: True,
            CONTENT: {"code": "B0115", "msg": "offline", "data": None},
            STATUS_CODE: 200,
            MESSAGE: "",
        }
        api, _ = self._api(
            {
                INVERTER_DETAIL: _inverter_detail(),
                PLANT_DETAIL: _ok({"sno": "Test Station"}),
                COLLECTOR_DETAIL: failed,
            }
        )
        with patch.object(_api_mod.asyncio, "sleep", AsyncMock()):
            data = await api.fetch_inverter_data("SN1")

        self.assertIsNotNone(data)
        self.assertFalse(hasattr(data, DATALOGGER_SIGNAL_STRENGTH))

    async def test_no_collector_id_skips_collector_detail(self) -> None:
        api, post = self._api(
            {
                INVERTER_DETAIL: _inverter_detail(collector_id=None),
                PLANT_DETAIL: _ok({"sno": "Test Station"}),
            }
        )
        with patch.object(_api_mod.asyncio, "sleep", AsyncMock()):
            data = await api.fetch_inverter_data("SN1")

        self.assertIsNotNone(data)
        self.assertNotIn(COLLECTOR_DETAIL, [call.args[0] for call in post.await_args_list])


if __name__ == "__main__":
    unittest.main()
