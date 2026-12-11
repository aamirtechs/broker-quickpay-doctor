# broker-quickpay-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/broker-quickpay-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/broker-quickpay-doctor/issues)

A zero-dependency Python CLI that audits a broker payment and
quick-pay CSV export, offline. It flags quick-pay fees above a cap,
loads where quick pay cost more than factoring would have, invoices
paid after standard terms with no quick pay, duplicate payments for
the same load, quick-pay fees charged on factored invoices, and bad
data, plus per-broker fee and days-to-pay tables. It doubles as a
CI gate with `--check`.

Quick pay is the broker's offer to pay in 1 or 2 days for a cut of
the load, typically 1.5 to 5 percent. TQL charges 5 percent for
1-day pay and J.B. Hunt 1.5 percent for 2-day pay. On a 2,000
dollar invoice, quick pay at 2 percent costs 40 dollars while
factoring at 3 percent costs 60 dollars, so the cheaper choice
flips load by load. Picking quick pay on every load without
checking the fee, or paying the fee on an invoice that was already
factored, is real money across a month. Factoring portals and TMS
tools show one invoice at a time inside paid accounts, so this
tool audits the whole payment export offline, before the next
settlement.

## Install

Requires Python 3.10 or newer. No dependencies beyond the standard library.

```bash
pip install broker-quickpay-doctor
```

Or run it straight from the source checkout:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv
```

It also runs as a module:

```bash
python3 -m broker_quickpay_doctor examples/sample.csv
```

## Input format

A CSV export with one row per load. The header must have `load_id`,
`broker`, and `invoice_amount`; the other columns are optional and
have defaults. Dates are ISO `YYYY-MM-DD`. Amounts are numbers or
numeric strings; a leading `$` and thousands commas are stripped.

| Column | Meaning | Default |
| --- | --- | --- |
| `load_id` | Load identifier, required | |
| `broker` | Broker name, required | |
| `invoice_amount` | Invoice amount, required, must be positive | |
| `invoice_date` | Date the load was invoiced | blank |
| `paid_date` | Date the load was paid; blank means unpaid | blank |
| `payment_method` | For example `quick pay`, `standard`, `factoring` | blank |
| `quick_pay` | `yes` or `no` (also `y`, `n`, `true`, `false`, `1`, `0`) | `no` |
| `quick_pay_fee` | Quick-pay fee charged on the load | 0.00 |
| `standard_terms_days` | Days the broker normally takes to pay | 30 |

```csv
load_id,broker,invoice_amount,invoice_date,paid_date,payment_method,quick_pay,quick_pay_fee,standard_terms_days
B-101,TQL,2000,2026-10-05,2026-10-06,quick pay,yes,100,30
B-104,Landstar,3000,2026-10-12,2026-11-15,standard,no,0,30
B-108,XPO,4000,2026-10-20,2026-10-22,factoring,yes,120,30
```

## Rules

Fee percent is the fee over the invoice amount, computed with
Decimal cents math. A fee exactly at the cap passes; only a fee
strictly above the cap is flagged. A fee exactly equal to the
factoring cost passes the factoring comparison the same way.

| Rule | Severity | When it fires |
| --- | --- | --- |
| `fee-above-cap` | error | Quick-pay fee percent is above `--fee-cap` (default 3) |
| `quickpay-costs-more-than-factoring` | warning | Fee is within the cap but above `--factor-rate` (default 3) of the invoice |
| `late-payment-no-quickpay` | error | Paid more than standard terms days after invoicing, with no quick pay |
| `duplicate-payment` | error | Second or later paid row for the same load id |
| `amount-mismatch` | warning | Same load id invoiced at more than one amount |
| `quickpay-fee-on-factored` | error | Quick-pay fee above 0 on a factored invoice |
| `fee-without-quickpay` | error | Quick-pay fee above 0 but the load is not marked quick pay |
| `quickpay-no-fee` | warning | Load is marked quick pay but no fee is recorded |
| `unpaid-past-terms` | warning | Still unpaid more than standard terms days after invoicing |
| `paid-before-invoice` | error | Paid date is before the invoice date |
| `future-invoice-date` | warning | Invoice date is after the reference date |
| `future-paid-date` | warning | Paid date is after the reference date |
| `unknown-quickpay-flag` | warning | Quick-pay flag is not a recognised yes or no value; treated as no |
| `malformed-row` | error | Row has the wrong number of fields; row skipped |
| `invalid-date` | error | Invoice or paid date is not a valid ISO date; row skipped |
| `invalid-amount` | error | Invoice amount is missing, unreadable, zero, or negative; row skipped |
| `invalid-fee` | error | Quick-pay fee is unreadable or negative; row skipped |
| `invalid-terms` | error | Standard terms days is not a whole number or is negative; row skipped |
| `missing-broker` | error | Broker is missing; row skipped |

A fee above the cap gets only the fee-above-cap error, not also
the quick-pay versus factoring warning, because the cap finding
already covers it. The warning fires when the fee is within the
cap but still costs more than factoring would have, which shows up
when `--factor-rate` is set below `--fee-cap`. A factored invoice
with a quick-pay fee gets the quickpay-fee-on-factored error even
when the fee is also above the cap, because paying twice for fast
money is a separate problem from the fee size. A row with any
invalid required field is reported and skipped whole, so one bad
row never crashes the run and never produces half-audited
findings.

Days to pay is the paid date minus the invoice date. Paid exactly
on the standard terms day is on time. The reference date defaults
to today and can be set with `--as-of`.

## Usage

Audit an export (reference date defaults to today):

```bash
python3 broker_quickpay_doctor.py examples/sample.csv
```

Pin the reference date so the report is reproducible:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18
```

