
from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    active = clean[clean["status"] != "cancelled"].copy() if not clean.empty else clean.copy()
    if not active.empty and not metrics.empty:
        merged = active.merge(
            metrics[["shipment_id", "delivered_at", "transit_hours", "on_time"]],
            on="shipment_id",
            how="left",
        )
    else:
        merged = active.copy()
        for col in ("delivered_at", "transit_hours", "on_time"):
            merged[col] = pd.Series(dtype="object")

    grouped: dict[str, list[dict]] = {}
    for rec in merged.to_dict(orient="records"):
        grouped.setdefault(rec["carrier_code"], []).append(rec)

    rows: list[dict] = []
    for carrier in sorted(carriers, key=lambda c: c["code"].strip().upper()):
        code = carrier["code"].strip().upper()
        name = carrier["name"]
        recs = grouped.get(code, [])

        shipments = len(recs)
        delivered_recs = [
            r for r in recs if r.get("delivered_at") is not None and not pd.isna(r.get("delivered_at"))
        ]
        delivered = len(delivered_recs)

        on_time_vals = [
            r["on_time"] for r in recs if r.get("on_time") is not None and not pd.isna(r.get("on_time"))
        ]
        if on_time_vals:
            on_time_rate = round(sum(1 for v in on_time_vals if bool(v)) / len(on_time_vals), 4)
        else:
            on_time_rate = None

        transit_vals = [
            float(r["transit_hours"])
            for r in delivered_recs
            if r.get("transit_hours") is not None and not pd.isna(r.get("transit_hours"))
        ]
        if transit_vals:
            avg_transit_hours = round(sum(transit_vals) / len(transit_vals), 2)
        else:
            avg_transit_hours = None

        revenue_total = 0.0
        for r in recs:
            created = r["created_at"]
            if isinstance(created, pd.Timestamp):
                created_day = created.date()
            else:
                created_day = created.date()
            rate = float(get_rate(created_day, r["currency"]))
            revenue_total += float(r["cost"]) / rate
        revenue_usd = round(revenue_total, 2) if recs else 0.0

        rows.append(
            {
                "carrier_code": code,
                "carrier_name": name,
                "shipments": shipments,
                "delivered": delivered,
                "on_time_rate": on_time_rate,
                "avg_transit_hours": avg_transit_hours,
                "revenue_usd": revenue_usd,
            }
        )

    out = pd.DataFrame(rows, columns=REPORT_COLUMNS)
    if not out.empty:
        out = out.sort_values("carrier_code", kind="mergesort").reset_index(drop=True)
    return out
