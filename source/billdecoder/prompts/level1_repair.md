<!-- version: 1 -->
You previously extracted data from this bill. An automatic checker found possible problems:

<ISSUES>
{{ISSUES}}
</ISSUES>

Your previous JSON:
{{PREVIOUS_JSON}}

You are also given zoomed crops of parts of the same bill (labelled top, bottom, left, right).

TASK: Re-read the bill carefully, focusing on the fields involved in the issues listed above.
Return the full corrected JSON with ALL fields (not just the corrected ones).

RULES:
1. Change a value ONLY if you can see a different value actually printed on the bill. Do NOT adjust numbers to make totals add up; printed totals may legitimately differ.
2. Keep null where a value is covered, unreadable, or not printed.
3. All rules from the extraction prompt still apply (extract as printed, no PII, credits negative, etc.).
4. If you cannot see a better value for a flagged field, keep the original value unchanged.

OUTPUT: JSON only, all schema keys present.
