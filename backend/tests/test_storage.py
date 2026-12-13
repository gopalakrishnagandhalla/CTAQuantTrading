import tempfile
import unittest
from pathlib import Path

from app import storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        storage.DB_PATH = Path(self.tempdir.name) / "test.sqlite3"
        storage.initialize_storage()

    def tearDown(self):
        self.tempdir.cleanup()

    def test_snapshot_and_candles_are_persisted_idempotently(self):
        snap = {
            "exchange": "binance", "symbol": "BTCUSDT", "interval": "15m",
            "retrieved_at": "2026-12-13T00:00:00+00:00",
            "candles": [{
                "timestamp_ms": 1000, "open": 10, "high": 12, "low": 9,
                "close": 11, "volume": 5, "quote_volume": 55, "trades": 4,
            }],
        }
        first = storage.save_snapshot(snap)
        second = storage.save_snapshot(snap)
        self.assertEqual(first["candles_upserted"], 1)
        self.assertEqual(second["candles_upserted"], 1)
        rows = storage.get_candle_history("binance", "BTCUSDT", "15m", 10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["close"], 11)


if __name__ == "__main__":
    unittest.main()
