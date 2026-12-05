"""전체 실험을 순서대로 실행한다.

    python experiments/run_all.py            전체 실행(결과: results/, figures/)
    python experiments/run_all.py --quick    데이터 일부로 빠르게 동작 확인(결과: results/quick/)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 폴더를 import 경로에 추가

import time

from experiments import exp_bloom, exp_cms, profile_data
from experiments.common import configure, environment_info, log, save_json


def main():
    configure("전체 실험 실행")
    started = time.perf_counter()
    environment = environment_info()
    profile_data.main()
    exp_bloom.main()
    exp_cms.main()
    environment["total_seconds"] = round(time.perf_counter() - started, 1)
    save_json("environment.json", environment)
    log(f"[완료] 실험 전체 {environment['total_seconds']}초")
    try:
        from experiments import make_figures
    except ImportError as error:
        log(f"그래프 생성을 건너뜁니다: {error}")
        log("matplotlib 설치 후 python experiments/make_figures.py 를 실행하세요.")
        return
    make_figures.main()


if __name__ == "__main__":
    main()
