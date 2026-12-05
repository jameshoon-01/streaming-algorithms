"""1단계: 데이터 확인.

스트림을 한 번 읽으며 기본 통계를 낸다.
- 이벤트 수, 고유 사용자·영화·(사용자, 영화) 쌍의 수, 중복 여부, 정렬 상태
- 영화별 평가 횟수 분포(Count-Min Sketch가 추정할 대상)

결과: results/data_profile.json, results/movie_counts.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 폴더를 import 경로에 추가

import statistics
import time

from experiments.common import configure, events, load_movie_titles, log, pair_key, save_json, save_rows


def format_time(timestamp):
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(timestamp))


def count_stats(counts):
    values = sorted(counts.values(), reverse=True)
    return {
        "max": values[0],
        "median": statistics.median(values),
        "mean": round(sum(values) / len(values), 1),
        "min": values[-1],
    }


def main():
    users, movies, ratings, pairs = {}, {}, {}, set()
    total = duplicates = 0
    sorted_by_user = sorted_by_time = True
    previous_user = previous_time = -1
    first_time = last_time = None
    for event in events():
        total += 1
        users[event.user] = users.get(event.user, 0) + 1
        movies[event.item] = movies.get(event.item, 0) + 1
        ratings[event.rating] = ratings.get(event.rating, 0) + 1
        key = pair_key(event)
        if key in pairs:
            duplicates += 1
        pairs.add(key)
        user_id, timestamp = int(event.user), int(event.timestamp)
        if user_id < previous_user:
            sorted_by_user = False
        if timestamp < previous_time:
            sorted_by_time = False
        previous_user, previous_time = user_id, timestamp
        first_time = timestamp if first_time is None else min(first_time, timestamp)
        last_time = timestamp if last_time is None else max(last_time, timestamp)

    max_user_id = max(int(user) for user in users)
    max_movie_id = max(int(movie) for movie in movies)
    ranked = sorted(movies.items(), key=lambda pair: pair[1], reverse=True)  # 평가 횟수가 많은 영화부터
    counts = [count for _movie, count in ranked]
    top_tenth = max(1, len(counts) // 10)

    profile = {
        "events": total,
        "distinct_users": len(users),
        "distinct_movies": len(movies),
        "distinct_pairs": len(pairs),
        "duplicate_pairs": duplicates,
        "max_user_id": max_user_id,
        "max_movie_id": max_movie_id,
        "pair_density": round(len(pairs) / (max_user_id * max_movie_id), 4),
        "sorted_by_user_id": sorted_by_user,
        "sorted_by_time": sorted_by_time,
        "first_event": format_time(first_time),
        "last_event": format_time(last_time),
        "rating_counts": dict(sorted(ratings.items())),
        "ratings_per_movie": count_stats(movies),
        "ratings_per_user": count_stats(users),
        "movies_by_count": {
            "1": sum(1 for c in counts if c == 1),
            "1-9": sum(1 for c in counts if c <= 9),
            "10-99": sum(1 for c in counts if 10 <= c <= 99),
            "100-999": sum(1 for c in counts if 100 <= c <= 999),
            "1000+": sum(1 for c in counts if c >= 1000),
        },
        "share_of_events": {
            "top_1_movie": round(counts[0] / total, 4),
            "top_10_movies": round(sum(counts[:10]) / total, 4),
            "top_100_movies": round(sum(counts[:100]) / total, 4),
            "top_10_percent_of_movies": round(sum(counts[:top_tenth]) / total, 4),
        },
    }
    log("[데이터 확인]")
    for name, value in profile.items():
        log(f"  {name}: {value}")
    save_json("data_profile.json", profile)

    titles = load_movie_titles()
    save_rows("movie_counts.csv", [
        {"rank": rank, "movie_id": movie, "title": titles.get(movie, ""), "count": count}
        for rank, (movie, count) in enumerate(ranked, start=1)
    ])


if __name__ == "__main__":
    configure("데이터 확인(프로파일)")
    main()
