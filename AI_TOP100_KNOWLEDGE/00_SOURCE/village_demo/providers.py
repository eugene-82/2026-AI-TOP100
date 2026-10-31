from __future__ import annotations

import asyncio
import csv
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    village: Literal["교동마을", "갯마을"]
    item: str = Field(min_length=1, max_length=80)
    stock: float = Field(ge=0)
    demand: float = Field(ge=0)
    age: float = Field(ge=0)
    unit: Literal["kg"] = "kg"
    age_unit: Literal["day", "hour"]
    demand_kind: Literal["orders", "sales"]
    sales_period: str | None = None
    quality: str | None = None
    logistics: str | None = None


class Evidence(BaseModel):
    source: str
    retrieved_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    mock: bool
    records: list[Record] = Field(default_factory=list)
    interviews: list[dict[str, str]] = Field(default_factory=list)
    validation: Literal["unvalidated", "valid", "invalid"] = "unvalidated"
    errors: list[str] = Field(default_factory=list)


class Provider(Protocol):
    async def fetch(self, villages: list[str]) -> Evidence: ...


TARGETS = {
    "교동마을": ["조합장", "농가 담당자", "물류 담당자", "판매 담당자"],
    "갯마을": ["조합장", "어획 담당자", "냉장창고 담당자", "판매 담당자"],
}


class MockProvider:
    def __init__(self, demo_mode: bool | None = None):
        self.enabled = (
            demo_mode
            if demo_mode is not None
            else os.getenv("DEMO_MODE", "off").lower() in ("1", "true", "on")
        )

    async def fetch(self, villages):
        if not self.enabled or os.getenv("APP_ENV", "").lower() == "production":
            raise PermissionError("DEMO_MODE OFF: Mock 접근 차단")
        records = []
        for name, stock, demand, age in [
            ("A농가", 320, 150, 1),
            ("B농가", 180, 60, 4),
            ("C농가", 240, 120, 2),
        ]:
            records.append(
                Record(
                    village="교동마을",
                    item=name,
                    stock=stock,
                    demand=demand,
                    age=age,
                    age_unit="day",
                    demand_kind="orders",
                )
            )
        for name, stock, demand, age in [
            ("고등어", 120, 40, 24),
            ("오징어", 75, 55, 12),
            ("광어", 60, 15, 36),
        ]:
            records.append(
                Record(
                    village="갯마을",
                    item=name,
                    stock=stock,
                    demand=demand,
                    age=age,
                    age_unit="hour",
                    demand_kind="sales",
                )
            )
        interviews = [
            {
                "village": v,
                "person": p,
                "statement": "사전 정의 Mock 인터뷰: 재고 누적을 검토해 주세요. 품질 검사 및 운송 가능량은 제공되지 않았습니다.",
            }
            for v in villages
            for p in TARGETS[v]
        ]
        return Evidence(
            source="mock:scenario-v1",
            mock=True,
            records=[r for r in records if r.village in villages],
            interviews=interviews,
        )


class FileProvider:
    """JSON: {mock: bool, records: [...]}; CSV requires mock column on every row."""

    def __init__(self, path, demo_mode=False):
        self.path, self.demo_mode = Path(path), demo_mode

    async def fetch(self, villages):
        return await asyncio.to_thread(self._read, villages)

    def _read(self, villages):
        if self.path.stat().st_size > 1_000_000:
            raise ValueError("File exceeds 1MB limit")
        if self.path.suffix == ".json":
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if type(raw.get("mock")) is not bool:
                raise ValueError("mock provenance must be explicit")
            mock, rows = raw["mock"], raw["records"]
        elif self.path.suffix == ".csv":
            with self.path.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            flags = {r.pop("mock", None) for r in rows}
            if not flags or not flags <= {"true", "false"} or len(flags) != 1:
                raise ValueError("CSV mock provenance must be uniform and explicit")
            mock = flags == {"true"}
        else:
            raise ValueError("Only JSON/CSV supported")
        if mock and (
            not self.demo_mode or os.getenv("APP_ENV", "").lower() == "production"
        ):
            raise PermissionError("DEMO_MODE OFF: Mock 파일 차단")
        return Evidence(
            source="file:" + self.path.name,
            mock=mock,
            records=[
                Record.model_validate(r) for r in rows if r.get("village") in villages
            ],
        )


class ApiProvider:
    async def fetch(self, villages):
        raise NotImplementedError("실제 대회 API 규격 미확보")


def validate_records(e: Evidence, villages: list[str]) -> Evidence:
    e = e.model_copy(deep=True)
    keys = [(r.village, r.item) for r in e.records]
    if len(set(keys)) != len(keys):
        e.errors.append("중복 레코드")
    if set(villages) - {r.village for r in e.records}:
        e.errors.append("마을 데이터 누락")
    for r in e.records:
        if (
            r.village == "교동마을"
            and (r.age_unit != "day" or r.demand_kind != "orders")
        ) or (
            r.village == "갯마을" and (r.age_unit != "hour" or r.demand_kind != "sales")
        ):
            e.errors.append("잘못된 기간 단위 또는 수요 의미")
    e.validation = "invalid" if e.errors else "valid"
    return e
