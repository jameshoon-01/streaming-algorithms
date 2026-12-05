"""Count-Min Sketch 단위 테스트.

실행: 프로젝트 폴더에서  python -m unittest discover -s tests -v
"""
import random
import unittest
from collections import Counter

from streaming_algos.count_min_sketch import CountMinSketch, params_for_error


def skewed_stream(num_events, num_keys, seed=0):
    """앞 순위 키일수록 자주 나오는(1/순위에 비례) 키 스트림을 만든다."""
    rng = random.Random(seed)
    keys = [f"key{rank:06d}" for rank in range(1, num_keys + 1)]
    weights = [1.0 / rank for rank in range(1, num_keys + 1)]
    return rng.choices(keys, weights=weights, k=num_events)


def build_sketch(events, width, depth, seed=0):
    sketch = CountMinSketch(width, depth, seed=seed)
    for key in events:
        sketch.add(key)
    return sketch


class CountMinSketchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = skewed_stream(num_events=100_000, num_keys=10_000)
        cls.truth = Counter(cls.events)  # 정답: 키별 실제 등장 횟수

    def test_never_underestimates(self):
        """추정값은 실제 횟수보다 작아지지 않아야 한다(표가 좁아 충돌이 많아도)."""
        sketch = build_sketch(self.events, width=512, depth=4)
        errors = [sketch.estimate(key) - count for key, count in self.truth.items()]
        self.assertGreaterEqual(min(errors), 0)
        self.assertGreater(max(errors), 0)  # 이 크기에서는 충돌이 실제로 일어나야 테스트가 의미 있다

    def test_exact_when_table_is_much_larger_than_key_count(self):
        rng = random.Random(1)
        truth = {f"k{number}": rng.randint(1, 500) for number in range(200)}
        sketch = CountMinSketch(width=65_536, depth=4)
        for key, count in truth.items():
            sketch.add(key, count)
        self.assertTrue(all(sketch.estimate(key) == count for key, count in truth.items()))

    def test_error_bound_holds(self):
        """추정값 <= 실제값 + epsilon*N 을 벗어나는 키의 비율이 delta 이하여야 한다."""
        epsilon, delta = 0.005, 0.01
        width, depth = params_for_error(epsilon, delta)
        sketch = build_sketch(self.events, width, depth)
        limit = epsilon * sketch.total
        violations = sum(1 for key, count in self.truth.items() if sketch.estimate(key) - count > limit)
        self.assertLessEqual(violations / len(self.truth), delta)

    def test_frequent_keys_are_estimated_accurately(self):
        """자주 나오는 상위 10개 키는 상대오차 10% 이내여야 한다."""
        sketch = build_sketch(self.events, width=2048, depth=4)
        for key, count in self.truth.most_common(10):
            self.assertLessEqual((sketch.estimate(key) - count) / count, 0.10)

    def test_wider_table_reduces_error(self):
        def mean_error(width):
            sketch = build_sketch(self.events, width, depth=4)
            return sum(sketch.estimate(key) - count for key, count in self.truth.items()) / len(self.truth)

        self.assertLess(mean_error(4096), mean_error(256))

    def test_weighted_add_equals_repeated_add(self):
        repeated = CountMinSketch(128, 3)
        weighted = CountMinSketch(128, 3)
        for _ in range(5):
            repeated.add("apple")
        weighted.add("apple", 5)
        self.assertEqual(repeated._rows, weighted._rows)
        self.assertEqual(repeated.total, weighted.total)

    def test_event_order_does_not_matter(self):
        """같은 이벤트들을 어떤 순서로 처리해도 카운터 표는 같아야 한다(덧셈은 순서와 무관)."""
        events = self.events[:20_000]
        forward = build_sketch(events, 256, 4)
        backward = build_sketch(list(reversed(events)), 256, 4)
        self.assertEqual(forward._rows, backward._rows)

    def test_total_counts_every_event(self):
        sketch = build_sketch(self.events, width=256, depth=2)
        self.assertEqual(sketch.total, len(self.events))

    def test_unseen_key_on_empty_sketch_is_zero(self):
        self.assertEqual(CountMinSketch(64, 3).estimate("never-added"), 0)

    def test_seed_controls_the_hash_functions(self):
        events = self.events[:5000]
        first = build_sketch(events, 256, 4, seed=1)
        same_seed = build_sketch(events, 256, 4, seed=1)
        other_seed = build_sketch(events, 256, 4, seed=2)
        self.assertEqual(first._rows, same_seed._rows)
        self.assertNotEqual(first._rows, other_seed._rows)

    def test_size_bytes(self):
        sketch = CountMinSketch(1000, 5)
        self.assertEqual(sketch.size_bytes, 1000 * 5 * sketch._rows[0].itemsize)
        self.assertEqual(sketch._rows[0].itemsize, 4)  # 카운터 하나 = 32비트

    def test_params_for_error(self):
        self.assertEqual(params_for_error(0.001, 0.01), (2719, 5))

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            CountMinSketch(0, 3)
        with self.assertRaises(ValueError):
            CountMinSketch(100, 0)


if __name__ == "__main__":
    unittest.main()
