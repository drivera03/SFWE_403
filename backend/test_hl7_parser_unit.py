"""Pure parser tests: no API, database, secrets, or third-party packages required."""
from pathlib import Path
import unittest

from app.hl7_parser import parse_hl7_lite

SAMPLES = Path(__file__).resolve().parent / "samples" / "machine_results"


class HL7LiteParserTests(unittest.TestCase):
    def sample(self, name):
        return (SAMPLES / name).read_text(encoding="utf-8")

    def test_barcode_sample_fields_and_optional_columns(self):
        records = parse_hl7_lite(self.sample("barcode_results.txt"))
        self.assertEqual(len(records), 5)
        self.assertEqual(records[0].to_dict(), {
            "barcode": "SAMPLE-001", "test_name": "Glucose",
            "result_numeric": 95.5, "result_text": None, "units": "mg/dL",
            "status": "completed", "reference_range_text": None,
            "notes": "Synthetic normal result", "result_datetime": None,
        })
        self.assertEqual(records[1].result_text, "Negative")
        self.assertIsNone(records[1].result_numeric)
        self.assertIsNone(records[1].units)
        self.assertEqual(records[2].result_numeric, 0)
        self.assertEqual(records[2].units, "IU/L")
        self.assertIsNone(records[2].test_name)
        self.assertEqual(records[3].test_name, "Potassium")
        self.assertEqual(records[3].result_numeric, 4.2)
        self.assertEqual(records[4].result_text, "Positive")

    def test_hl7_sample_multiple_observations_and_orders(self):
        records = parse_hl7_lite(self.sample("hl7_results.txt"))
        self.assertEqual([r.barcode for r in records], ["SAMPLE-101", "SAMPLE-101", "SAMPLE-102"])
        self.assertEqual([r.result_numeric for r in records], [6.8, 14.5, None])
        self.assertEqual(records[0].reference_range_text, "4.5-11.0")
        self.assertEqual(records[0].units, "10^3/uL")
        self.assertEqual(records[0].test_name, "Complete Blood Count")
        self.assertEqual(records[2].test_name, "Culture")
        self.assertEqual(records[2].result_text, "Negative")
        self.assertTrue(all(r.status == "completed" for r in records))

    def test_key_value_sample_and_aliases(self):
        records = parse_hl7_lite(self.sample("key_value_results.txt"))
        self.assertEqual([r.barcode for r in records], ["SAMPLE-201", "SAMPLE-202", "SAMPLE-203"])
        self.assertEqual([r.result_numeric for r in records], [98.6, 0, 7.2])
        self.assertEqual([r.units for r in records], ["mg/dL", "IU/L", "pH"])

    def test_invalid_sample(self):
        self.assertEqual(parse_hl7_lite(self.sample("invalid_results.txt")), [])

    def test_empty_comments_and_unknown_lines(self):
        for content in ("", " \r\n\t", "# comment\n", "unrecognized\nMSH|header"):
            with self.subTest(content=content):
                self.assertEqual(parse_hl7_lite(content), [])

    def test_line_endings(self):
        lines = ["BARCODE|A|95", "BARCODE|B|Negative"]
        for ending in ("\n", "\r\n", "\r"):
            with self.subTest(ending=repr(ending)):
                self.assertEqual([r.barcode for r in parse_hl7_lite(ending.join(lines))], ["A", "B"])

    def test_whitespace_case_status_and_raw_line(self):
        record = parse_hl7_lite("  barcode| BC-1 | Glucose | 95 | mg/dL | COMPLETED | Note  ")[0]
        self.assertEqual(record.barcode, "BC-1")
        self.assertEqual(record.status, "completed")
        self.assertEqual(record.notes, "Note")
        self.assertEqual(record.raw_line, "barcode| BC-1 | Glucose | 95 | mg/dL | COMPLETED | Note")
        self.assertNotIn("raw_line", record.to_dict())

    def test_signed_and_exponent_pipe_numbers(self):
        for value, expected in (("-1.25", -1.25), ("+2", 2), ("1.2e3", 1200)):
            with self.subTest(value=value):
                self.assertEqual(parse_hl7_lite(f"BARCODE|A|{value}")[0].result_numeric, expected)

    def test_observation_without_order_is_ignored(self):
        self.assertEqual(parse_hl7_lite("OBX|1|NM|GLU||95|mg/dL"), [])

    def test_new_order_does_not_reuse_previous_barcode_or_name(self):
        content = "OBR|1||A|Glucose\nOBX|1|NM|GLU||95\nOBR|2|||Culture\nOBX|1|ST|CULTURE||Negative\nOBR|3||B|\nOBX|1|NM|K^Potassium||4.2"
        records = parse_hl7_lite(content)
        self.assertEqual([r.barcode for r in records], ["A", "B"])
        self.assertEqual(records[1].test_name, "Potassium")

    def test_new_message_clears_previous_order(self):
        content = "OBR|1||A|Glucose\nOBX|1|NM|GLU||95\nMSH|new-message\nOBX|1|NM|GLU||100"
        self.assertEqual([r.result_numeric for r in parse_hl7_lite(content)], [95])

    def test_hl7_status_flags(self):
        for flag, expected in (("F", "completed"), ("C", "completed"), ("P", "p")):
            with self.subTest(flag=flag):
                record = parse_hl7_lite(f"OBR|1||A|Glucose\nOBX|1|NM|GLU||95|mg/dL|70-100|N|||{flag}")[0]
                self.assertEqual(record.status, expected)

    def test_duplicate_records_are_preserved_for_later_processing(self):
        self.assertEqual(len(parse_hl7_lite("BARCODE|A|95\nBARCODE|A|95")), 2)

    def test_key_value_result_consumes_barcode(self):
        records = parse_hl7_lite("BARCODE: A\nRESULT: 95 mg/dL\nRESULT: 100 mg/dL")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].result_numeric, 95)


if __name__ == "__main__":
    unittest.main()
