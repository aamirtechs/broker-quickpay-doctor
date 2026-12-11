# Changelog

## 1.0.0 - 2026-12-01

Initial release.

* Reads a broker payment and quick-pay CSV export (load id, broker,
  invoice amount, invoice date, paid date, payment method,
  quick-pay flag, quick-pay fee, standard terms days).
* Flags quick-pay fees above a cap (`--fee-cap`, default 3 percent),
  loads where quick pay cost more than factoring would have
  (`--factor-rate`, default 3 percent), invoices paid after standard
  terms with no quick pay, duplicate payments for the same load,
  quick-pay fees charged on factored invoices, fees charged without
  quick pay, quick pay with no fee recorded, unpaid invoices past
  terms, paid-before-invoice dates, future dates, and bad data
  (malformed rows, invalid dates, amounts, fees, or terms, and
  missing brokers).
* Per-broker fee table (loads, invoiced, fees, average fee percent,
  loads above cap) and per-broker days-to-pay table (paid loads,
  average days to pay, late count).
* Decimal cents math for all amounts, so float errors never leak
  into a report.
* Text and `--json` output, `--check` CI gate (exit 1 on any error),
  `--strict` (also exit 1 on warnings), `--out` to write the report
  to a file, `--as-of` reference date, and file or stdin input.
* Clear exit 2 errors on stderr for missing files, empty input, and
  missing required columns.
* Zero dependencies, Python 3.10 or newer.

Judgment calls:

* A fee exactly at the cap passes; only a fee strictly above the
  cap is flagged. A fee exactly equal to the factoring cost passes
  the factoring comparison the same way.
* A fee above the cap gets only the fee-above-cap error, not also
  the quick-pay versus factoring warning, because the cap finding
  already covers it. The warning fires when the fee is within the
  cap but still costs more than factoring would have, which shows
  up when `--factor-rate` is set below `--fee-cap`.
* A factored invoice with a quick-pay fee gets the
  quickpay-fee-on-factored error even when the fee is also above
  the cap, because paying twice for fast money is a separate
  problem from the fee size.
* A row with any invalid required field is reported and skipped
  whole, so one bad row never crashes the run and never produces
  half-audited findings.
