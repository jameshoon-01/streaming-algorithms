"""Bloom Filter 단위 테스트.

실행: 프로젝트 폴더에서  python -m unittest discover -s tests -v
"""
import unittest

from streaming_algos.bloom_filter import (
    BloomFilter,
    optimal_num_hashes,
    required_bits,
    theoretical_fill_ratio,
    theoretical_fpr,
)


def make_keys(prefix, count):
    return [f"{prefix}{number:08d}" for number in range(count)]


def build_filter(keys, bits_per_item, num_hashes, seed=0):
    bloom = BloomFilter(bits_per_item * len(keys), num_hashes, seed=seed)
    for key in keys:
        bloom.add(key)
    return bloom


def measured_fpr(bloom, absent_keys):
    return sum(1 for key in absent_keys if key in bloom) / len(absent_keys)


class BloomFilterBehaviorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inserted = make_keys("in", 20_000)    # 필터에 넣는 키
        cls.absent = make_keys("out", 100_000)    # 넣지 않는 키(거짓 양성 측정용)

    def test_no_false_negatives(self):
        """넣은 키는 전부 True가 나와야 한다."""
        bloom = build_filter(self.inserted, bits_per_item=10, num_hashes=7)
        self.assertTrue(all(key in bloom for key in self.inserted))
        self.assertEqual(bloom.n_added, len(self.inserted))

    def test_no_false_negatives_even_when_overfilled(self):
        """비트 수가 아주 부족해도 넣은 키가 False로 나오는 일은 없어야 한다."""
        bloom = build_filter(self.inserted, bits_per_item=1, num_hashes=3)
        self.assertTrue(all(key in bloom for key in self.inserted))

    def test_empty_filter_rejects_everything(self):
        bloom = BloomFilter(1000, 3)
        self.assertFalse(any(key in bloom for key in self.absent[:1000]))
        self.assertEqual(bloom.fill_ratio(), 0.0)

    def test_false_positive_rate_matches_theory(self):
        """실측 FPR이 이론식 (1 - e^(-kn/m))^k 과 15% 이내로 맞아야 한다."""
        for bits_per_item, num_hashes in [(8, 1), (8, 6), (10, 7), (8, 12)]:
            with self.subTest(bits_per_item=bits_per_item, num_hashes=num_hashes):
                bloom = build_filter(self.inserted, bits_per_item, num_hashes)
                expected = theoretical_fpr(bloom.m, num_hashes, len(self.inserted))
                self.assertAlmostEqual(measured_fpr(bloom, self.absent), expected, delta=expected * 0.15)

    def test_more_hashes_is_not_always_better(self):
        """같은 메모리(원소당 8비트)에서 k=6이 k=1보다도, k=14보다도 FPR이 낮아야 한다."""
        fpr = {k: measured_fpr(build_filter(self.inserted, 8, k), self.absent) for k in (1, 6, 14)}
        self.assertLess(fpr[6], fpr[1])
        self.assertLess(fpr[6], fpr[14])

    def test_fill_ratio_matches_theory(self):
        bloom = build_filter(self.inserted, bits_per_item=10, num_hashes=7)
        expected = theoretical_fill_ratio(bloom.m, 7, len(self.inserted))
        self.assertAlmostEqual(bloom.fill_ratio(), expected, delta=0.01)

    def test_seed_controls_the_hash_function(self):
        keys = self.inserted[:2000]
        first = build_filter(keys, 10, 7, seed=1)
        same_seed = build_filter(keys, 10, 7, seed=1)
        other_seed = build_filter(keys, 10, 7, seed=2)
        self.assertEqual(first._bits, same_seed._bits)
        self.assertNotEqual(first._bits, other_seed._bits)

    def test_insertion_order_does_not_matter(self):
        """같은 키들을 어떤 순서로 넣어도 비트 배열은 같아야 한다(비트를 켜는 연산은 순서와 무관)."""
        keys = self.inserted[:5000]
        forward = build_filter(keys, 10, 7)
        backward = build_filter(list(reversed(keys)), 10, 7)
        self.assertEqual(forward._bits, backward._bits)

    def test_size_bytes(self):
        self.assertEqual(BloomFilter(1000, 3).size_bytes, 125)
        self.assertEqual(BloomFilter(1001, 3).size_bytes, 126)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            BloomFilter(0, 3)
        with self.assertRaises(ValueError):
            BloomFilter(100, 0)


class BloomFilterFormulaTest(unittest.TestCase):
    def test_optimal_num_hashes_minimizes_theoretical_fpr(self):
        num_items = 1000
        for bits_per_item in (4, 8, 10, 16, 20):
            num_bits = bits_per_item * num_items
            best_k = min(range(1, 31), key=lambda k: theoretical_fpr(num_bits, k, num_items))
            self.assertLessEqual(abs(best_k - optimal_num_hashes(num_bits, num_items)), 1)

    def test_required_bits_reaches_target_fpr(self):
        num_items = 100_000
        for target in (0.1, 0.01, 0.001):
            num_bits = required_bits(num_items, target)
            num_hashes = optimal_num_hashes(num_bits, num_items)
            self.assertAlmostEqual(theoretical_fpr(num_bits, num_hashes, num_items), target, delta=target * 0.05)


if __name__ == "__main__":
    unittest.main()
