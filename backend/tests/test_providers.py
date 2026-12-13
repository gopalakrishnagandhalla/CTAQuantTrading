import unittest
from unittest.mock import AsyncMock, call, patch

from app.providers import ProviderError, _get_bybit_linear_instruments


class BybitInstrumentPaginationTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_all_cursor_pages(self):
        client = object()
        responses = [
            {"retCode": 0, "result": {"list": [{"symbol": "AAAUSDT"}], "nextPageCursor": "cursor-2"}},
            {"retCode": 0, "result": {"list": [{"symbol": "BBBUSDT"}], "nextPageCursor": ""}},
        ]
        with patch("app.providers._get_json", new=AsyncMock(side_effect=responses)) as get_json:
            rows = await _get_bybit_linear_instruments(client)
        self.assertEqual([row["symbol"] for row in rows], ["AAAUSDT", "BBBUSDT"])
        self.assertEqual(get_json.await_count, 2)
        self.assertEqual(get_json.await_args_list[0], call(
            client, "https://api.bybit.com/v5/market/instruments-info",
            {"category": "linear", "limit": "1000"},
        ))
        self.assertEqual(get_json.await_args_list[1], call(
            client, "https://api.bybit.com/v5/market/instruments-info",
            {"category": "linear", "limit": "1000", "cursor": "cursor-2"},
        ))

    async def test_rejects_repeated_cursor_instead_of_looping(self):
        client = object()
        response = {"retCode": 0, "result": {"list": [], "nextPageCursor": "same"}}
        with patch("app.providers._get_json", new=AsyncMock(return_value=response)):
            with self.assertRaises(ProviderError):
                await _get_bybit_linear_instruments(client)


if __name__ == "__main__":
    unittest.main()