Read from stdin (omit the argument, or pass `-`):

```bash
cat examples/sample.csv | python3 broker_quickpay_doctor.py - --as-of 2026-11-18
```

Gate a job on it (exit 1 if any error is found, else exit 0;
`--strict` also fails on warnings):

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --check
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --check --strict
```

Emit JSON instead of text:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --json
```

Write the report to a file instead of stdout:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --out report.txt
```

Compare against a different cap or factoring rate:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --fee-cap 2
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --fee-cap 5 --factor-rate 2
```

## Captured output: the sample audit

The sample file has 32 rows: 26 loads audited and 6 rows skipped
(1 malformed row and 5 rows with bad data). Total invoiced is
65,550.00 dollars and total quick-pay fees are 1,065.00 dollars.

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18
```

Captured output:

```
B-118 [error] invalid-date: invoice date '2026-13-01' is not a valid ISO date YYYY-MM-DD, so the row was skipped
B-119 [error] invalid-amount: invoice amount 'abc' is not a readable amount, so the row was skipped
B-120 [error] missing-broker: broker is missing, so the row was skipped
B-121 [warning] unknown-quickpay-flag: quick-pay flag 'maybe' is not a recognised yes or no value, so the load was treated as not quick pay
row 27 [error] malformed-row: row has 4 fields but the header has 9, so the row was skipped
B-127 [error] invalid-amount: invoice amount 0.00 must be positive, so the row was skipped
B-128 [error] invalid-fee: quick-pay fee -10.00 must not be negative, so the row was skipped
B-101 [error] fee-above-cap: quick-pay fee 100.00 is 5.00 percent of the 2000.00 invoice, above the 3 percent cap
B-104 [error] late-payment-no-quickpay: invoice was paid 34 days after invoicing, past the 30 day standard terms, with no quick pay
B-106 [error] fee-above-cap: quick-pay fee 88.00 is 4.00 percent of the 2200.00 invoice, above the 3 percent cap
B-101 [error] duplicate-payment: load B-101 was already paid once, so this second payment looks like a duplicate
B-108 [error] quickpay-fee-on-factored: quick-pay fee 120.00 was charged on a factored invoice, so the carrier paid twice for fast money
B-110 [error] fee-above-cap: quick-pay fee 48.00 is 4.00 percent of the 1200.00 invoice, above the 3 percent cap
B-113 [warning] unpaid-past-terms: invoice is still unpaid 48 days after invoicing, past the 30 day standard terms
B-114 [error] paid-before-invoice: paid date 2026-11-04 is before invoice date 2026-11-05
B-115 [warning] future-paid-date: paid date 2026-11-20 is after the reference date 2026-11-18
B-116 [warning] quickpay-no-fee: load is marked quick pay but no quick-pay fee is recorded
B-117 [error] fee-without-quickpay: quick-pay fee 25.00 was charged but the load is not marked quick pay
B-124 [error] fee-above-cap: quick-pay fee 300.00 is 5.00 percent of the 6000.00 invoice, above the 3 percent cap
B-132 [warning] future-invoice-date: invoice date 2026-11-20 is after the reference date 2026-11-18

