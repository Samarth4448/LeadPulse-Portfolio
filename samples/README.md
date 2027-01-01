# Record-level CSV reconciliation demo

Independent, AI-assisted demonstration using synthetic data only; no client data or financial-audit claim.

## Run

`python3 reconcile_csv.py --self-test`

Input CSVs must have exactly `record_id,amount` columns. IDs must be unique and nonblank. Amounts are finite monetary values with at most two decimal places. Amounts use decimal arithmetic, IDs retain leading zeroes, and input files are never changed. JSON output is written to stdout.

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

## Verification (2027-01-02)

Eight local unit tests passed: exact match, offsetting errors, missing/extra IDs, duplicate ID, blank ID, invalid amounts, schema mismatch, and reordered rows with leading-zero identifiers. A separate CLI smoke test found the expected discrepancies in the example above and returned exit code 1.

## Scope and limitations

The script handles one pair of same-currency, unique-ID CSV files of up to 100,000 data rows each. No fuzzy duplicate matching, currency conversion, one-to-many joins, live database access, Excel formula evaluation, security certification, or accounting advice. It emits JSON rather than a spreadsheet to avoid executing user-controlled spreadsheet cells. A real engagement requires agreed record keys, business rules, permitted data handling and a funded scope before work begins.
