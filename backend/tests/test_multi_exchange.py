import unittest

from app.multi_exchange import _rows_to_klines, _normalize_orderbook_levels


class MultiExchangeNormalizationTests(unittest.TestCase):
    def test_bybit_descending_rows_normalize_ascending(self):
        rows = [
            ["2000", "11", "13", "10", "12", "6", "72"],
            ["1000", "10", "12", "9", "11", "5", "55"],
        ]
        result = _rows_to_klines(rows, "bybit")
        self.assertEqual([x["timestamp_ms"] for x in result], [1000, 2000])
        self.assertEqual(result[0]["close"], 11.0)

    def test_bitget_rows_normalize(self):
        rows = [["1000", "10", "12", "9", "11", "5", "55"]]
        result = _rows_to_klines(rows, "bitget")
        self.assertEqual(result[0]["volume"], 5.0)

    def test_okx_linear_contract_book_converts_using_ctval_and_ctmult(self):
        metrics, levels, warnings = _normalize_orderbook_levels(
            "okx",
            "BTCUSDT",
            [["60000", "10"]],
            [["60010", "20"]],
            1000,
            {
                "ctVal": "0.001",
                "ctMult": "2",
                "ctValCcy": "BTC",
                "ctType": "linear",
            },
        )
        self.assertEqual(levels["quantity_unit"], "base_asset")
        self.assertAlmostEqual(levels["bids"][0][1], 0.02)
        self.assertAlmostEqual(levels["asks"][0][1], 0.04)
        self.assertAlmostEqual(metrics["bid_depth_notional"], 1200.0)
        self.assertEqual(warnings, [])

    def test_okx_contract_book_without_multiplier_fails_closed(self):
        metrics, levels, warnings = _normalize_orderbook_levels(
            "okx",
            "BTCUSDT",
            [["60000", "10"]],
            [["60010", "20"]],
            1000,
            {
                "ctVal": "0.001",
                "ctMult": "",
                "ctValCcy": "BTC",
                "ctType": "linear",
            },
        )
        self.assertIsNone(metrics)
        self.assertEqual(levels["quantity_unit"], "contracts_unconverted")
        self.assertIn("orderbook_quantity_unit_unverified", warnings)

    def test_okx_rows_use_quote_volume(self):
        rows = [["1000", "10", "12", "9", "11", "500", "5", "55", "1"]]
        result = _rows_to_klines(rows, "okx")
        self.assertEqual(result[0]["volume"], 5.0)


if __name__ == "__main__":
    unittest.main()
