
from __future__ import annotations

import psycopg  # noqa: F401

DDL = """
CREATE SCHEMA IF NOT EXISTS shipfast;
CREATE TABLE IF NOT EXISTS shipfast.shipments (
    shipment_id    text PRIMARY KEY,
    customer_phone text,
    carrier_code   text NOT NULL,
    origin_city    text NOT NULL,
    dest_city      text NOT NULL,
    created_at     timestamp NOT NULL,
    promised_date  date,
    weight_kg      numeric(10,3) NOT NULL,
    cost           numeric(14,2) NOT NULL,
    currency       char(3) NOT NULL,
    status         text NOT NULL,
    updated_at     timestamp NOT NULL
);
"""


UPSERT_SQL = """
INSERT INTO shipfast.shipments (
    shipment_id, customer_phone, carrier_code, origin_city, dest_city,
    created_at, promised_date, weight_kg, cost, currency, status, updated_at
) VALUES (
    %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s
)
ON CONFLICT (shipment_id) DO UPDATE SET
    customer_phone = EXCLUDED.customer_phone,
    carrier_code   = EXCLUDED.carrier_code,
    origin_city    = EXCLUDED.origin_city,
    dest_city      = EXCLUDED.dest_city,
    created_at     = EXCLUDED.created_at,
    promised_date  = EXCLUDED.promised_date,
    weight_kg      = EXCLUDED.weight_kg,
    cost           = EXCLUDED.cost,
    currency       = EXCLUDED.currency,
    status         = EXCLUDED.status,
    updated_at     = EXCLUDED.updated_at
WHERE EXCLUDED.updated_at > shipfast.shipments.updated_at;
"""


def _norm_val(val):
    if val is None:
        return None
    if hasattr(val, "to_pydatetime"):
        return val.to_pydatetime()
    try:
        if val != val:  # NaN / NaT
            return None
    except Exception:
        pass
    return val


def load_shipments(clean, dsn: str) -> None:
    rows = [
        (
            _norm_val(r["shipment_id"]),
            _norm_val(r["customer_phone"]),
            _norm_val(r["carrier_code"]),
            _norm_val(r["origin_city"]),
            _norm_val(r["dest_city"]),
            _norm_val(r["created_at"]),
            _norm_val(r["promised_date"]),
            _norm_val(r["weight_kg"]),
            _norm_val(r["cost"]),
            _norm_val(r["currency"]),
            _norm_val(r["status"]),
            _norm_val(r["updated_at"]),
        )
        for r in clean.to_dict(orient="records")
    ]

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(DDL)
            if rows:
                cur.executemany(UPSERT_SQL, rows)
        conn.commit()
