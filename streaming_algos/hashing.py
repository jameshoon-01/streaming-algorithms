"""해시 유틸리티.

Bloom Filter와 Count-Min Sketch는 둘 다 "키를 고르게 흩뿌리는 해시 값"이 필요하다.
해시 함수 자체는 표준 라이브러리 hashlib의 BLAKE2b를 그대로 쓰고,
그 값으로 비트 위치나 카운터 위치를 정하는 부분은 각 자료구조 파일에서 직접 구현한다.
"""
import hashlib
import struct

_UNPACK_QQ = struct.Struct("<QQ").unpack  # 16바이트 -> 부호 없는 64비트 정수 2개
_UNPACK_Q = struct.Struct("<Q").unpack    # 8바이트  -> 부호 없는 64비트 정수 1개


def make_salt(seed):
    """정수 seed를 BLAKE2b의 salt(바이트열)로 바꾼다.

    seed가 다르면 같은 키라도 전혀 다른 해시 값이 나온다.
    같은 실험을 "다른 해시 함수"로 반복해 결과의 편차를 볼 때 쓴다.
    """
    if seed < 0:
        raise ValueError("seed는 0 이상의 정수여야 합니다.")
    return int(seed).to_bytes(8, "little")


def hash_pair(key, salt=b""):
    """문자열 키 하나를 64비트 정수 두 개 (h1, h2)로 바꾼다. 해시 계산은 한 번만 한다."""
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=16, salt=salt).digest()
    return _UNPACK_QQ(digest)


def hash64(key, salt=b""):
    """문자열 키 하나를 64비트 정수 하나로 바꾼다."""
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8, salt=salt).digest()
    return _UNPACK_Q(digest)[0]
