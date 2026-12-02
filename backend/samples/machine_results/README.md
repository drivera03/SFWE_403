# Synthetic machine output samples

These examples contain fabricated sample IDs and results, with no real patient
information. They exercise this project's HL7-lite subset, not full HL7 conformance.

| File | Format | Expected parsed records |
| --- | --- | --- |
| `barcode_results.txt` | Pipe-delimited numeric/text results and optional fields | 5 |
| `hl7_results.txt` | OBR/OBX, multiple observations and orders | 3 |
| `key_value_results.txt` | BARCODE/SAMPLE/SAMPLE_ID and RESULT/VALUE pairs | 3 |
| `invalid_results.txt` | Unrecognized text, missing barcode, orphan results | 0 |

From the repository root, upload a valid example with a staff token:

```sh
curl -X POST http://localhost:8000/machine-results/ingest \
  -H "Authorization: Bearer $TOKEN" \
  -F 'file=@backend/samples/machine_results/barcode_results.txt'
```

The invalid sample should return HTTP 422 and create no staging row.

Run pure parser tests from `backend/` (standard library only):

```sh
python3 -m unittest test_hl7_parser_unit -v
```

Coverage includes optional fields, text/numeric values, status flags, reference
ranges, whitespace, LF/CRLF/CR line endings, empty/unrecognized input, duplicate
preservation, and isolation between orders/messages. Unknown lines are ignored.
Missing-result records may be returned by the permissive parser; ingestion
performs additional validation. Signed/exponent numeric tests apply to pipe
records; the legacy key-value format supports unsigned decimal numbers.
