"""데이터 파일을 스트림처럼 한 줄씩 읽는 제너레이터.

파일 전체를 메모리에 올리지 않는다. 한 줄을 읽어 이벤트 하나를 내보낸 뒤 다음 줄로 넘어가므로,
파일이 아무리 커도 한 번에 메모리에 있는 것은 "지금 읽고 있는 한 줄"뿐이다.
"""
from collections import namedtuple
from itertools import islice

# 이벤트 하나 = (사용자 ID, 항목 ID, 평점, 시각). 값은 모두 파일에 적힌 그대로의 문자열이다.
Event = namedtuple("Event", ["user", "item", "rating", "timestamp"])


def read_amazon_ratings(path, limit=None):
    """Amazon Review Data(2018) ratings-only CSV를 읽는다.

    한 줄 형식: item,user,rating,timestamp  (헤더 없음)
    limit을 주면 앞에서부터 그 개수만큼만 읽는다.
    """
    with open(path, "r", encoding="utf-8") as f:
        lines = f if limit is None else islice(f, limit)
        for line in lines:
            item, user, rating, timestamp = line.rstrip("\r\n").split(",")
            yield Event(user, item, rating, timestamp)


def read_movielens_ratings(path, limit=None):
    """MovieLens 1M의 ratings.dat를 읽는다.

    한 줄 형식: UserID::MovieID::Rating::Timestamp
    limit을 주면 앞에서부터 그 개수만큼만 읽는다.
    """
    with open(path, "r", encoding="latin-1") as f:
        lines = f if limit is None else islice(f, limit)
        for line in lines:
            user, item, rating, timestamp = line.rstrip("\r\n").split("::")
            yield Event(user, item, rating, timestamp)


READERS = {
    "amazon": read_amazon_ratings,
    "movielens": read_movielens_ratings,
}