Loads: 26, findings: 20, errors: 15, warnings: 5
Total invoiced: 65550.00, total quick-pay fees: 1065.00
duplicate-payment: 1
fee-above-cap: 4
fee-without-quickpay: 1
future-invoice-date: 1
future-paid-date: 1
invalid-amount: 2
invalid-date: 1
invalid-fee: 1
late-payment-no-quickpay: 1
malformed-row: 1
missing-broker: 1
paid-before-invoice: 1
quickpay-fee-on-factored: 1
quickpay-no-fee: 1
unknown-quickpay-flag: 1
unpaid-past-terms: 1

Per-broker fees:
broker           loads     invoiced         fees avg fee % above cap
C.H. Robinson        3      7100.00       200.00     2.82         1
Coyote               2      4300.00        88.00     2.05         1
Echo                 5     10700.00         0.00     0.00         0
J.B. Hunt            2      3500.00        52.00     1.49         0
Landstar             4      8800.00         0.00     0.00         0
TQL                  6     14900.00       305.00     2.05         1
XPO                  4     16250.00       420.00     2.58         1

Per-broker days to pay:
broker            paid avg days to pay  late
C.H. Robinson        3             1.3     0
Coyote               2             8.0     0
Echo                 2             1.5     0
J.B. Hunt            2             1.5     0
Landstar             3            21.7     1
TQL                  6             1.5     0
XPO                  4             9.0     0
```

Headline cases in the sample:

* B-101: 100.00 dollars on a 2,000.00 dollar invoice is 5.00
  percent, the TQL 1-day rate, and it was paid twice, so the load
  also carries a duplicate-payment error.
* B-124: 300.00 dollars on a 6,000.00 dollar invoice is 5.00
  percent, the largest single fee in the file.
* B-106: 88.00 dollars on a 2,200.00 dollar invoice is 4.00
  percent, above the 3 percent cap.
* B-110: 48.00 dollars on a 1,200.00 dollar invoice is 4.00
  percent, above the cap on a small load.
* B-108: 120.00 dollars charged on a factored XPO invoice, so the
  carrier paid for fast money twice.
* B-104: Landstar paid 34 days after invoicing, past the 30 day
  terms, with no quick pay.
* B-102: 75.00 dollars on a 2,500.00 dollar invoice is exactly
  3.00 percent, at the cap, and passes.
* B-123: 27.00 dollars on a 900.00 dollar invoice is exactly 3.00
  percent, at the cap, and passes.
* B-105: Landstar paid exactly 30 days after invoicing, on the
  terms day, and passes.
* B-113: still unpaid 48 days after invoicing, past the 30 day
  terms.
* B-116: marked quick pay with no fee recorded at all.

## Captured output: --check

The sample has 15 errors, so the gate fails:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --check
```

Captured output (exit code 1, report above plus this last line):

```
CHECK FAILED: 15 error(s) found
```

## Captured output: clean and warnings-only

`examples/clean.csv` has 5 loads and no findings. It passes at
the default reference date (verified 2026-12-01):

```bash
python3 broker_quickpay_doctor.py examples/clean.csv
```

Captured output (exit code 0):

