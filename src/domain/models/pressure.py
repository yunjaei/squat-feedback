"""데이터 약속서 6절: 센서가 보낸 압력 행렬 한 장의 자료형."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class PressureFrame:
    """수신 시각과 행 우선으로 펼친 Raw ADC 값을 담습니다."""

    time_ms: int
    rows: int
    columns: int
    values: tuple[int, ...]

    def __post_init__(self) -> None:
        if type(self.time_ms) is not int or self.time_ms < 0:
            raise ValueError("time_ms는 0 이상의 정수여야 합니다.")
        if type(self.rows) is not int or self.rows <= 0:
            raise ValueError("rows는 양의 정수여야 합니다.")
        if type(self.columns) is not int or self.columns <= 0:
            raise ValueError("columns는 양의 정수여야 합니다.")
        if not isinstance(self.values, tuple):
            raise ValueError("values는 정수 튜플이어야 합니다.")
        if len(self.values) != self.rows * self.columns:
            raise ValueError("values 길이는 rows와 columns의 곱과 같아야 합니다.")
        if any(type(value) is not int or value < 0 for value in self.values):
            raise ValueError("values에는 0 이상의 정수 ADC 값만 넣을 수 있습니다.")

    @classmethod
    def from_matrix(
        cls,
        time_ms: int,
        matrix: Sequence[Sequence[int]],
    ) -> PressureFrame:
        """수신 행렬을 행 우선 순서의 일차원 압력 프레임으로 바꿉니다."""
        rows = len(matrix)
        if rows == 0:
            raise ValueError("압력 행렬에 행이 없습니다.")

        columns = len(matrix[0])
        if columns == 0 or any(len(row) != columns for row in matrix):
            raise ValueError("압력 행렬의 열 수가 없거나 행마다 다릅니다.")

        values = tuple(value for row in matrix for value in row)
        return cls(time_ms=time_ms, rows=rows, columns=columns, values=values)

    def to_dict(self) -> dict[str, int | list[int]]:
        """JSON으로 저장할 데이터 약속서 6절 필드만 반환합니다."""
        return {
            "time_ms": self.time_ms,
            "rows": self.rows,
            "columns": self.columns,
            "values": list(self.values),
        }

    @classmethod
    def from_dict(cls, record: Mapping[str, object]) -> PressureFrame:
        """데이터 약속서 6절 레코드를 자료형으로 읽습니다."""
        expected_keys = {"time_ms", "rows", "columns", "values"}
        if set(record) != expected_keys:
            raise ValueError("압력 레코드는 time_ms, rows, columns, values만 가져야 합니다.")

        values = record["values"]
        if not isinstance(values, (list, tuple)):
            raise ValueError("values는 정수 배열이어야 합니다.")

        return cls(
            time_ms=_read_integer(record, "time_ms"),
            rows=_read_integer(record, "rows"),
            columns=_read_integer(record, "columns"),
            values=tuple(_read_integer_value(value) for value in values),
        )


def _read_integer(record: Mapping[str, object], field: str) -> int:
    value = record[field]
    if type(value) is not int:
        raise ValueError(f"{field}는 정수여야 합니다.")
    return value


def _read_integer_value(value: object) -> int:
    if type(value) is not int:
        raise ValueError("values에는 정수만 넣을 수 있습니다.")
    return value
