"""Count-Min Sketch: 항목별 등장 횟수를 고정된 크기의 카운터 표로 근사한다.

구조
- 행이 depth(d)개, 행마다 카운터가 width(w)개인 표. 행마다 서로 다른 해시 함수를 쓴다.

동작
- add(x)      : 각 행에서 x가 가리키는 카운터를 하나씩, 모두 d개를 올린다.
- estimate(x) : x가 가리키는 d개 카운터 중 가장 작은 값을 돌려준다.

성질
- 한 카운터에는 같은 칸으로 해시된 다른 키들의 횟수도 함께 더해진다(충돌).
  충돌은 값을 키우기만 하므로 추정값이 실제 횟수보다 작아지지는 않는다.
- d개 중 최솟값을 고르는 이유는, 충돌이 가장 적었던 칸이 실제 값에 가장 가깝기 때문이다.
"""
import math
import random
from array import array

from .hashing import hash64, make_salt

_PRIME = (1 << 61) - 1  # 소수 2^61 - 1 (행별 해시 함수의 법)


class CountMinSketch:
    """width x depth 크기의 카운터 표를 쓰는 Count-Min Sketch."""

    def __init__(self, width, depth, seed=0):
        if width < 1 or depth < 1:
            raise ValueError("width와 depth는 1 이상이어야 합니다.")
        self.w = int(width)  # 행 하나의 카운터 개수
        self.d = int(depth)  # 행(=해시 함수)의 개수
        self.seed = seed
        self.total = 0       # 지금까지 더한 횟수의 합(N)
        self._salt = make_salt(seed)
        # 행마다 무작위 계수 (a, b)를 하나씩 뽑는다. 행 j의 해시 함수는
        #     h_j(x) = ((a_j * x + b_j) mod p) mod w
        # 이다. a, b가 다르면 서로 다른 해시 함수가 된다.
        rng = random.Random(seed)
        self._coeffs = [(rng.randrange(1, _PRIME), rng.randrange(0, _PRIME)) for _ in range(self.d)]
        # 카운터 표: 부호 없는 정수 배열 d개(파이썬 리스트보다 훨씬 적은 메모리를 쓴다)
        self._rows = [array("I", [0]) * self.w for _ in range(self.d)]

    def _indexes(self, key):
        """키가 각 행에서 가리키는 카운터 위치 d개를 계산한다."""
        x = hash64(key, self._salt) % _PRIME  # 문자열 키 -> 0 이상 p 미만의 정수
        w = self.w
        return [((a * x + b) % _PRIME) % w for a, b in self._coeffs]

    def add(self, key, count=1):
        """키의 등장 횟수를 count만큼 올린다: 행마다 카운터 하나씩 더한다."""
        for row, index in zip(self._rows, self._indexes(key)):
            row[index] += count
        self.total += count

    def estimate(self, key):
        """키의 등장 횟수 추정값: 키가 가리키는 d개 카운터 중 최솟값."""
        return min(row[index] for row, index in zip(self._rows, self._indexes(key)))

    @property
    def size_bytes(self):
        """카운터 표가 차지하는 바이트 수(카운터 하나의 크기 x w x d)."""
        return sum(len(row) * row.itemsize for row in self._rows)


def params_for_error(epsilon, delta):
    """오차 한계에서 (width, depth)를 정한다: w = ceil(e / epsilon), d = ceil(ln(1 / delta)).

    이렇게 잡으면 "추정값 <= 실제값 + epsilon * N"이 확률 1 - delta 이상으로 성립한다
    (N은 지금까지 더한 횟수의 합).
    """
    return math.ceil(math.e / epsilon), math.ceil(math.log(1.0 / delta))
