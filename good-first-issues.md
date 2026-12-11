# Good first issues

Seeded issues for new contributors. File each one on GitHub with the
`good first issue` and `help wanted` labels.

## 1. Add a per-load savings estimate to the report

Title: Show the dollars saved by taking factoring instead of quick pay

Description: The quickpay-costs-more-than-factoring warning names
the fee and the factoring cost, but the report never totals the
waste. Add a line after the totals showing the sum of
(quick-pay fee minus factoring cost) across all loads where quick
pay cost more than factoring, and a per-broker column for the same
total in the fee table. The existing findings and tables must not
change, only the new totals are added.

Difficulty: easy

Acceptance criteria:

* The sample with `--fee-cap 5 --factor-rate 2` shows a total
  savings figure that matches the 8 factoring warnings by hand.
* The fee table gains a savings column with the same per-broker
  totals.
* The JSON output carries the same totals.
* A sample with no factoring warnings shows 0.00, not a missing
  line.
* Tests cover the total and the per-broker column.
* The README documents the new line.

## 2. Accept a broker allowlist for the late-payment rule

Title: Add --on-time-brokers to skip the late-payment rule per broker

Description: Some brokers pay on 45 or 60 day terms as a matter of
policy, and their late payments are expected, not a problem. Add a
`--on-time-brokers` flag taking a comma-separated list of broker
names; loads from those brokers skip the late-payment-no-quickpay
rule and the unpaid-past-terms warning, but are still audited for
every other rule. Matching is case-insensitive and ignores
surrounding spaces.

Difficulty: easy

Acceptance criteria:

* `--on-time-brokers "Landstar"` removes the B-104 late-payment
  finding from the sample and leaves every other finding alone.
* A broker name with different casing still matches.
* The flag works with `--json` output too.
* Tests cover the skip, the case-insensitive match, and the
  unchanged other rules.
* The README documents the new flag.

## 3. Warn on duplicate load ids with different amounts

Title: Flag the same load id invoiced at two different amounts

Description: The duplicate-payment rule only fires when the same
load is paid twice. The same load id can also appear twice with
different invoice amounts, which usually means a re-billed load or
a data entry error, and it currently passes silently. Add a warning
when the same load id appears more than once with different invoice
amounts, naming the load and both amounts. Do not change the
duplicate-payment rule.

Difficulty: medium

Acceptance criteria:

* An export with the same load id at 2000.00 and 2100.00 produces
  a warning naming the load and both amounts.
* The same load id twice at the same amount produces no warning.
* The warning is a warning, not an error, so `--check` still
  passes and `--strict` fails.
* Tests cover the different-amount case and the same-amount case.
* The README documents the warning.

## 4. Add a --broker filter

Title: Add --broker to audit one broker at a time

Description: A carrier with many brokers wants to audit one broker
without splitting the export by hand. Add a `--broker` flag taking
a broker name; only rows for that broker (case-insensitive
substring match) are audited, and the per-broker tables show only
that broker. Bad rows for other brokers are skipped silently,
because they are outside the audit.

Difficulty: medium

Acceptance criteria:

* `--broker TQL` on the sample audits only the 6 TQL loads and
  reports only TQL findings.
* The fee table and days-to-pay table show only the matched
  broker.
* A broker name with different casing still matches.
* `--check` reflects only the filtered broker.
* Tests cover the filter, the case-insensitive match, and the
  tables.
* The README documents the new flag.
