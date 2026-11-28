"""
test_pii.py — Unit tests for billdecoder.pii.
No network calls required.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.pii import scrub_text, has_pii, assert_no_pii, scrub_answer


class TestScrubText:
    def test_none_passthrough(self):
        assert scrub_text(None) is None

    def test_clean_text_unchanged(self):
        assert scrub_text("Your bill is PKR 3,430.24.") == "Your bill is PKR 3,430.24."

    def test_cnic_redacted(self):
        result = scrub_text("CNIC: 12345-1234567-1")
        assert "[redacted]" in result
        assert "12345-1234567-1" not in result

    def test_cnic_no_dashes_redacted(self):
        result = scrub_text("1234512345671")
        assert "[redacted]" in result

    def test_long_digits_redacted(self):
        # 12-digit account number — no decimal
        result = scrub_text("Account: 123456789012")
        assert "[redacted]" in result

    def test_short_digits_kept(self):
        # 4-digit year, 3-digit unit count — should not be redacted
        result = scrub_text("In 2026 you used 151 units.")
        assert result == "In 2026 you used 151 units."

    def test_money_value_kept(self):
        # Money with decimal — should NOT be redacted
        result = scrub_text("Total: 3430.24")
        assert "3430.24" in result

    def test_email_redacted(self):
        result = scrub_text("Contact us at customer@ke.com.pk")
        assert "[redacted]" in result
        assert "customer@ke.com.pk" not in result

    def test_empty_string_returns_empty(self):
        assert scrub_text("") == ""

    def test_legitimate_amounts_untouched(self):
        """Verify that PKR values like 19964 (8 digits) are NOT redacted (< 10 digits)."""
        result = scrub_text("Amount Rs. 19,964 is due.")
        assert "19" in result  # the number should still be present after comma removal

    def test_9_digit_number_kept(self):
        """9-digit numbers are below the 10-digit threshold and should NOT be redacted."""
        result = scrub_text("Value 123456789 is fine.")
        assert "123456789" in result

    def test_10_digit_number_redacted(self):
        result = scrub_text("Ref: 1234567890")
        assert "[redacted]" in result


class TestHasPii:
    def test_clean_returns_false(self):
        assert not has_pii("Your bill for April 2026 is PKR 3,430.")

    def test_cnic_returns_true(self):
        assert has_pii("12345-1234567-1")

    def test_long_digits_returns_true(self):
        assert has_pii("Consumer No: 1234567890")

    def test_none_returns_false(self):
        assert not has_pii(None)

    def test_empty_returns_false(self):
        assert not has_pii("")


class TestAssertNoPii:
    def test_clean_tariff_passes(self):
        assert_no_pii({"tariff": "A1-R"})  # should not raise

    def test_none_tariff_passes(self):
        assert_no_pii({"tariff": None})  # should not raise

    def test_id_like_tariff_raises(self):
        with pytest.raises(ValueError, match="PII"):
            assert_no_pii({"tariff": "1234512345671"})


class TestScrubAnswer:
    def test_clean_answer_unchanged(self):
        answer = "Your bill totals PKR 3,430 due on 21 April 2026."
        scrubbed, modified = scrub_answer(answer)
        assert scrubbed == answer
        assert not modified

    def test_pii_in_answer_scrubbed(self):
        answer = "Consumer number 1234567890 owes PKR 3,430."
        scrubbed, modified = scrub_answer(answer)
        assert modified
        assert "1234567890" not in scrubbed
        assert "[redacted]" in scrubbed

    def test_none_answer(self):
        scrubbed, modified = scrub_answer(None)
        assert scrubbed is None
        assert not modified
