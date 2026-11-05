"""Safety and accounting tests for the offline French reference calibration."""
import hashlib
import importlib.util
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "research/high_quality_factors/french_reference_calibration.py"
spec = importlib.util.spec_from_file_location("french_reference_calibration", SCRIPT)
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)


class FrenchReferenceCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def fixture(self, name, header, rows):
        filename = name + ".zip"
        member = name + ".csv"
        path = self.directory / filename
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(member, "This file was created by using the 202609 CRSP database.\n"
                             + ",".join(header) + "\n" + rows + "\n\nCopyright 2026\n")
        return {"file": filename, "member": member, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "header": header, "url": "fixture"}

    def invoke(self, sources, protocol=calibration.PROTOCOL):
        argv = [str(SCRIPT), "--data-dir", str(self.directory), "--output-dir", str(self.directory / "out"),
                "--protocol-file", str(protocol)]
        with patch.object(calibration, "SOURCES", sources), patch.object(sys, "argv", argv):
            calibration.main()

    def test_protocol_tamper_fails_before_data_read_and_output(self):
        protocol = self.directory / "protocol.md"
        protocol.write_bytes(calibration.PROTOCOL.read_bytes() + b"\ntampered\n")
        with self.assertRaisesRegex(ValueError, "protocol SHA-256 mismatch"):
            self.invoke({}, protocol)
        self.assertFalse((self.directory / "out").exists())

    def test_each_input_tamper_fails_before_output(self):
        for key in ("mom", "calendar"):
            with self.subTest(source=key):
                mom = self.fixture("mom", ["", "Mom"], "20220103,-2.00\n")
                calendar = self.fixture("calendar", ["", "Mkt-RF", "SMB", "HML", "RF"],
                                        "20220103,0,0,0,0\n")
                sources = {"mom": mom, "calendar": calendar}
                with (self.directory / sources[key]["file"]).open("ab") as handle:
                    handle.write(b"tamper")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    self.invoke(sources)
                self.assertFalse((self.directory / "out").exists())

    def test_negative_and_missing_tokens_are_preserved(self):
        source = self.fixture("mom", ["", "Mom"],
                              "20220103,-99.99\n20220104,-999\n20220105,-2.00\n")
        values, _ = calibration.parse(source, self.directory)
        result = calibration.period("fixture", 2022, 2022, values, values)
        self.assertEqual(result["missing_values"], [{"date": "2022-01-03", "raw_token": "-99.99"},
                                                     {"date": "2022-01-04", "raw_token": "-999"}])
        self.assertEqual(result["valid_observations"], 1)
        self.assertEqual(result["sum_daily_percent_exact"], "-2.00")
        self.assertEqual(result["annualized_arithmetic_mean_percent"], "-504.00")
        self.assertFalse(result["complete_against_reference"])

    def test_duplicate_dates_are_rejected(self):
        source = self.fixture("mom", ["", "Mom"], "20220103,1\n20220103,2\n")
        with self.assertRaisesRegex(ValueError, "duplicate or out-of-order date"):
            calibration.parse(source, self.directory)


if __name__ == "__main__":
    unittest.main()