```
Loads: 5, findings: 0, errors: 0, warnings: 0
Total invoiced: 11800.00, total quick-pay fees: 87.00

Per-broker fees:
broker           loads     invoiced         fees avg fee % above cap
Echo                 1      1500.00         0.00     0.00         0
J.B. Hunt            1      1800.00        27.00     1.50         0
Landstar             1      3000.00         0.00     0.00         0
TQL                  1      2000.00        60.00     3.00         0
XPO                  1      3500.00         0.00     0.00         0

Per-broker days to pay:
broker            paid avg days to pay  late
Echo                 1             9.0     0
J.B. Hunt            1             2.0     0
Landstar             1            30.0     0
TQL                  1             1.0     0
XPO                  1             3.0     0

All loads clean.
```

`examples/warnings-only.csv` has 4 loads and 3 warnings (one
unpaid-past-terms, one quickpay-no-fee, one unknown-quickpay-flag)
and no errors, so it passes `--check` and fails `--strict`:

```bash
python3 broker_quickpay_doctor.py examples/warnings-only.csv --as-of 2026-11-18 --check
python3 broker_quickpay_doctor.py examples/warnings-only.csv --as-of 2026-11-18 --check --strict
```

Captured output (first command exit code 0, last line only shown here):

```
CHECK PASSED: no errors found
```

Captured output (second command exit code 1, last line only shown here):

```
CHECK FAILED: 3 warning(s) found
```

## Captured output: flag variations

A tighter cap catches more fees. With `--fee-cap 2`, the 3.00
percent loads B-102 and B-123 join the 4 and 5 percent loads:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --fee-cap 2
```

Captured output (summary lines only):

```
Loads: 26, findings: 24, errors: 19, warnings: 5
fee-above-cap: 8
```

A higher cap with a lower factoring rate surfaces the comparison
warning. With `--fee-cap 5 --factor-rate 2`, no fee is above the
5 percent cap, but 8 loads cost more than factoring at 2 percent
would have:

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --fee-cap 5 --factor-rate 2
```

Captured output (summary lines only, plus two of the warnings):

```
B-111 [warning] quickpay-costs-more-than-factoring: quick-pay fee 125.00 is 2.50 percent of the 5000.00 invoice, more than factoring at 2 percent (100.00) would have cost
B-123 [warning] quickpay-costs-more-than-factoring: quick-pay fee 27.00 is 3.00 percent of the 900.00 invoice, more than factoring at 2 percent (18.00) would have cost

Loads: 26, findings: 24, errors: 11, warnings: 13
quickpay-costs-more-than-factoring: 8
```

B-111 is the clearest case: the 2.50 percent fee is inside a
5 percent cap, but factoring at 2 percent would have cost 100.00
dollars instead of 125.00 dollars.

## Captured output: --json

```bash
python3 broker_quickpay_doctor.py examples/sample.csv --as-of 2026-11-18 --json
```

Captured output (the head of the report; the fee table,
days-to-pay table, and findings list follow in the full output):

```json
{
  "reference_date": "2026-11-18",
  "loads": 26,
  "findings": 20,
  "errors": 15,
  "warnings": 5,
  "total_invoiced": "65550.00",
  "total_fees": "1065.00",
  "rule_counts": {
    "invalid-date": 1,
    "invalid-amount": 2,
    "missing-broker": 1,
    "unknown-quickpay-flag": 1,
    "malformed-row": 1,
    "invalid-fee": 1,
    "fee-above-cap": 4,
    "late-payment-no-quickpay": 1,
    "duplicate-payment": 1,
    "quickpay-fee-on-factored": 1,
    "unpaid-past-terms": 1,
    "paid-before-invoice": 1,
    "future-paid-date": 1,
    "quickpay-no-fee": 1,
    "fee-without-quickpay": 1,
    "future-invoice-date": 1
  },
  "fee_table": [
    {
      "broker": "C.H. Robinson",
      "loads": 3,
      "invoiced": "7100.00",
      "fees": "200.00",
      "avg_fee_percent": "2.82",
      "above_cap": 1
    },
    {
      "broker": "TQL",
      "loads": 6,
      "invoiced": "14900.00",
      "fees": "305.00",
      "avg_fee_percent": "2.05",
      "above_cap": 1
    },
    {
      "broker": "XPO",
      "loads": 4,
      "invoiced": "16250.00",
      "fees": "420.00",
      "avg_fee_percent": "2.58",
      "above_cap": 1
    }
  ],
  "days_table": [
    {
      "broker": "Landstar",
      "paid": 3,
      "avg_days_to_pay": 21.7,
      "late": 1
    },
    {
      "broker": "TQL",
      "paid": 6,
      "avg_days_to_pay": 1.5,
      "late": 0
    }
  ],
  "findings_list": [
    {
      "load": "B-118",
      "rule": "invalid-date",
      "severity": "error",
      "message": "invoice date '2026-13-01' is not a valid ISO date YYYY-MM-DD, so the row was skipped"
    },
    {
      "load": "B-119",
      "rule": "invalid-amount",
      "severity": "error",
      "message": "invoice amount 'abc' is not a readable amount, so the row was skipped"
    }
  ]
}
```

