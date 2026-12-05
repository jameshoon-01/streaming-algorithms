"""실험 스크립트들이 함께 쓰는 도우미: 경로, 데이터 준비, 스트림, 시간·메모리 측정, 결과 저장."""
import argparse
import csv
import json
import os
import platform
import shutil
import statistics
import sys
import time
import tracemalloc
import zipfile
from pathlib import Path

from streaming_algos.stream import read_movielens_ratings

ROOT = Path(__file__).resolve().parents[1]  # 프로젝트 폴더
DATA_DIR = Path(os.environ.get("STREAMING_DATA_DIR", ROOT / "data"))
RATINGS_PATH = DATA_DIR / "ml-1m" / "ratings.dat"
MOVIES_PATH = DATA_DIR / "ml-1m" / "movies.dat"
ZIP_PATH = DATA_DIR / "ml-1m.zip"
ZIP_MEMBERS = ["ratings.dat", "movies.dat", "users.dat", "README"]


class Settings:
    """실행 설정. --quick이면 데이터 일부와 적은 반복으로 빠르게 돌린다(동작 확인용)."""

    quick = False
    event_limit = None                 # None이면 전체 스트림
    seeds = [0, 1, 2, 3, 4]            # 해시 함수를 바꿔 가며 반복할 seed 목록
    timing_repeats = 3                 # 시간 측정 반복 횟수(중앙값 사용)
    results_dir = ROOT / "results"
    figures_dir = ROOT / "figures"


def configure(description):
    """명령행 인자를 읽어 Settings를 정한다."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--quick", action="store_true", help="데이터 일부와 적은 반복으로 빠르게 실행(동작 확인용)")
    args = parser.parse_args()
    if args.quick:
        Settings.quick = True
        Settings.event_limit = 100_000
        Settings.seeds = [0]
        Settings.timing_repeats = 1
        Settings.results_dir = ROOT / "results" / "quick"   # 본 실험 결과를 덮어쓰지 않도록 따로 저장
        Settings.figures_dir = ROOT / "figures" / "quick"
    ensure_dataset()
    return args


def ensure_dataset():
    """data/ml-1m/ratings.dat이 없으면 data/ml-1m.zip에서 꺼낸다."""
    if RATINGS_PATH.exists():
        return
    if not ZIP_PATH.exists():
        raise SystemExit(f"데이터가 없습니다. ml-1m.zip을 {DATA_DIR} 폴더에 넣어 주세요. (README의 '데이터 준비' 참고)")
    (DATA_DIR / "ml-1m").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH) as archive:
        for name in ZIP_MEMBERS:
            with archive.open("ml-1m/" + name) as source, open(DATA_DIR / "ml-1m" / name, "wb") as target:
                shutil.copyfileobj(source, target)
    print(f"압축 해제: {ZIP_PATH.name} -> {DATA_DIR / 'ml-1m'}")


# ---------------------------------------------------------------- 스트림

def events(limit=None):
    """평점 이벤트 스트림. 파일에 기록된 순서 그대로 한 줄씩 읽는다."""
    if Settings.event_limit is not None:
        limit = Settings.event_limit if limit is None else min(limit, Settings.event_limit)
    return read_movielens_ratings(RATINGS_PATH, limit=limit)


def pair_key(event):
    """Bloom Filter에 넣는 원소: "사용자ID:영화ID" 문자열."""
    return event.user + ":" + event.item


def load_movie_titles():
    """movies.dat에서 {영화ID: 제목}을 읽는다(결과 표에 제목을 붙이는 용도)."""
    titles = {}
    with open(MOVIES_PATH, "r", encoding="latin-1") as f:
        for line in f:
            movie_id, title, _genres = line.rstrip("\r\n").split("::")
            titles[movie_id] = title
    return titles


# ---------------------------------------------------------------- 측정

def timed(function, repeats=None):
    """function()을 여러 번 실행해 걸린 시간(초)의 중앙값을 돌려준다."""
    durations = []
    for _ in range(repeats or Settings.timing_repeats):
        start = time.perf_counter()
        function()
        durations.append(time.perf_counter() - start)
    return statistics.median(durations)


def traced_size(build):
    """build()가 만든 객체가 실제로 차지하는 메모리(바이트)를 tracemalloc으로 잰다.

    (객체, 바이트)를 돌려준다. 메모리 추적을 켜면 실행이 느려지므로 시간 측정과 섞지 않는다.
    """
    tracemalloc.start()
    built = build()
    current, _peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return built, current


def timing_row(operation, num_events, seconds, baseline_seconds):
    """시간 측정 결과 한 줄. baseline은 같은 구간을 읽고 키만 만드는 데 걸린 시간이다."""
    algorithm_seconds = max(seconds - baseline_seconds, 1e-9)
    return {
        "operation": operation,
        "events": num_events,
        "seconds": round(seconds, 4),
        "events_per_second": round(num_events / seconds),
        "baseline_seconds": round(baseline_seconds, 4),
        "algorithm_seconds": round(algorithm_seconds, 4),
        "algorithm_events_per_second": round(num_events / algorithm_seconds),
    }


# ---------------------------------------------------------------- 결과 저장

def save_rows(filename, rows):
    """dict 목록을 results 폴더의 CSV 파일로 저장한다."""
    Settings.results_dir.mkdir(parents=True, exist_ok=True)
    path = Settings.results_dir / filename
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"  저장: {path.relative_to(ROOT)} ({len(rows)}행)", flush=True)


def save_json(filename, data):
    Settings.results_dir.mkdir(parents=True, exist_ok=True)
    path = Settings.results_dir / filename
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  저장: {path.relative_to(ROOT)}", flush=True)


def log(message):
    print(message, flush=True)


# ---------------------------------------------------------------- 실험 환경 기록

def cpu_name():
    """CPU 이름을 운영체제별 방법으로 알아낸다(안 되면 platform.processor())."""
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        if sys.platform.startswith("linux"):
            with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("model name"):
                        return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or "unknown"


def environment_info():
    """보고서의 '실험 환경'에 적을 정보."""
    return {
        "os": platform.platform(),
        "cpu": cpu_name(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "measured_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "quick_mode": Settings.quick,
    }
