# Record-level CSV reconciliation demo

Independent, AI-assisted demonstration using synthetic data only; no client data or financial-audit claim.

## Run

`python3 reconcile_csv.py --self-test`

Input CSVs must have exactly `record_id,amount` columns. IDs must be unique and nonblank. Amounts are finite monetary values with at most two decimal places. Amounts use decimal arithmetic, IDs retain leading zeroes, and input files are never changed. JSON audit output is written to stdout. An explicit repair option writes a new CSV only, never overwriting existing files.

Example source:

```csv
record_id,amount
A,100
B,200
```

Example report:

```csv
record_id,amount
A,120
C,180
```

Save these as `source.csv` and `report.csv`, then run `python3 reconcile_csv.py source.csv report.csv`.

Both exports total 300.00, so a totals-only check would pass. The demo correctly returns FAIL: B is missing, C is extra, and A differs by 20.00. Exit code 1 indicates mismatched records, 2 invalid input, and 0 successful reconciliation.

## Repair and verify

In this example, the source is authoritative. Only after confirming that assumption, run:

```sh
python3 reconcile_csv.py source.csv report.csv --repair-out corrected.csv
python3 reconcile_csv.py source.csv corrected.csv
```

The repair adds missing B at 200.00, removes extra C at 180.00, and corrects A from 120.00 to 100.00. Both originals are preserved. The repair emits a JSON audit trail including before/after checks and the three individual changes. The independently reread corrected export returns PASS with zero missing IDs, extra IDs, or amount mismatches. See [corrected.csv](corrected.csv).

## Verification (2027-01-02)

All 12 local unit tests passed: the eight detection/validation tests, plus repair of all three discrepancies, idempotency, CSV round-trip, and formula-like ID rejection. CLI smoke tests verified the repaired export, refusal to overwrite an existing correction file, and no modification to either input.

## Scope and limitations

The script handles one pair of same-currency, unique-ID CSV files of up to 100,000 data rows each. No fuzzy duplicate matching, currency conversion, one-to-many joins, live database access, Excel formula evaluation, security certification, or accounting advice. By default it emits JSON. CSV repair is intentionally explicit and refuses formula-like IDs; import identifier columns as text when viewing CSVs in spreadsheets to preserve leading zeroes. A real engagement requires agreed record keys, business rules, permitted data handling and a funded scope before work begins.
