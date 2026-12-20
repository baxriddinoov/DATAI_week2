from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_datetime

EVENT_COLUMNS = ["event_id", "shipment_id", "type", "ts"]
REQUIRED_FIELDS = ("event_id", "shipment_id", "type", "ts")
METRIC_COLUMNS = ["shipment_id", "delivered_at", "transit_hours", "on_time"]


def _to_py_datetime(value):
    if value is None or pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    return value


def read_events(folder) -> tuple[pd.DataFrame, dict]: 
    folder_path = pathlib.Path(folder)
    files = sorted( (p for p in folder_path.iterdir() if p.is_file() and p.suffix == ".jsonl"), key=lambda p: p.name,)

    stats = {
        "files": len(files),
        "lines": 0,
        "bad_lines": 0,
        "duplicates": 0,
        "events": 0,
    }
    seen_ids: set[str] = set()
    rows: list[dict] = []

    for path in files:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                stats["lines"] += 1

                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    stats["bad_lines"] += 1
                    continue

                if not isinstance(obj, dict):
                    stats["bad_lines"] += 1
                    continue

                missing_or_empty = False
                for field in REQUIRED_FIELDS:
                    val = obj.get(field)
                    if val is None or not isinstance(val, str) or not val.strip():
                        missing_or_empty = True
                        break
                if missing_or_empty:
                    stats["bad_lines"] += 1
                    continue

                try:
                    ts = parse_datetime(obj["ts"])
                except ValueError:
                    stats["bad_lines"] += 1
                    continue
                if ts is None:
                    stats["bad_lines"] += 1
                    continue

                event_id = obj["event_id"].strip()
                if event_id in seen_ids:
                    stats["duplicates"] += 1
                    continue
                seen_ids.add(event_id)

                rows.append(
                    {
                        "event_id": event_id,
                        "shipment_id": obj["shipment_id"].strip(),
                        "type": obj["type"].strip(),
                        "ts": ts,
                    }
                )

    events = pd.DataFrame(rows, columns=EVENT_COLUMNS)
    if not events.empty:
        events = events.sort_values(["ts", "event_id"], kind="mergesort").reset_index(drop=True)
    stats["events"] = len(events)
    return events, stats


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame: 
    delivered_by_sid: dict[str, list] = {}
    if not events.empty:
        delivered_events = events[events["type"] == "delivered"]
        for rec in delivered_events.to_dict(orient="records"):
            ts = _to_py_datetime(rec["ts"])
            if ts is not None:
                delivered_by_sid.setdefault(rec["shipment_id"], []).append(ts)
        for ts_list in delivered_by_sid.values():
            ts_list.sort()

    rows: list[dict] = []
    for rec in clean.to_dict(orient="records"):
        sid = rec["shipment_id"]
        status = rec["status"]
        created_at = _to_py_datetime(rec["created_at"])
        promised_date = rec["promised_date"]
        if promised_date is not None and pd.isna(promised_date):
            promised_date = None
        if isinstance(promised_date, pd.Timestamp):
            promised_date = promised_date.date()

        delivered_at = None
        if status != "cancelled" and created_at is not None:
            for ts in delivered_by_sid.get(sid, ()):
                if ts >= created_at:
                    delivered_at = ts
                    break

        if delivered_at is not None and created_at is not None:
            transit_hours = round((delivered_at - created_at).total_seconds() / 3600.0, 2)
        else:
            transit_hours = None

        if delivered_at is not None and promised_date is not None:
            on_time = bool(delivered_at.date() <= promised_date)
        else:
            on_time = None

        rows.append(
            {
                "shipment_id": sid,
                "delivered_at": delivered_at,
                "transit_hours": transit_hours,
                "on_time": on_time,
            }
        )

    out = pd.DataFrame(rows, columns=METRIC_COLUMNS)
    if not out.empty:
        out = out.sort_values("shipment_id", kind="mergesort").reset_index(drop=True)
    return out
