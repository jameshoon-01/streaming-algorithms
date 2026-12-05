"""Bloom Filter 구현.

비트 m개짜리 배열과 k개의 해시 위치로 원소가 집합에 있는지를 근사 판정한다.
원소를 넣을 때는 k개 위치의 비트를 1로 만들고, 질의할 때는 k개 위치가 모두 1인지 확인한다.
비트는 0으로 돌아가지 않으므로 거짓 음성은 없고, 다른 원소들이 우연히 k개 위치를
모두 1로 만들어 두었으면 거짓 양성이 생긴다.
"""
import math

from .hashing import hash_pair, make_salt

# 0~255 각 바이트 값에 들어 있는 1비트의 개수 (fill_ratio 계산용 표)
_POPCOUNT = [bin(value).count("1") for value in range(256)]


class BloomFilter:
    """m비트 배열과 k개의 해시 위치를 쓰는 Bloom Filter."""

    def __init__(self, num_bits, num_hashes, seed=0):
        if num_bits < 1 or num_hashes < 1:
            raise ValueError("num_bits와 num_hashes는 1 이상이어야 합니다.")
        self.m = int(num_bits)    # 비트 배열 크기
        self.k = int(num_hashes)  # 키 하나가 건드리는 비트 수(해시 함수 개수)
        self.seed = seed
        self.n_added = 0          # add() 호출 횟수(같은 키를 다시 넣어도 매번 센다)
        self._salt = make_salt(seed)
        self._bits = bytearray((self.m + 7) // 8)  # 비트 m개를 담는 바이트 배열(처음엔 전부 0)

    def _positions(self, key):
        """키가 가리키는 비트 위치 k개를 계산한다.

        해시를 k번 계산하는 대신, 한 번 계산해 얻은 두 값 h1, h2로
            위치_i = (h1 + i * h2) mod m      (i = 0, 1, ..., k-1)
        을 만든다. 이 방법을 double hashing이라고 한다.
        """
        h1, h2 = hash_pair(key, self._salt)
        m = self.m
        start = h1 % m
        step = h2 % m
        if step == 0:  # step이 0이면 k개 위치가 전부 같아지므로 1로 바꾼다
            step = 1
        return [(start + i * step) % m for i in range(self.k)]

    def add(self, key):
        """키를 필터에 넣는다: k개 위치의 비트를 1로 만든다."""
        bits = self._bits
        for pos in self._positions(key):
            # pos번째 비트 = (pos // 8)번째 바이트의 (pos % 8)번째 비트
            bits[pos >> 3] |= 1 << (pos & 7)
        self.n_added += 1

    def __contains__(self, key):
        """`key in bloom_filter`: k개 위치가 모두 1이면 True."""
        bits = self._bits
        for pos in self._positions(key):
            if not bits[pos >> 3] & (1 << (pos & 7)):
                return False  # 0인 비트가 하나라도 있으면 넣은 적이 없는 키다
        return True

    @property
    def size_bytes(self):
        """비트 배열이 차지하는 바이트 수."""
        return len(self._bits)

    def fill_ratio(self):
        """전체 비트 중 1인 비트의 비율."""
        ones = sum(_POPCOUNT[byte] for byte in self._bits)
        return ones / self.m


def theoretical_fpr(num_bits, num_hashes, num_items):
    """서로 다른 원소 n개를 넣은 뒤의 이론적 거짓 양성률: (1 - e^(-k*n/m))^k."""
    return (1.0 - math.exp(-num_hashes * num_items / num_bits)) ** num_hashes


def theoretical_fill_ratio(num_bits, num_hashes, num_items):
    """서로 다른 원소 n개를 넣은 뒤 1인 비트의 이론적 비율: 1 - e^(-k*n/m)."""
    return 1.0 - math.exp(-num_hashes * num_items / num_bits)


def optimal_num_hashes(num_bits, num_items):
    """m, n이 정해졌을 때 이론적 FPR을 가장 작게 만드는 k = (m/n) * ln 2 (반올림, 최소 1)."""
    return max(1, round(num_bits / num_items * math.log(2)))


def required_bits(num_items, target_fpr):
    """최적의 k를 쓴다고 할 때 목표 FPR p를 달성하는 데 필요한 비트 수: m = -n * ln p / (ln 2)^2."""
    return math.ceil(-num_items * math.log(target_fpr) / (math.log(2) ** 2))
