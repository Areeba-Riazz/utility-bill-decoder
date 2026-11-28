"""Small, escaped HTML presentation helpers used by the Streamlit UI."""

from __future__ import annotations

from datetime import date, datetime
from html import escape


def _text(value: object) -> str:
    return escape(str(value), quote=True)


def metric_card(label: str, value: str, detail: str = "") -> str:
    detail_html = f'<div class="metric-detail">{_text(detail)}</div>' if detail else ""
    return (
        '<div class="metric-card">'
        f'<div class="metric-label">{_text(label)}</div>'
        f'<div class="metric-value" title="{_text(value)}">{_text(value)}</div>'
        f'{detail_html}</div>'
    )

def hero_card(label: str, value: str, detail: str = "") -> str:
    detail_html = f'<div class="hero-card-detail">{_text(detail)}</div>' if detail else ""
    return (
        '<div class="hero-card">'
        f'<div class="hero-card-label">{_text(label)}</div>'
        f'<div class="hero-card-value" title="{_text(value)}">{_text(value)}</div>'
        f'{detail_html}</div>'
    )

def status_pill(label: str, tone: str = "ok", icon: str = "") -> str:
    allowed_tones = {"ok", "warn", "error"}
    tone_class = tone if tone in allowed_tones else "ok"
    icon_html = f'<span aria-hidden="true">{_text(icon)}</span>' if icon else ""
    return f'<span class="status-pill status-{tone_class}">{icon_html}{_text(label)}</span>'

def kv_table(
    rows: list[tuple[str, str] | tuple[str, str, str]],
    total: tuple[str, str] | None = None,
) -> str:
    all_rows = [*rows, *([total] if total else [])]
    rendered_rows = []
    for row in all_rows:
        label, amount = row[0], row[1]
        tooltip = f' title="{_text(row[2])}"' if len(row) == 3 else ""
        rendered_rows.append(
            f'<tr><td{tooltip}>{_text(label)}</td><td class="numeric">{_text(amount)}</td></tr>'
        )
    body = "".join(rendered_rows)
    return f'<div class="table-scroll"><table class="kv-table"><tbody>{body}</tbody></table></div>'

def warning_row(message: str) -> str:
    return (
        '<div class="warning-row"><span class="warning-icon" aria-hidden="true">!</span>'
        f'<span class="long-copy">{_text(message)}</span></div>'
    )

def sample_chip(provider: str, label: str, selected: bool = False) -> str:
    selected_class = " sample-chip-selected" if selected else ""
    return (
        f'<div class="sample-chip{selected_class}"><strong>{_text(provider)}</strong>'
        f'<small title="{_text(label)}">{_text(label)}</small></div>'
    )

def step_card(number: int, title: str, description: str) -> str:
    return (
        '<div class="step-card">'
        f'<span class="step-number">{number:02d}</span>'
        f'<div class="step-copy"><strong>{_text(title)}</strong>'
        f'<small>{_text(description)}</small></div></div>'
    )


def format_money(value: float | int | None) -> str:
    """Format PKR with decimals only when a fractional amount is present."""
    if value is None:
        return "Not shown"
    amount = float(value)
    if amount.is_integer():
        return f"PKR {amount:,.0f}"
    return f"PKR {amount:,.2f}"


def format_bill_date(value: str | None) -> str:
    """Convert ISO dates/months to a compact, friendly display format."""
    if not value:
        return "Not shown"
    for pattern in ("%Y-%m-%d", "%Y-%m"):
        try:
            parsed = datetime.strptime(value, pattern)
            if pattern == "%Y-%m-%d":
                return f"{parsed.day} {parsed.strftime('%b %Y')}"
            return parsed.strftime("%b %Y")
        except ValueError:
            continue
    return value


def provider_name(provider: str | None) -> str:
    return {"KE": "K-Electric", "IESCO": "IESCO", "LESCO": "LESCO"}.get(provider or "", "Utility provider")


def charge_name(raw_key: str) -> str:
    labels = {
        "energy": "Energy charges",
        "fixed": "Fixed charges",
        "fpa": "Fuel price adjustment",
        "quarterly_adjustment": "Quarterly adjustment",
        "surcharge": "Surcharge",
        "meter_rent": "Meter rent",
        "subsidy": "Subsidy / credit",
        "other": "Other charges",
        "gst": "Sales tax (GST)",
        "electricity_duty": "Electricity duty",
        "income_tax": "Income tax",
        "municipal_tax": "Municipal tax",
        "other_tax": "Other tax",
    }
    return labels.get(raw_key, raw_key.replace("_", " ").capitalize())


def plain_issue_message(issue: object) -> str:
    """Translate validator details into a short consumer-facing review note."""
    field = getattr(issue, "field", "")
    message = getattr(issue, "message", "").lower()
    if "units_consumed" in field or "meter" in message or "reading" in message:
        return "The billed units may not match the meter readings. Compare both figures with your bill."
    if "total_charges" in field or "charges.amount" in message:
        return "The listed electricity charges may not add up to the printed total."
    if "total_taxes" in field or "taxes.amount" in message:
        return "The listed taxes may not add up to the printed total."
    if "payable" in field or "current_bill" in field:
        return "Some payable amounts may need a second look against the printed bill."
    return "One or more extracted details may need a quick check against the bill image."


def due_date_status(value: str | None) -> tuple[str, str, str]:
    """Return a visible status label, semantic tone, and icon for a due date."""
    if not value:
        return "Due date not shown", "warn", "!"
    try:
        due = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return "Check due date", "warn", "!"
    days = (due - date.today()).days
    if days < 0:
        return f"Overdue by {abs(days)} day{'s' if abs(days) != 1 else ''}", "error", "!"
    if days == 0:
        return "Due today", "warn", "!"
    return f"{days} day{'s' if days != 1 else ''} left", "ok", "✓"


def amount_due_card(
    amount: str,
    units: str,
    due_date: str,
    due_status: str,
    due_tone: str,
    due_icon: str,
    current_bill: str | None = None,
) -> str:
    current_html = (
        f'<span>Current bill: <strong>{_text(current_bill)}</strong></span>'
        if current_bill else ""
    )
    pill = status_pill(due_status, due_tone, due_icon)
    return (
        '<section class="amount-due-card">'
        '<div class="amount-due-label">Amount due by due date</div>'
        f'<div class="amount-due-value">{_text(amount)}</div>'
        '<div class="amount-due-meta">'
        f'<span>Due { _text(due_date) }</span>{pill}'
        f'<span>{_text(units)} billed</span>{current_html}'
        '</div></section>'
    )


def money_breakdown_bar(energy: float, taxes: float, other: float) -> str:
    """Create a labelled, accessible stacked bar for bill components."""
    values = [("Energy", max(0.0, energy), "#2b8a5a"), ("Taxes & duties", max(0.0, taxes), "#d6a33a"), ("Other", max(0.0, other), "#6386a1")]
    total = sum(value for _, value, _ in values)
    if total <= 0:
        return '<p class="muted-copy">A category breakdown is not available for this bill.</p>'
    segments = "".join(
        f'<span class="money-segment" style="width:{(value / total) * 100:.2f}%;background:{color}" title="{_text(label)}: {_text(format_money(value))}"></span>'
        for label, value, color in values if value > 0
    )
    legend = "".join(
        f'<div class="money-legend-item"><span class="money-dot" style="background:{color}"></span><span>{_text(label)}</span><strong>{_text(format_money(value))}</strong></div>'
        for label, value, color in values if value > 0
    )
    return f'<div class="money-bar" role="img" aria-label="Bill breakdown by category">{segments}</div><div class="money-legend">{legend}</div>'
