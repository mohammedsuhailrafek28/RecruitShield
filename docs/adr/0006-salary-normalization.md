# ADR-0006 — Salary normalization

Status: accepted

Offers and references are normalized to monthly amounts within one currency. Supported periods: hour (40 h/week),
day (5 days/week), week, month, year — every conversion assumption is reported. Indian notation (LPA, lakh, crore,
1,50,000) and k/M suffixes are parsed. References are excluded when role, location, employment type or experience
band are not comparable, with a reason. No exchange rates are bundled: cross-currency comparison requires
caller-supplied rates. No public salary dataset is bundled: references must carry their source.

A salary outside the comparable range is never a fraud indicator by itself.
