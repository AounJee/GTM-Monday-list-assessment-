"""A thin client for the Supabase REST API.

The secret key goes in the apikey header. It bypasses row level security,
so it is used only here, in the pipeline, and never in browser code.
"""
from __future__ import annotations

import requests

from config import load_env, require

PAGE = 1000   # rows per read
BATCH = 500   # rows per write


class Database:
    def __init__(self) -> None:
        load_env()
        self.base = require("SUPABASE_URL").rstrip("/") + "/rest/v1"
        self.session = requests.Session()
        self.session.headers.update({
            "apikey": require("SUPABASE_SERVICE_KEY"),
            "Content-Type": "application/json",
            "User-Agent": "monday-list-pipeline",
        })

    def _check(self, response: requests.Response) -> requests.Response:
        if response.status_code >= 400:
            where = response.url.split("?")[0]
            raise RuntimeError(
                f"Supabase {response.request.method} {where} failed: "
                f"{response.status_code} {response.text[:300]}"
            )
        return response

    def select(self, table: str, params: dict) -> list[dict]:
        """Every row that matches the filters. Pass an `order` so paging is stable."""
        rows: list[dict] = []
        while True:
            page = self._check(self.session.get(
                f"{self.base}/{table}",
                params={**params, "limit": PAGE, "offset": len(rows)},
                timeout=60,
            )).json()
            rows += page
            if len(page) < PAGE:
                return rows

    def upsert(self, table: str, rows: list[dict], on_conflict: str, returning: bool = False) -> list[dict]:
        """Insert rows, or update the row that already has the same on_conflict key."""
        prefer = "resolution=merge-duplicates," + ("return=representation" if returning else "return=minimal")
        written: list[dict] = []
        for start in range(0, len(rows), BATCH):
            response = self._check(self.session.post(
                f"{self.base}/{table}",
                params={"on_conflict": on_conflict},
                json=rows[start:start + BATCH],
                headers={"Prefer": prefer},
                timeout=120,
            ))
            if returning:
                written += response.json()
        return written

    def update(self, table: str, filters: dict, values: dict) -> int:
        """Change the rows that match the filters. Returns how many changed."""
        response = self._check(self.session.patch(
            f"{self.base}/{table}",
            params={**filters, "select": "id"},
            json=values,
            headers={"Prefer": "return=representation"},
            timeout=60,
        ))
        return len(response.json())
