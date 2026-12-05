"""Count-Min Sketch 실험.

문제 설정
- 스트림 전체를 한 줄씩 읽으며 영화별 평가 횟수를 스케치에 더한다.
  (로그에서 URL별 조회수나 인기 항목을 세는 것과 같은 문제)
- 정답(ground truth)은 파이썬 dict로 센 정확한 횟수다.

실험
1. 기본 설정(오차 한계 epsilon=0.001, delta=0.01로 설계): 정확도, 메모리, 처리 시간
2. width 스윕: depth를 4로 두고 width만 바꾼다(메모리와 오차의 관계)
3. depth 스윕: width를 고정하고 depth만 바꾼다(행을 늘리는 효과와 비용)
4. 고정 예산: 카운터 총 개수(width x depth)를 고정하고 나누는 방식만 바꾼다
5. 스트림 길이: 표 크기를 고정하고 스트림이 길어질 때 오차 변화

결과: results/cms_*.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 폴더를 import 경로에 추가

import math
import time

from experiments.common import (
    Settings, configure, events, load_movie_titles, log, save_rows, timed, timing_row, traced_size,
)
from streaming_algos.count_min_sketch import CountMinSketch, params_for_error

EPSILON, DELTA = 0.001, 0.01  # 기본 설정의 설계 목표: 오차 <= EPSILON * N 이 확률 1 - DELTA 이상
# 실제 횟수 구간(자주 나오는 키와 드문 키의 오차를 따로 보기 위함)
BANDS = [("1-9", 1, 9), ("10-99", 10, 99), ("100-999", 100, 999), ("1000+", 1000, float("inf"))]


def build_ground_truth():
    """정답 준비: 영화별 정확한 평가 횟수(dict)."""
    truth = {}
    for event in events():
        truth[event.item] = truth.get(event.item, 0) + 1
    return truth


def evaluate(sketch, truth):
    """스케치의 추정값을 정답과 비교해 오차 지표를 계산한다. 오차 = 추정값 - 실제값."""
    estimates = {key: sketch.estimate(key) for key in truth}
    errors = {key: estimates[key] - count for key, count in truth.items()}
    num_keys = len(truth)
    bound = math.e / sketch.w * sketch.total  # 이론 오차 한계 epsilon * N (epsilon = e / width)
    row = {
        "underestimates": sum(1 for error in errors.values() if error < 0),  # 0이어야 한다
        "exact_fraction": round(sum(1 for error in errors.values() if error == 0) / num_keys, 4),
        "mean_abs_error": round(sum(errors.values()) / num_keys, 3),
        "max_abs_error": max(errors.values()),
        "mean_rel_error": round(sum(errors[key] / truth[key] for key in truth) / num_keys, 4),
        # 이벤트 하나를 무작위로 골랐을 때 그 키의 상대오차 평균(자주 나오는 키일수록 가중)
        "event_weighted_rel_error": round(sum(errors.values()) / sum(truth.values()), 4),
        "error_bound": round(bound, 1),
        "bound_violation_rate": round(sum(1 for error in errors.values() if error > bound) / num_keys, 4),
        "delta_theory": round(math.exp(-sketch.d), 4),
    }
    for name, low, high in BANDS:
        keys = [key for key, count in truth.items() if low <= count <= high]
        row[f"rel_error_{name}"] = round(sum(errors[key] / truth[key] for key in keys) / len(keys), 4) if keys else ""
    for top in (10, 100):
        true_top = set(sorted(truth, key=truth.get, reverse=True)[:top])
        estimated_top = set(sorted(estimates, key=estimates.get, reverse=True)[:top])
        row[f"top{top}_overlap"] = len(true_top & estimated_top) / top
    return row


def build_sketch(width, depth, seed=0):
    """스트림 전체를 스케치에 넣는다. (스케치, 걸린 시간)을 돌려준다."""
    sketch = CountMinSketch(width, depth, seed=seed)
    start = time.perf_counter()
    for event in events():
        sketch.add(event.item)
    return sketch, time.perf_counter() - start


def run_configs(configs, seeds, truth):
    """(width, depth) 설정 목록을 seed를 바꿔 가며 실행한다."""
    rows = []
    for width, depth in configs:
        for seed in seeds:
            sketch, update_seconds = build_sketch(width, depth, seed)
            row = {
                "width": width,
                "depth": depth,
                "counters": width * depth,
                "size_bytes": sketch.size_bytes,
                "seed": seed,
                "update_seconds": round(update_seconds, 4),
            }
            row.update(evaluate(sketch, truth))
            rows.append(row)
            log(f"  w={width:>6}, d={depth:>2}, seed={seed}: 평균 절대오차 {row['mean_abs_error']:>9.2f}, "
                f"정확히 맞힌 키 {row['exact_fraction']:.3f}, 과소추정 {row['underestimates']}")
    return rows


def per_key_rows(configs, truth, titles):
    """몇 가지 설정에서 키별 (실제 횟수, 추정값)을 저장한다(산점도와 상위 10개 표에 쓴다)."""
    rows = []
    for label, width, depth in configs:
        sketch, _seconds = build_sketch(width, depth)
        ranked = sorted(truth.items(), key=lambda pair: pair[1], reverse=True)
        for rank, (movie, count) in enumerate(ranked, start=1):
            rows.append({
                "config": label, "width": width, "depth": depth, "rank": rank, "movie_id": movie,
                "title": titles.get(movie, ""), "true_count": count, "estimate": sketch.estimate(movie),
            })
    return rows


def experiment_growth(width, depth, step):
    """표 크기를 고정한 채 스트림이 길어질수록 오차가 어떻게 변하는지 본다."""
    sketch = CountMinSketch(width, depth)
    truth = {}
    rows = []
    for seen, event in enumerate(events(), start=1):
        sketch.add(event.item)
        truth[event.item] = truth.get(event.item, 0) + 1
        if seen % step == 0:
            row = {"width": width, "depth": depth, "events": seen, "distinct_keys": len(truth)}
            row.update(evaluate(sketch, truth))
            rows.append(row)
            log(f"  {seen:>9,}개 처리: 평균 절대오차 {row['mean_abs_error']:.2f}")
    return rows


def experiment_timing(total, width, depth):
    """기본 설정에서 갱신·질의 시간을 잰다. 비교를 위해 정확한 dict도 같은 방식으로 잰다."""
    filled_sketch, _seconds = build_sketch(width, depth)
    filled_dict = build_ground_truth()

    def read_all():  # 기준선: 전체를 읽고 키만 꺼낸다
        for event in events():
            event.item

    def sketch_update():
        sketch = CountMinSketch(width, depth)
        for event in events():
            sketch.add(event.item)

    def sketch_estimate():
        for event in events():
            filled_sketch.estimate(event.item)

    def dict_update():
        counts = {}
        for event in events():
            counts[event.item] = counts.get(event.item, 0) + 1

    def dict_lookup():
        for event in events():
            filled_dict[event.item]

    baseline = timed(read_all)
    return [
        timing_row("cms_update", total, timed(sketch_update), baseline),
        timing_row("cms_estimate", total, timed(sketch_estimate), baseline),
        timing_row("exact_dict_update", total, timed(dict_update), baseline),
        timing_row("exact_dict_lookup", total, timed(dict_lookup), baseline),
    ]


def experiment_memory(width, depth, truth):
    """기본 설정 스케치와 정확한 자료구조의 메모리를 비교한다."""
    _exact, exact_bytes = traced_size(build_ground_truth)
    sketch, sketch_traced_bytes = traced_size(lambda: CountMinSketch(width, depth))
    max_movie_id = max(int(movie) for movie in truth)
    counter_bytes = sketch.size_bytes // (width * depth)
    return [
        {"structure": "count_min_sketch", "bytes": sketch.size_bytes, "how": "카운터 표 크기(size_bytes)",
         "note": f"w={width}, d={depth}, tracemalloc 실측 {sketch_traced_bytes}"},
        {"structure": "exact_dict", "bytes": exact_bytes, "how": "tracemalloc 실측",
         "note": f"키 {len(truth)}개를 담은 파이썬 dict"},
        {"structure": "dense_array", "bytes": (max_movie_id + 1) * counter_bytes, "how": "계산값",
         "note": f"영화 ID(최댓값 {max_movie_id})를 그대로 배열 위치로 쓰는 {counter_bytes}바이트 카운터 배열. ID가 작은 정수라 가능한 정확한 방식"},
    ]


def main():
    truth = build_ground_truth()
    total = sum(truth.values())
    seeds = Settings.seeds
    width, depth = params_for_error(EPSILON, DELTA)
    log(f"[Count-Min Sketch] 이벤트 {total:,}개, 고유 키(영화) {len(truth):,}개")

    log(f"[CMS 1] 기본 설정: epsilon={EPSILON}, delta={DELTA} -> w={width}, d={depth} (카운터 {width * depth:,}개)")
    save_rows("cms_default.csv", run_configs([(width, depth)], seeds, truth))
    save_rows("cms_timing.csv", experiment_timing(total, width, depth))
    save_rows("cms_memory.csv", experiment_memory(width, depth, truth))
    save_rows("cms_per_key.csv", per_key_rows([("default", width, depth), ("small", 256, 4)], truth, load_movie_titles()))

    log("[CMS 2] width 스윕(depth=4)")
    widths = [64, 1024, 16384] if Settings.quick else [64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384]
    save_rows("cms_width_sweep.csv", run_configs([(w, 4) for w in widths], seeds, truth))

    log("[CMS 3] depth 스윕(width=1024)")
    depths = [1, 4, 8] if Settings.quick else [1, 2, 3, 4, 5, 6, 8]
    save_rows("cms_depth_sweep.csv", run_configs([(1024, d) for d in depths], seeds, truth))

    log("[CMS 4] 고정 예산(카운터 4,096개를 width x depth로 나누는 방식만 변경)")
    budget = [(4096, 1), (1024, 4), (256, 16)] if Settings.quick else [(4096, 1), (2048, 2), (1024, 4), (512, 8), (256, 16)]
    save_rows("cms_budget_sweep.csv", run_configs(budget, seeds, truth))

    log("[CMS 5] 스트림 길이(w=1024, d=4 고정)")
    save_rows("cms_growth.csv", experiment_growth(1024, 4, step=20_000 if Settings.quick else 100_000))


if __name__ == "__main__":
    configure("Count-Min Sketch 실험")
    main()
