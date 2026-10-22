"""SnowForce3 1D 로그를 간격에 맞춰 재생하며 D37 JSON을 새로 기록한다."""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path
from typing import Any


LIFT_RATIO = 0.50
REARM_RATIO = 0.80
DEFAULT_BASELINE_MS = 2_000


def read_metadata(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("[") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def load_source_frames(csv_path: Path) -> tuple[int, int, list[tuple[int, list[int]]], int]:
    metadata_path = csv_path.parent / "metadata.txt"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"metadata.txt가 없습니다: {metadata_path}")
    metadata = read_metadata(metadata_path)
    try:
        rows = int(metadata["nrow"])
        columns = int(metadata["ncol"])
    except (KeyError, ValueError) as error:
        raise ValueError("metadata.txt에서 nrow와 ncol을 읽지 못했습니다.") from error
    if rows <= 0 or columns <= 0:
        raise ValueError(f"잘못된 행렬 크기: {rows}x{columns}")

    expected_headers = [f"R{row}C{column}" for row in range(rows) for column in range(columns)]
    frames: list[tuple[int, list[int]]] = []
    skipped = 0
    first_source_time: float | None = None
    previous_source_time: float | None = None
    with csv_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        try:
            header = next(reader)
        except StopIteration as error:
            raise ValueError(f"CSV 파일이 비어 있습니다: {csv_path}") from error
        actual_headers = [item.strip() for item in header[1:] if item.strip()]
        if actual_headers != expected_headers:
            raise ValueError("CSV의 행렬 열 이름 또는 순서가 metadata와 일치하지 않습니다.")

        expected_width = rows * columns + 1
        for values in reader:
            if len(values) != expected_width:
                skipped += 1
                continue
            try:
                source_time = float(values[0].strip())
                matrix_values = [int(value.strip()) for value in values[1:]]
            except ValueError:
                skipped += 1
                continue
            if not math.isfinite(source_time) or source_time < 0:
                skipped += 1
                continue
            if previous_source_time is not None and source_time < previous_source_time:
                skipped += 1
                continue
            if first_source_time is None:
                first_source_time = source_time
            previous_source_time = source_time
            source_elapsed_ms = round((source_time - first_source_time) * 1000)
            frames.append((source_elapsed_ms, matrix_values))

    if not frames:
        raise ValueError(f"재생할 압력 기록이 없습니다: {csv_path}")
    return rows, columns, frames, skipped


def make_replay_records(
    rows: int,
    columns: int,
    frames: list[tuple[int, list[int]]],
) -> list[dict[str, Any]]:
    """원본 간격으로 재생하고, 실제 재생 수신 순간의 Python 경과 ms를 기록한다."""
    replay_started_ns = time.perf_counter_ns()
    records: list[dict[str, Any]] = []
    for source_elapsed_ms, matrix_values in frames:
        target_ns = replay_started_ns + source_elapsed_ms * 1_000_000
        remaining_ns = target_ns - time.perf_counter_ns()
        if remaining_ns > 0:
            time.sleep(remaining_ns / 1_000_000_000)

        received_ms = (time.perf_counter_ns() - replay_started_ns) // 1_000_000
        records.append(
            {
                "time_ms": received_ms,
                "rows": rows,
                "columns": columns,
                "values": matrix_values,
            }
        )
    return records


def detect_lifts(records: list[dict[str, Any]], baseline_ms: int) -> tuple[float, float, float, list[tuple[int, int]]]:
    baseline_records = [record for record in records if record["time_ms"] < baseline_ms]
    if not baseline_records:
        raise ValueError(f"기준 구간({baseline_ms}ms)에 기록이 없습니다.")

    baseline = sum(sum(record["values"]) for record in baseline_records) / len(baseline_records)
    if baseline <= 0:
        raise ValueError("기준 압력 합계가 0입니다. 첫 기준 구간에 센서를 누른 데이터가 필요합니다.")

    lift_threshold = baseline * LIFT_RATIO
    rearm_threshold = baseline * REARM_RATIO
    armed = True
    detected: list[tuple[int, int]] = []
    for record in records:
        if record["time_ms"] < baseline_ms:
            continue
        pressure_sum = sum(record["values"])
        if armed and pressure_sum <= lift_threshold:
            detected.append((record["time_ms"], pressure_sum))
            armed = False
        elif not armed and pressure_sum >= rearm_threshold:
            armed = True
    return baseline, lift_threshold, rearm_threshold, detected


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SnowForce3 CSV를 실시간 간격으로 재생하고 D37 JSON을 저장합니다."
    )
    parser.add_argument("--input", required=True, type=Path, help="*-1d.csv 원본 로그")
    parser.add_argument("--output", required=True, type=Path, help="재생 수신 시각을 기록할 JSON 경로")
    parser.add_argument("--report", type=Path, help="선택 사항: 판정 결과 요약 텍스트 경로")
    parser.add_argument("--baseline-ms", type=int, default=DEFAULT_BASELINE_MS)
    args = parser.parse_args()
    if args.baseline_ms <= 0:
        parser.error("--baseline-ms는 0보다 커야 합니다.")

    rows, columns, frames, skipped = load_source_frames(args.input)
    print(f"재생 시작: {args.input}")
    print(f"행렬: {rows}x{columns}, 유효 기록 {len(frames)}개, 잘못된 행 {skipped}개 제외")
    print("원본 측정 간격에 맞춰 재생합니다. 완료까지 로그 길이만큼 기다립니다.")
    records = make_replay_records(rows, columns, frames)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(records, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    saved_records = json.loads(args.output.read_text(encoding="utf-8"))
    baseline, lift_threshold, rearm_threshold, detected = detect_lifts(
        saved_records, args.baseline_ms
    )
    duration_ms = records[-1]["time_ms"]
    report_lines = [
        f"입력 로그: {args.input}",
        f"JSON 파일: {args.output}",
        f"행렬 크기: {rows}x{columns}",
        f"기록 수: {len(records)} (제외 행: {skipped})",
        f"재생 시간: {duration_ms}ms",
        f"기준 구간: 처음 {args.baseline_ms}ms",
        f"기준 압력 합계: {baseline:.1f}",
        f"임시 들림/회복 기준: {lift_threshold:.1f} / {rearm_threshold:.1f}",
        f"감지 횟수: {len(detected)}",
    ]
    report_lines.extend(
        f"감지: time_ms={time_ms}, pressure_sum={pressure_sum}"
        for time_ms, pressure_sum in detected
    )
    report_lines.append(
        "시간은 원본 PC 수신 시각이 아니라 Python이 간격 재생 중 받은 시각입니다."
    )
    report = "\n".join(report_lines) + "\n"
    print(report, end="")
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report, encoding="utf-8")
        print(f"결과 메모 저장: {args.report}")
    print(f"JSON 저장: {args.output}")


if __name__ == "__main__":
    main()