The fee table and days-to-pay table above show 3 and 2 brokers
each as an excerpt; the full output lists all 7 brokers in both
tables, and `findings_list` lists all 20 findings, starting with
the two parse findings shown here.

## Captured output: bad input

A missing file exits 2 with the error on stderr:

```bash
python3 broker_quickpay_doctor.py nope.csv
```

Captured output on stderr (exit code 2):

```
error: cannot read nope.csv: No such file or directory
```

## Options

| Flag | Meaning |
| --- | --- |
| `csv_file` | CSV file path, or `-` / omitted for stdin |
| `--as-of` | Reference date YYYY-MM-DD (default: today) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found; else exit 0 |
| `--strict` | With `--check`, also exit 1 on warnings |
| `--out` | Write the report to a file instead of stdout |
| `--fee-cap` | Quick-pay fee percent above which a load is flagged (default: 3) |
| `--factor-rate` | Factoring rate percent for the quick-pay versus factoring comparison (default: 3) |

Exit codes: 0 for a report (or a passed check), 1 for a failed
`--check`, 2 for bad input (missing file, empty input, missing
required column, or an invalid flag value). Bad input errors go to
stderr. In `--json` mode a failed `--check` still exits 1, but no
CHECK line is printed, so the stdout stays parseable JSON.

## Edge cases

* A fee exactly at the cap passes; only a fee strictly above the
  cap is flagged. A fee exactly equal to the factoring cost passes
  the factoring comparison the same way.
* Paid exactly on the standard terms day is on time; only a day
  later is late.
* Money is Decimal rounded to cents, so amounts like 0.10 and 0.20
  add up to exactly 0.30. A leading `$` and thousands commas are
  stripped from money fields.
* Dates must be exactly YYYY-MM-DD. `11/05/2026` and `2026-13-01`
  are rejected with the load id in the message, and the row is
  skipped.
* A load id with no paid date is treated as unpaid; an unpaid load
  past its terms is a warning, not an error.
* Duplicate payment means a second paid row for the same load id.
  An unpaid row followed by a paid row for the same load is not a
  duplicate.
* Payment method `factoring`, `factored`, and `factor` all count as
  factored, case-insensitive.
* A UTF-8 BOM header is handled, and header names are matched
  case-insensitively. Extra columns are ignored.
* Blank lines in the CSV are skipped. A row with the wrong number
  of fields is reported as malformed and skipped.
* With `--out`, nothing is printed to stdout; the report goes to
  the file.

## Tests

```bash
python3 -m pytest tests/ -q
python3 -m unittest discover -s tests -v
```

96 tests, all passing: money and date parsing, fee-cap
boundaries, the factoring comparison, late-payment boundaries,
custom terms, unpaid-past-terms, duplicate payments, factored
invoices, fee-without-quickpay, quickpay-no-fee, paid-before-
invoice and future-date rules, bad-data rows of every kind,
sample totals and both per-broker tables, the fee-cap and
factor-rate variations, clean and warnings-only fixtures, text
and JSON rendering, and CLI tests for text and JSON output,
`--check` pass and fail, `--strict`, `--out`, stdin, module run,
and exit code 2 for bad input and bad flag values.

## License

MIT. See [LICENSE](LICENSE).
