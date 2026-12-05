"""Bloom Filter 실험.

문제 설정
- 원소: (사용자, 영화) 쌍. "이 이벤트를 이미 본 적이 있는가"를 판정한다.
  (로그 파이프라인에서 같은 이벤트가 두 번 들어왔는지 걸러내는 것과 같은 문제)
- 스트림의 앞 80%를 필터에 넣은 뒤, 전체 스트림을 다시 흘려보내며 질의한다.
  앞 80%는 넣은 쌍이므로 True가 정답이고, 뒤 20%는 넣지 않은 쌍이므로 False가 정답이다.
- 정답(ground truth)은 파이썬 set으로 만든 정확한 집합이다.

실험
1. 기본 설정(목표 FPR 1%로 설계): 정확도, 메모리, 처리 시간
2. 비트 수 스윕: 원소당 비트 수를 바꾸며 FPR 변화(해시 수는 크기마다 최적값)
3. 해시 수 스윕: 메모리를 고정하고 해시 수 k만 바꾸며 FPR과 삽입 시간 변화
4. 용량 초과: 필터 크기를 고정하고 원소를 계속 넣을 때 FPR 변화

결과: results/bloom_*.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 폴더를 import 경로에 추가

import time
from itertools import islice

from experiments.common import (
    Settings, configure, events, log, pair_key, save_rows, timed, timing_row, traced_size,
)
from streaming_algos.bloom_filter import (
    BloomFilter, optimal_num_hashes, required_bits, theoretical_fill_ratio, theoretical_fpr,
)

INSERT_FRACTION = 0.8   # 스트림의 앞 80%를 필터에 넣는다
TARGET_FPR = 0.01       # 기본 설정의 설계 목표 FPR


def build_ground_truth():
    """정답 준비: 전체 이벤트 수, 삽입 구간 길이, 삽입 구간의 정확한 집합(set)."""
    total = sum(1 for _ in events())
    split = int(total * INSERT_FRACTION)
    exact = {pair_key(event) for event in events(limit=split)}
    return total, split, exact


def run_once(num_bits, num_hashes, seed, split, exact):
    """필터 하나를 만들어 앞 구간을 넣고, 전체 스트림으로 질의해 정답과 비교한다."""
    bloom = BloomFilter(num_bits, num_hashes, seed=seed)
    start = time.perf_counter()
    for event in events(limit=split):
        bloom.add(pair_key(event))
    insert_seconds = time.perf_counter() - start

    true_positive = false_negative = false_positive = true_negative = 0
    for event in events():
        key = pair_key(event)
        predicted = key in bloom  # Bloom Filter의 답
        actual = key in exact     # 정답
        if actual and predicted:
            true_positive += 1
        elif actual:
            false_negative += 1
        elif predicted:
            false_positive += 1
        else:
            true_negative += 1

    inserted = len(exact)
    return {
        "bits_per_item": round(num_bits / inserted, 3),
        "num_bits": num_bits,
        "num_hashes": num_hashes,
        "seed": seed,
        "size_bytes": bloom.size_bytes,
        "inserted": inserted,
        "true_positive": true_positive,
        "false_negative": false_negative,
        "false_positive": false_positive,
        "true_negative": true_negative,
        "fpr": false_positive / (false_positive + true_negative),
        "fpr_theory": theoretical_fpr(num_bits, num_hashes, inserted),
        "fill_ratio": round(bloom.fill_ratio(), 6),
        "fill_ratio_theory": round(theoretical_fill_ratio(num_bits, num_hashes, inserted), 6),
        "insert_seconds": round(insert_seconds, 4),
    }


def run_configs(configs, seeds, split, exact):
    """(비트 수, 해시 수) 설정 목록을 seed를 바꿔 가며 실행한다."""
    rows = []
    for num_bits, num_hashes in configs:
        for seed in seeds:
            row = run_once(num_bits, num_hashes, seed, split, exact)
            rows.append(row)
            log(f"  원소당 {row['bits_per_item']:>6}비트, k={num_hashes:>2}, seed={seed}: "
                f"FPR {row['fpr']:.5f} (이론 {row['fpr_theory']:.5f}), 거짓 음성 {row['false_negative']}")
    return rows


def experiment_capacity(split, design_items, step):
    """필터를 '원소 design_items개에서 FPR 1%'로 설계해 크기를 고정한 채, 원소를 계속 넣으며 FPR을 잰다."""
    num_bits = required_bits(design_items, TARGET_FPR)
    num_hashes = optimal_num_hashes(num_bits, design_items)
    bloom = BloomFilter(num_bits, num_hashes)
    absent = [pair_key(event) for event in islice(events(), split, None)]  # 끝까지 넣지 않는 뒤 구간의 쌍(질의용)
    rows = []
    for inserted, event in enumerate(events(limit=split), start=1):
        bloom.add(pair_key(event))
        if inserted % step == 0:
            false_positive = sum(1 for key in absent if key in bloom)
            rows.append({
                "num_bits": num_bits,
                "num_hashes": num_hashes,
                "design_items": design_items,
                "inserted": inserted,
                "load": round(inserted / design_items, 3),  # 설계 용량 대비 몇 배를 넣었는가
                "fpr": false_positive / len(absent),
                "fpr_theory": theoretical_fpr(num_bits, num_hashes, inserted),
                "fill_ratio": round(bloom.fill_ratio(), 6),
            })
            log(f"  {inserted:>7,}개 삽입(설계 용량의 {inserted / design_items:.2f}배): FPR {rows[-1]['fpr']:.5f}")
    return rows


def experiment_timing(total, split, num_bits, num_hashes):
    """기본 설정에서 삽입·질의 시간을 잰다. 비교를 위해 정확한 집합(set)도 같은 방식으로 잰다."""
    filled_bloom = BloomFilter(num_bits, num_hashes)
    filled_set = set()
    for event in events(limit=split):
        key = pair_key(event)
        filled_bloom.add(key)
        filled_set.add(key)

    def read_insert_part():  # 기준선: 삽입 구간을 읽고 키만 만든다
        for event in events(limit=split):
            pair_key(event)

    def read_all():          # 기준선: 전체를 읽고 키만 만든다
        for event in events():
            pair_key(event)

    def bloom_insert():
        bloom = BloomFilter(num_bits, num_hashes)
        for event in events(limit=split):
            bloom.add(pair_key(event))

    def bloom_query():
        for event in events():
            pair_key(event) in filled_bloom

    def set_insert():
        exact = set()
        for event in events(limit=split):
            exact.add(pair_key(event))

    def set_query():
        for event in events():
            pair_key(event) in filled_set

    baseline_insert, baseline_query = timed(read_insert_part), timed(read_all)
    return [
        timing_row("bloom_insert", split, timed(bloom_insert), baseline_insert),
        timing_row("bloom_query", total, timed(bloom_query), baseline_query),
        timing_row("exact_set_insert", split, timed(set_insert), baseline_insert),
        timing_row("exact_set_query", total, timed(set_query), baseline_query),
    ]


def experiment_memory(split, num_bits, num_hashes):
    """기본 설정 필터와 정확한 자료구조의 메모리를 비교한다."""
    _exact, exact_bytes = traced_size(lambda: {pair_key(event) for event in events(limit=split)})
    bloom, bloom_traced_bytes = traced_size(lambda: BloomFilter(num_bits, num_hashes))
    max_user_id = max_movie_id = 0
    for event in events():
        max_user_id = max(max_user_id, int(event.user))
        max_movie_id = max(max_movie_id, int(event.item))
    dense_bytes = (max_user_id * max_movie_id + 7) // 8
    return [
        {"structure": "bloom_filter", "bytes": bloom.size_bytes, "how": "비트 배열 크기(size_bytes)",
         "note": f"m={num_bits}, k={num_hashes}, tracemalloc 실측 {bloom_traced_bytes}"},
        {"structure": "exact_set", "bytes": exact_bytes, "how": "tracemalloc 실측",
         "note": f"문자열 키 {split}개를 담은 파이썬 set"},
        {"structure": "dense_bitmap", "bytes": dense_bytes, "how": "계산값",
         "note": f"(사용자 ID 최댓값 {max_user_id}) x (영화 ID 최댓값 {max_movie_id}) 쌍마다 1비트. ID가 작은 정수라 가능한 정확한 방식"},
    ]


def main():
    total, split, exact = build_ground_truth()
    inserted = len(exact)
    num_bits = required_bits(inserted, TARGET_FPR)
    num_hashes = optimal_num_hashes(num_bits, inserted)
    seeds = Settings.seeds
    log(f"[Bloom Filter] 이벤트 {total:,}개 중 앞 {split:,}개 삽입(고유 쌍 {inserted:,}개), 뒤 {total - split:,}개는 넣지 않고 질의")

    log(f"[BF 1] 기본 설정: 목표 FPR {TARGET_FPR} -> m={num_bits:,}비트({num_bits / inserted:.2f}비트/원소), k={num_hashes}")
    save_rows("bloom_default.csv", run_configs([(num_bits, num_hashes)], seeds, split, exact))
    save_rows("bloom_timing.csv", experiment_timing(total, split, num_bits, num_hashes))
    save_rows("bloom_memory.csv", experiment_memory(split, num_bits, num_hashes))

    log("[BF 2] 비트 수 스윕(해시 수는 크기마다 최적값)")
    bits_per_item_values = [4, 10, 16] if Settings.quick else [2, 4, 6, 8, 10, 12, 14, 16, 20]
    configs = [(b * inserted, optimal_num_hashes(b * inserted, inserted)) for b in bits_per_item_values]
    save_rows("bloom_bits_sweep.csv", run_configs(configs, seeds, split, exact))

    log("[BF 3] 해시 수 스윕(원소당 10비트 고정)")
    hash_values = [1, 4, 7, 12] if Settings.quick else list(range(1, 17))
    configs = [(10 * inserted, k) for k in hash_values]
    save_rows("bloom_hash_sweep.csv", run_configs(configs, seeds[:3], split, exact))

    log("[BF 4] 용량 초과(필터 크기 고정, 원소를 계속 삽입)")
    design_items, step = (20_000, 5_000) if Settings.quick else (200_000, 50_000)
    save_rows("bloom_capacity.csv", experiment_capacity(split, design_items, step))


if __name__ == "__main__":
    configure("Bloom Filter 실험")
    main()
