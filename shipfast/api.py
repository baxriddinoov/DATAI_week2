
from __future__ import annotations

import datetime as dt
import time

import requests  # noqa: F401


class ApiError(Exception):

    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self._rates_cache: dict[dt.date, dict] = {}

    def get_json(self, path, params=None):
        url = f"{self.base_url}{path}"
        headers = {"X-API-Key": self.api_key}
        last_status = None
        last_message = ""

        for attempt in range(self.max_retries + 1):
            retry_after = None
            try:
                resp = requests.get(url, headers=headers, params=params, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_status = None
                last_message = str(exc)
            else:
                if resp.status_code == 200:
                    return resp.json()
                last_status = resp.status_code
                last_message = resp.text
                if resp.status_code not in _RETRYABLE_STATUSES:
                    raise ApiError(resp.status_code, last_message)
                ra = resp.headers.get("Retry-After")
                if ra is not None:
                    try:
                        retry_after = float(ra)
                    except ValueError:
                        retry_after = None

            if attempt < self.max_retries:
                delay = retry_after if retry_after is not None else self.backoff * (2 ** attempt)
                self.sleep(delay)

        raise ApiError(last_status, last_message)

    def get_rates(self, day: dt.date) -> dict:
        if day in self._rates_cache:
            return self._rates_cache[day]

        last_err = None
        for offset in range(8):  
            candidate = day - dt.timedelta(days=offset)
            if candidate in self._rates_cache:
                rates = self._rates_cache[candidate]
                self._rates_cache[day] = rates
                return rates
            try:
                data = self.get_json("/rates", params={"date": candidate.isoformat()})
            except ApiError as exc:
                if exc.status == 404:
                    last_err = exc
                    continue
                raise
            rates = data["rates"]
            self._rates_cache[candidate] = rates
            self._rates_cache[day] = rates
            return rates

        raise last_err if last_err is not None else ApiError(404, f"No rates found near {day.isoformat()}")

    def get_rate(self, day: dt.date, currency: str) -> float:
        code = currency.strip().upper()
        if code == "USD":
            return 1.0
        rates = self.get_rates(day)
        if code not in rates:
            raise ApiError(404, f"Currency {code!r} not in rates for {day.isoformat()}")
        return float(rates[code])

    def get_all_customers(self) -> list:
        
        customers: list = []
        page = 1
        while page is not None:
            data = self.get_json("/customers", params={"page": page})
            customers.extend(data.get("items", []))
            page = data.get("next_page")
        return customers
