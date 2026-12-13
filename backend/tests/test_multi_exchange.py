import unittest

from app.multi_exchange import _rows_to_klines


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

    def test_okx_rows_use_quote_volume(self):
        rows = [["1000", "10", "12", "9", "11", "500", "5", "55", "1"]]
        result = _rows_to_klines(rows, "okx")
        self.assertEqual(result[0]["volume"], 5.0)


if __name__ == "__main__":
    unittest.main()
