<!-- version: 2 -->
Read this electricity bill image and extract EVERYTHING non-identifying that a customer could ask about, as JSON matching the schema.

Include:
- usage_history: every month's usage shown in the chart/table (chronological; label months as YYYY-MM when the year can be inferred; null units if unreadable). Include the current month if shown as a bar.
- billing_history: billing and payment history rows (month, billed amount, pay date, payment).
- line_items: every line of the bill-calculation table with its printed label, units (if shown), rate (if shown) and amount. Use section="charges" / "taxes" / "balance" / "other" as appropriate. Label must be the printed text, transliterating Urdu to English where obvious.
- percent_split: the printed energy/charges vs taxes percentage split (on KE bills look for the printed split "Energy charges 83.39% / Taxes and duties 16.61%"). Extract numbers {energy_or_charges_pct: 83.39, taxes_pct: 16.61}; null if not shown.
- late_payment_lines: every late-payment surcharge line (e.g. "5% LPS", "10% LPS", "Amount after 24 Apr") with its label and amount.
- balance_lines: opening balance, payments/adjustments, previous dues, remaining dues, installments — with label and amount.
- message_board: any notices printed on the bill (no personal data); null if none.
- max_demand_kw: maximum demand indicator if printed; null otherwise.
- connected_load_kw: connected load if printed (different from sanctioned load); null otherwise.
- unreadable_or_covered: list of field names or areas you could not read clearly.

Rules:
- Values AS PRINTED; null if unreadable.
- Credits/deductions: NEGATIVE.
- NEVER include names, addresses, CNIC, account/reference/consumer/meter numbers or any identifier.
- Urdu text → short English paraphrase.
- Do not calculate anything — only extract printed values.

OUTPUT: JSON only, matching the schema.
