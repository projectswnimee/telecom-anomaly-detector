import csv
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CSV = ROOT / "results" / "reference" / "fm_scan_20260606_023629.csv"
sys.path.insert(0, str(ROOT))

from fm_scanner import ScanConfig, calculate_statistics  # noqa: E402


class ReferenceScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REFERENCE_CSV.open(newline="", encoding="utf-8") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_reference_scan_has_complete_frequency_grid(self):
        frequencies = [float(row["frequency_mhz"]) for row in self.rows]
        self.assertEqual(len(frequencies), 101)
        self.assertAlmostEqual(frequencies[0], 88.0)
        self.assertAlmostEqual(frequencies[-1], 108.0)
        for left, right in zip(frequencies, frequencies[1:]):
            self.assertAlmostEqual(right - left, 0.2, places=6)

    def test_reference_scan_has_expected_detection_set(self):
        detected = {
            float(row["frequency_mhz"])
            for row in self.rows
            if row["is_station"].lower() == "true"
        }
        self.assertEqual(
            detected,
            {91.4, 91.8, 94.4, 98.4, 101.2, 101.4, 102.8, 107.8},
        )

    def test_reference_noise_floor_is_consistent(self):
        noise_floors = {float(row["noise_floor_db"]) for row in self.rows}
        self.assertEqual(noise_floors, {-36.59})

    def test_reference_scan_has_one_timestamp(self):
        timestamps = {row["timestamp"] for row in self.rows}
        self.assertEqual(len(timestamps), 1)


class AnalysisTests(unittest.TestCase):
    def test_detection_statistics_use_median_plus_sigma(self):
        stats = calculate_statistics([-40.0, -38.0, -36.0, -20.0], sigma=1.5)
        self.assertAlmostEqual(stats.noise_floor_db, -37.0)
        self.assertAlmostEqual(
            stats.threshold_db,
            stats.noise_floor_db + 1.5 * stats.standard_deviation_db,
        )

    def test_invalid_frequency_range_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "start frequency"):
            ScanConfig(start_mhz=108.0, end_mhz=88.0).validate()


if __name__ == "__main__":
    unittest.main()
