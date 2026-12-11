"""Tests for broker-quickpay-doctor."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import broker_quickpay_doctor as doctor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLE = os.path.join(ROOT, "examples", "sample.csv")
CLEAN = os.path.join(ROOT, "examples", "clean.csv")
WARNINGS_ONLY = os.path.join(ROOT, "examples", "warnings-only.csv")
AS_OF = date(2026, 11, 18)
CAP = Decimal("3")
FACTOR = Decimal("3")

HEADER = ("load_id,broker,invoice_amount,invoice_date,paid_date,"
          "payment_method,quick_pay,quick_pay_fee,standard_terms_days\n")


def one_row(**overrides):
    row = {"load_id": "T-1", "broker": "TQL", "amount": "2000",
           "invoice_date": "2026-11-01", "paid_date": "2026-11-02",
           "method": "quick pay", "quick_pay": "yes", "fee": "40",
           "terms": "30"}
    row.update(overrides)
    return ",".join(row[key] for key in
                    ("load_id", "broker", "amount", "invoice_date",
                     "paid_date", "method", "quick_pay", "fee",
                     "terms")) + "\n"


def audit_text(text, as_of=AS_OF, cap=CAP, factor=FACTOR):
    loads, findings = doctor.parse_csv_text(text, as_of)
    findings.extend(doctor.audit(loads, as_of, cap, factor))
    return loads, findings


def rules(findings):
    return [item.rule for item in findings]


class TestParseHelpers(unittest.TestCase):
    def test_parse_iso_date_valid(self):
        self.assertEqual(doctor.parse_iso_date("2026-11-18"),
                         date(2026, 11, 18))

    def test_parse_iso_date_rejects_slashes(self):
        self.assertIsNone(doctor.parse_iso_date("11/18/2026"))

    def test_parse_iso_date_rejects_month_13(self):
        self.assertIsNone(doctor.parse_iso_date("2026-13-01"))

    def test_parse_iso_date_rejects_non_padded(self):
        self.assertIsNone(doctor.parse_iso_date("2026-1-5"))

    def test_parse_iso_date_blank(self):
        self.assertIsNone(doctor.parse_iso_date(""))
        self.assertIsNone(doctor.parse_iso_date("   "))

    def test_parse_money_plain(self):
        self.assertEqual(doctor.parse_money("2000"), Decimal("2000.00"))

    def test_parse_money_dollar_and_commas(self):
        self.assertEqual(doctor.parse_money("$2,000.00"),
                         Decimal("2000.00"))

    def test_parse_money_rounds_to_cents(self):
        self.assertEqual(doctor.parse_money("10.005"),
                         Decimal("10.01"))

    def test_parse_money_invalid(self):
        self.assertIsNone(doctor.parse_money("abc"))
        self.assertIsNone(doctor.parse_money(""))
        self.assertIsNone(doctor.parse_money(None))

    def test_parse_terms_valid(self):
        self.assertEqual(doctor.parse_terms("30"), 30)

    def test_parse_terms_invalid(self):
        self.assertIsNone(doctor.parse_terms("thirty"))
        self.assertIsNone(doctor.parse_terms(""))

    def test_parse_flag_values(self):
        for value in ("yes", "Y", "true", "1", "  yes "):
            self.assertTrue(doctor.parse_flag(value))
        for value in ("no", "N", "false", "0", ""):
            self.assertFalse(doctor.parse_flag(value))
        self.assertIsNone(doctor.parse_flag("maybe"))
        self.assertIsNone(doctor.parse_flag(None))

    def test_fee_percent(self):
        self.assertEqual(doctor.fee_percent(Decimal("2000"),
                                            Decimal("100")),
                         Decimal("5.00"))
        self.assertEqual(doctor.fee_percent(Decimal("3000"),
                                            Decimal("10")),
                         Decimal("0.33"))


class TestParseCsv(unittest.TestCase):
    def test_sample_loads_and_counts(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        self.assertEqual(len(loads), 26)
        self.assertEqual(len(findings), 7)
        self.assertEqual(
            sorted(rules(findings)),
            ["invalid-amount", "invalid-amount", "invalid-date",
             "invalid-fee", "malformed-row", "missing-broker",
             "unknown-quickpay-flag"])

    def test_empty_input_raises(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("", AS_OF)

    def test_missing_load_id_column_raises(self):
        text = "broker,invoice_amount\nTQL,2000\n"
        with self.assertRaises(ValueError):
            doctor.parse_csv_text(text, AS_OF)

    def test_missing_broker_column_raises(self):
        text = "load_id,invoice_amount\nT-1,2000\n"
        with self.assertRaises(ValueError):
            doctor.parse_csv_text(text, AS_OF)

    def test_missing_amount_column_raises(self):
        text = "load_id,broker\nT-1,TQL\n"
        with self.assertRaises(ValueError):
            doctor.parse_csv_text(text, AS_OF)

    def test_blank_lines_skipped(self):
        text = HEADER + "\n" + one_row() + "\n"
        loads, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(loads), 1)
        self.assertEqual(findings, [])

    def test_malformed_row_skipped(self):
        text = HEADER + "T-1,TQL,2000\n" + one_row()
        loads, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(loads), 1)
        self.assertEqual(rules(findings), ["malformed-row"])
        self.assertEqual(findings[0].severity, "error")

    def test_bad_amount_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(amount="abc"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-amount"])

    def test_zero_amount_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(amount="0"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-amount"])

    def test_negative_amount_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(amount="-5"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-amount"])

    def test_bad_invoice_date_row_skipped(self):
        loads, findings = audit_text(
            HEADER + one_row(invoice_date="2026-02-30"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-date"])

    def test_bad_paid_date_row_skipped(self):
        loads, findings = audit_text(
            HEADER + one_row(paid_date="not-a-date"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-date"])

    def test_bad_fee_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(fee="ten"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-fee"])

    def test_negative_fee_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(fee="-10"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-fee"])

    def test_bad_terms_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(terms="soon"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-terms"])

    def test_negative_terms_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(terms="-1"))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["invalid-terms"])

    def test_missing_broker_row_skipped(self):
        loads, findings = audit_text(HEADER + one_row(broker=""))
        self.assertEqual(loads, [])
        self.assertEqual(rules(findings), ["missing-broker"])

    def test_missing_load_id_uses_row_number(self):
        loads, findings = audit_text(HEADER + one_row(load_id=""))
        self.assertEqual(len(loads), 1)
        self.assertEqual(loads[0]["id"], "row 2")

    def test_unknown_flag_warns_and_treats_as_no(self):
        loads, findings = audit_text(
            HEADER + one_row(quick_pay="maybe", fee="0"))
        self.assertEqual(len(loads), 1)
        self.assertFalse(loads[0]["quick_pay"])
        self.assertEqual(rules(findings), ["unknown-quickpay-flag"])
        self.assertEqual(findings[0].severity, "warning")

    def test_missing_terms_defaults_to_30(self):
        loads, _ = doctor.parse_csv_text(
            HEADER + one_row(terms=""), AS_OF)
        self.assertEqual(loads[0]["terms"], 30)

    def test_missing_fee_defaults_to_zero(self):
        loads, _ = doctor.parse_csv_text(
            HEADER + one_row(fee=""), AS_OF)
        self.assertEqual(loads[0]["fee"], Decimal("0.00"))

    def test_missing_paid_date_means_unpaid(self):
        loads, _ = doctor.parse_csv_text(
            HEADER + one_row(paid_date=""), AS_OF)
        self.assertIsNone(loads[0]["paid_date"])

    def test_missing_file_raises(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv(os.path.join(ROOT, "nope.csv"), AS_OF)

    def test_case_insensitive_headers(self):
        text = ("Load_ID,BROKER,Invoice_Amount,Invoice_Date,Paid_Date,"
                "Payment_Method,Quick_Pay,Quick_Pay_Fee,"
                "Standard_Terms_Days\n"
                + one_row())
        loads, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(loads), 1)
        self.assertEqual(findings, [])

    def test_bom_header_handled(self):
        text = "\ufeff" + HEADER + one_row()
        loads, findings = doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(loads), 1)


class TestFeeCap(unittest.TestCase):
    def test_fee_above_cap_is_error(self):
        _, findings = audit_text(HEADER + one_row(fee="100"))
        self.assertEqual(rules(findings), ["fee-above-cap"])
        self.assertEqual(findings[0].severity, "error")
        self.assertIn("5.00 percent", findings[0].message)

    def test_fee_exactly_at_cap_passes(self):
        _, findings = audit_text(HEADER + one_row(fee="60"))
        self.assertEqual(findings, [])

    def test_fee_below_cap_passes(self):
        _, findings = audit_text(HEADER + one_row(fee="40"))
        self.assertEqual(findings, [])

    def test_fee_cap_flag_raises_cap(self):
        _, findings = audit_text(HEADER + one_row(fee="100"),
                                 cap=Decimal("5"),
                                 factor=Decimal("5"))
        self.assertEqual(findings, [])

    def test_fee_cap_flag_lowers_cap(self):
        _, findings = audit_text(HEADER + one_row(fee="50"),
                                 cap=Decimal("2"))
        self.assertEqual(rules(findings), ["fee-above-cap"])

    def test_fee_above_cap_suppresses_factoring_warning(self):
        _, findings = audit_text(HEADER + one_row(fee="100"),
                                 factor=Decimal("2"))
        self.assertEqual(rules(findings), ["fee-above-cap"])


class TestFactoringComparison(unittest.TestCase):
    def test_fee_above_factor_rate_warns_when_within_cap(self):
        _, findings = audit_text(HEADER + one_row(fee="50"),
                                 cap=Decimal("5"),
                                 factor=Decimal("2"))
        self.assertEqual(rules(findings),
                         ["quickpay-costs-more-than-factoring"])
        self.assertEqual(findings[0].severity, "warning")
        self.assertIn("40.00", findings[0].message)

    def test_fee_equal_to_factoring_cost_passes(self):
        _, findings = audit_text(HEADER + one_row(fee="40"),
                                 cap=Decimal("5"),
                                 factor=Decimal("2"))
        self.assertEqual(findings, [])

    def test_fee_below_factoring_cost_passes(self):
        _, findings = audit_text(HEADER + one_row(fee="30"),
                                 cap=Decimal("5"),
                                 factor=Decimal("2"))
        self.assertEqual(findings, [])

    def test_no_warning_when_not_quick_pay(self):
        _, findings = audit_text(
            HEADER + one_row(quick_pay="no", fee="0"),
            cap=Decimal("5"), factor=Decimal("2"))
        self.assertEqual(findings, [])


class TestLatePayment(unittest.TestCase):
    def test_late_payment_no_quickpay_is_error(self):
        _, findings = audit_text(HEADER + one_row(
            quick_pay="no", fee="0", paid_date="2026-12-05",
            invoice_date="2026-11-01"), as_of=date(2026, 12, 31))
        self.assertEqual(rules(findings), ["late-payment-no-quickpay"])
        self.assertEqual(findings[0].severity, "error")

    def test_exactly_terms_days_passes(self):
        _, findings = audit_text(HEADER + one_row(
            quick_pay="no", fee="0", paid_date="2026-12-01",
            invoice_date="2026-11-01"), as_of=date(2026, 12, 31))
        self.assertEqual(findings, [])

    def test_late_payment_with_quickpay_not_flagged(self):
        _, findings = audit_text(HEADER + one_row(
            paid_date="2026-12-05", invoice_date="2026-11-01"),
            as_of=date(2026, 12, 31))
        self.assertEqual(findings, [])

    def test_custom_terms_respected(self):
        _, findings = audit_text(HEADER + one_row(
            quick_pay="no", fee="0", paid_date="2026-11-20",
            invoice_date="2026-11-01", terms="15"),
            as_of=date(2026, 12, 31))
        self.assertEqual(rules(findings), ["late-payment-no-quickpay"])

    def test_unpaid_past_terms_warns(self):
        _, findings = audit_text(HEADER + one_row(
            quick_pay="no", fee="0", paid_date="",
            invoice_date="2026-10-01"))
        self.assertEqual(rules(findings), ["unpaid-past-terms"])
        self.assertEqual(findings[0].severity, "warning")

    def test_unpaid_within_terms_passes(self):
        _, findings = audit_text(HEADER + one_row(
            quick_pay="no", fee="0", paid_date="",
            invoice_date="2026-11-01"))
        self.assertEqual(findings, [])


class TestDuplicatesAndFactored(unittest.TestCase):
    def test_duplicate_payment_second_row_flagged(self):
        text = HEADER + one_row() + one_row(paid_date="2026-11-03")
        _, findings = audit_text(text)
        self.assertEqual(rules(findings), ["duplicate-payment"])
        self.assertEqual(findings[0].severity, "error")

    def test_same_load_unpaid_then_paid_is_not_duplicate(self):
        text = HEADER + one_row(paid_date="") + one_row()
        _, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_same_load_paid_twice_three_rows(self):
        text = (HEADER + one_row() + one_row(paid_date="2026-11-03")
                + one_row(paid_date="2026-11-04", load_id="T-1"))
        _, findings = audit_text(text)
        self.assertEqual(rules(findings),
                         ["duplicate-payment", "duplicate-payment"])

    def test_same_load_different_amounts_warns(self):
        text = (HEADER + one_row(amount="2000.00")
                + one_row(amount="2100.00", paid_date=""))
        _, findings = audit_text(text)
        self.assertEqual(rules(findings), ["amount-mismatch"])
        self.assertEqual(findings[0].severity, "warning")
        self.assertIn("2000.00", findings[0].message)
        self.assertIn("2100.00", findings[0].message)

    def test_same_load_same_amount_no_warning(self):
        text = (HEADER + one_row(amount="2000.00")
                + one_row(amount="2000", paid_date=""))
        _, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_factored_with_fee_is_error(self):
        _, findings = audit_text(HEADER + one_row(
            method="factoring", fee="40"))
        self.assertEqual(rules(findings), ["quickpay-fee-on-factored"])
        self.assertEqual(findings[0].severity, "error")

    def test_factored_spelling_variants(self):
        for method in ("factored", "Factor", "FACTORING"):
            _, findings = audit_text(HEADER + one_row(
                method=method, fee="10"))
            self.assertEqual(rules(findings),
                             ["quickpay-fee-on-factored"], method)

    def test_factored_without_fee_passes(self):
        _, findings = audit_text(HEADER + one_row(
            method="factoring", quick_pay="no", fee="0"))
        self.assertEqual(findings, [])

    def test_fee_without_quickpay_is_error(self):
        _, findings = audit_text(HEADER + one_row(
            quick_pay="no", fee="25"))
        self.assertEqual(rules(findings), ["fee-without-quickpay"])

    def test_quickpay_no_fee_warns(self):
        _, findings = audit_text(HEADER + one_row(fee="0"))
        self.assertEqual(rules(findings), ["quickpay-no-fee"])
        self.assertEqual(findings[0].severity, "warning")

    def test_quickpay_blank_fee_warns(self):
        _, findings = audit_text(HEADER + one_row(fee=""))
        self.assertEqual(rules(findings), ["quickpay-no-fee"])


class TestDateRules(unittest.TestCase):
    def test_paid_before_invoice_is_error(self):
        _, findings = audit_text(HEADER + one_row(
            invoice_date="2026-11-05", paid_date="2026-11-04"))
        self.assertEqual(rules(findings), ["paid-before-invoice"])

    def test_future_invoice_date_warns(self):
        _, findings = audit_text(HEADER + one_row(
            invoice_date="2026-11-20", paid_date=""))
        self.assertEqual(rules(findings), ["future-invoice-date"])

    def test_future_paid_date_warns(self):
        _, findings = audit_text(HEADER + one_row(
            paid_date="2026-11-20"))
        self.assertEqual(rules(findings), ["future-paid-date"])

    def test_dates_on_reference_date_pass(self):
        _, findings = audit_text(HEADER + one_row(
            invoice_date="2026-11-18", paid_date="2026-11-18",
            quick_pay="no", fee="0"))
        self.assertEqual(findings, [])


class TestSampleTotals(unittest.TestCase):
    def test_sample_totals(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        summary = doctor.summarize(loads, findings, AS_OF)
        self.assertEqual(summary["loads"], 26)
        self.assertEqual(summary["findings"], 20)
        self.assertEqual(summary["errors"], 15)
        self.assertEqual(summary["warnings"], 5)
        self.assertEqual(summary["total_invoiced"], Decimal("65550.00"))
        self.assertEqual(summary["total_fees"], Decimal("1065.00"))
        self.assertEqual(summary["rule_counts"]["fee-above-cap"], 4)
        self.assertEqual(summary["rule_counts"]["duplicate-payment"], 1)
        self.assertEqual(
            summary["rule_counts"]["late-payment-no-quickpay"], 1)
        self.assertEqual(
            summary["rule_counts"]["quickpay-fee-on-factored"], 1)
        self.assertEqual(summary["rule_counts"]["invalid-amount"], 2)

    def test_sample_fee_table(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        summary = doctor.summarize(loads, findings, AS_OF)
        by_broker = {row["broker"]: row
                     for row in summary["fee_table"]}
        self.assertEqual(by_broker["TQL"]["loads"], 6)
        self.assertEqual(by_broker["TQL"]["invoiced"],
                         Decimal("14900.00"))
        self.assertEqual(by_broker["TQL"]["fees"], Decimal("305.00"))
        self.assertEqual(by_broker["TQL"]["above_cap"], 1)
        self.assertEqual(by_broker["XPO"]["fees"], Decimal("420.00"))
        self.assertEqual(by_broker["Echo"]["fees"], Decimal("0.00"))

    def test_sample_days_table(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        summary = doctor.summarize(loads, findings, AS_OF)
        by_broker = {row["broker"]: row
                     for row in summary["days_table"]}
        self.assertEqual(by_broker["Landstar"]["paid"], 3)
        self.assertEqual(by_broker["Landstar"]["avg_days_to_pay"], 21.7)
        self.assertEqual(by_broker["Landstar"]["late"], 1)
        self.assertEqual(by_broker["TQL"]["avg_days_to_pay"], 1.5)
        self.assertEqual(by_broker["TQL"]["late"], 0)

    def test_sample_fee_cap_5_factor_2(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(
            loads, AS_OF, Decimal("5"), Decimal("2"))
        summary = doctor.summarize(loads, findings, AS_OF)
        self.assertEqual(summary["findings"], 24)
        self.assertEqual(summary["errors"], 11)
        self.assertEqual(summary["warnings"], 13)
        self.assertEqual(
            summary["rule_counts"]["quickpay-costs-more-than-factoring"],
            8)

    def test_sample_fee_cap_2(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(
            loads, AS_OF, Decimal("2"), Decimal("3"))
        summary = doctor.summarize(loads, findings, AS_OF)
        self.assertEqual(summary["findings"], 24)
        self.assertEqual(summary["errors"], 19)
        self.assertEqual(summary["rule_counts"]["fee-above-cap"], 8)


class TestCleanAndWarningsOnly(unittest.TestCase):
    def test_clean_has_no_findings(self):
        loads, findings = doctor.parse_csv(CLEAN, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        self.assertEqual(len(loads), 5)
        self.assertEqual(findings, [])
        summary = doctor.summarize(loads, findings, AS_OF)
        self.assertEqual(summary["total_invoiced"],
                         Decimal("11800.00"))
        self.assertEqual(summary["total_fees"], Decimal("87.00"))

    def test_warnings_only_has_three_warnings(self):
        loads, findings = doctor.parse_csv(WARNINGS_ONLY, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        self.assertEqual(len(loads), 4)
        self.assertEqual(len(findings), 3)
        self.assertEqual(
            sorted(rules(findings)),
            ["quickpay-no-fee", "unknown-quickpay-flag",
             "unpaid-past-terms"])
        self.assertTrue(all(item.severity == "warning"
                            for item in findings))


class TestRenderAndJson(unittest.TestCase):
    def test_render_text_contains_tables(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        summary = doctor.summarize(loads, findings, AS_OF)
        text = doctor.render_text(loads, findings, summary)
        self.assertIn("Loads: 26, findings: 20", text)
        self.assertIn("Total invoiced: 65550.00", text)
        self.assertIn("Per-broker fees:", text)
        self.assertIn("Per-broker days to pay:", text)
        self.assertIn("TQL", text)

    def test_render_text_clean_says_all_clean(self):
        loads, findings = doctor.parse_csv(CLEAN, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        summary = doctor.summarize(loads, findings, AS_OF)
        self.assertIn("All loads clean.",
                      doctor.render_text(loads, findings, summary))

    def test_render_json_round_trips(self):
        loads, findings = doctor.parse_csv(SAMPLE, AS_OF)
        findings = findings + doctor.audit(loads, AS_OF, CAP, FACTOR)
        summary = doctor.summarize(loads, findings, AS_OF)
        data = json.loads(doctor.render_json(loads, findings, summary))
        self.assertEqual(data["loads"], 26)
        self.assertEqual(data["findings"], 20)
        self.assertEqual(data["total_fees"], "1065.00")
        self.assertEqual(len(data["findings_list"]), 20)
        self.assertEqual(len(data["fee_table"]), 7)
        self.assertEqual(len(data["days_table"]), 7)
        self.assertEqual(data["fee_table"][0]["broker"],
                         "C.H. Robinson")

    def test_finding_as_dict(self):
        item = doctor.Finding("T-1", "fee-above-cap", "error", "msg")
        self.assertEqual(item.as_dict(),
                         {"load": "T-1", "rule": "fee-above-cap",
                          "severity": "error", "message": "msg"})
        self.assertEqual(str(item),
                         "T-1 [error] fee-above-cap: msg")


class TestCli(unittest.TestCase):
    def run_cli(self, argv, stdin_text=None):
        proc = subprocess.run(
            [sys.executable,
             os.path.join(ROOT, "broker_quickpay_doctor.py")] + argv,
            input=stdin_text, capture_output=True, text=True)
        return proc

    def test_cli_sample_text_exit_0(self):
        proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18"])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Loads: 26, findings: 20", proc.stdout)

    def test_cli_sample_check_exit_1(self):
        proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18",
                             "--check"])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("CHECK FAILED: 15 error(s) found", proc.stdout)

    def test_cli_clean_check_passes(self):
        proc = self.run_cli([CLEAN, "--check"])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("CHECK PASSED", proc.stdout)

    def test_cli_warnings_only_check_passes(self):
        proc = self.run_cli([WARNINGS_ONLY, "--as-of", "2026-11-18",
                             "--check"])
        self.assertEqual(proc.returncode, 0)

    def test_cli_warnings_only_strict_fails(self):
        proc = self.run_cli([WARNINGS_ONLY, "--as-of", "2026-11-18",
                             "--check", "--strict"])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("CHECK FAILED: 3 warning(s) found", proc.stdout)

    def test_cli_json_is_parseable(self):
        proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18", "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["loads"], 26)
        self.assertEqual(data["errors"], 15)

    def test_cli_json_check_exit_1_without_extra_output(self):
        proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18",
                             "--json", "--check"])
        self.assertEqual(proc.returncode, 1)
        json.loads(proc.stdout)

    def test_cli_stdin(self):
        with open(SAMPLE, encoding="utf-8") as handle:
            text = handle.read()
        proc = self.run_cli(["-", "--as-of", "2026-11-18"],
                            stdin_text=text)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Loads: 26, findings: 20", proc.stdout)

    def test_cli_no_arg_reads_stdin(self):
        with open(CLEAN, encoding="utf-8") as handle:
            text = handle.read()
        proc = self.run_cli(["--as-of", "2026-11-18"],
                            stdin_text=text)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("All loads clean.", proc.stdout)

    def test_cli_module_run(self):
        proc = subprocess.run(
            [sys.executable, "-m", "broker_quickpay_doctor",
             SAMPLE, "--as-of", "2026-11-18"],
            capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Loads: 26, findings: 20", proc.stdout)

    def test_cli_out_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "report.txt")
            proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18",
                                 "--out", out_path])
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, "")
            with open(out_path, encoding="utf-8") as handle:
                self.assertIn("Loads: 26, findings: 20",
                              handle.read())

    def test_cli_missing_file_exit_2(self):
        proc = self.run_cli([os.path.join(ROOT, "nope.csv")])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)

    def test_cli_bad_as_of_exit_2(self):
        proc = self.run_cli([SAMPLE, "--as-of", "18-11-2026"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)

    def test_cli_bad_fee_cap_exit_2(self):
        proc = self.run_cli([SAMPLE, "--fee-cap", "high"])
        self.assertEqual(proc.returncode, 2)

    def test_cli_negative_fee_cap_exit_2(self):
        proc = self.run_cli([SAMPLE, "--fee-cap", "-1"])
        self.assertEqual(proc.returncode, 2)

    def test_cli_empty_csv_exit_2(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("")
            path = handle.name
        try:
            proc = self.run_cli([path])
            self.assertEqual(proc.returncode, 2)
            self.assertIn("error:", proc.stderr)
        finally:
            os.unlink(path)

    def test_cli_fee_cap_variation(self):
        proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18",
                             "--fee-cap", "2"])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Loads: 26, findings: 24", proc.stdout)
        self.assertIn("fee-above-cap: 8", proc.stdout)

    def test_cli_factor_rate_variation(self):
        proc = self.run_cli([SAMPLE, "--as-of", "2026-11-18",
                             "--fee-cap", "5", "--factor-rate", "2"])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Loads: 26, findings: 24", proc.stdout)
        self.assertIn("quickpay-costs-more-than-factoring: 8",
                      proc.stdout)


if __name__ == "__main__":
    unittest.main()
