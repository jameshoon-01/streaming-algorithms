# streaming-algorithms

스트리밍 알고리즘 2종(Bloom Filter, Count-Min Sketch)을 직접 구현하고,
MovieLens 1M 평점 스트림으로 정확도·메모리·처리 시간 사이의 트레이드오프를 실험하는 과제 코드입니다.

## 주요 결과

기본 설정의 결과입니다. 측정 환경은 Windows 11, Intel Core i7-14650HX, CPython 3.13.7이며 `results/environment.json`에 기록되어 있습니다.

| 항목 | Bloom Filter | Count-Min Sketch |
|---|---|---|
| 푼 문제 | (사용자, 영화) 쌍 800,167개의 포함 여부 | 영화 3,706종의 평가 횟수 |
| 설정 | 7,669,648비트, 해시 7개 | width 2,719, depth 5 |
| 메모리 | 958,706바이트 (`set`의 1/76) | 54,380바이트 (`dict`의 1/5.7) |
| 정확도 | 거짓 양성률 1.006% (이론값 1.004%), 거짓 음성 0건 | 영화의 76.7%를 정확히 추정, 평균 절대오차 15.0회, 과소추정 0건 |
| 처리 시간 | 삽입 800,167건 1.75초, 질의 1,000,209건 2.13초 | 갱신 1,000,209건 2.36초, 추정 1,000,209건 2.41초 |

파라미터를 바꿔 가며 비교한 결과는 `results/`의 CSV와 `figures/`의 그래프에 있습니다.

## 폴더 구조

| 경로 | 내용 |
|---|---|
| `streaming_algos/bloom_filter.py` | Bloom Filter 구현과 이론식(FPR, 최적 k, 필요 비트 수) |
| `streaming_algos/count_min_sketch.py` | Count-Min Sketch 구현과 오차 한계 파라미터 계산 |
| `streaming_algos/hashing.py` | 해시 유틸(BLAKE2b로 키를 64비트 정수로 변환) |
| `streaming_algos/stream.py` | 데이터 파일을 한 줄씩 읽는 스트림 리더 |
| `experiments/` | 실험 스크립트(데이터 확인, Bloom Filter, Count-Min Sketch, 그래프) |
| `tests/` | 단위 테스트 |
| `results/` | 실험 결과 CSV·JSON |
| `figures/` | 결과 그래프 |
| `data/` | 데이터셋을 두는 곳(저장소에는 올리지 않음) |

## 데이터 준비

1. <https://grouplens.org/datasets/movielens/1m/> 에서 `ml-1m.zip`을 받습니다.
2. 받은 파일을 `data/ml-1m.zip`으로 둡니다. 압축은 실험 스크립트가 처음 실행될 때 `data/ml-1m/`에 풉니다.

데이터셋의 이용 조건이 재배포를 허용하지 않으므로 이 저장소에는 데이터를 포함하지 않습니다.
데이터 출처: F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context.
ACM Transactions on Interactive Intelligent Systems (TiiS) 5, 4, Article 19. DOI: 10.1145/2827872

## 실행 방법

프로젝트 폴더에서 실행합니다. 알고리즘과 실험은 파이썬 표준 라이브러리만 쓰고, 그래프를 그릴 때만 matplotlib이 필요합니다.

```
pip install matplotlib

python -m unittest discover -s tests -v      # 단위 테스트
python experiments/run_all.py                # 전체 실험 + 그래프 (결과: results/, figures/)
python experiments/run_all.py --quick        # 데이터 일부로 빠르게 동작 확인 (결과: results/quick/)
```

실험을 하나씩 돌릴 수도 있습니다.

```
python experiments/profile_data.py     # 데이터 확인
python experiments/exp_bloom.py        # Bloom Filter 실험
python experiments/exp_cms.py          # Count-Min Sketch 실험
python experiments/make_figures.py     # 그래프 생성
```

## 실험 구성

스트림은 `ratings.dat`에 기록된 순서 그대로 한 줄씩 읽습니다. 정답(ground truth)은 파이썬 `set`/`dict`로 따로 계산합니다.

**Bloom Filter** — 원소는 (사용자, 영화) 쌍입니다. 스트림의 앞 80%를 넣고 전체 스트림으로 질의합니다.
앞 80%는 True가 정답, 넣지 않은 뒤 20%는 False가 정답입니다.

| 실험 | 내용 | 결과 파일 |
|---|---|---|
| 기본 설정 | 목표 FPR 1%로 설계한 필터의 정확도·시간·메모리 | `bloom_default.csv`, `bloom_timing.csv`, `bloom_memory.csv` |
| 비트 수 스윕 | 원소당 비트 수 2~20 (해시 수는 크기마다 최적값) | `bloom_bits_sweep.csv` |
| 해시 수 스윕 | 원소당 10비트 고정, 해시 수 1~16 | `bloom_hash_sweep.csv` |
| 용량 초과 | 필터 크기 고정, 설계 용량의 4배까지 삽입 | `bloom_capacity.csv` |

**Count-Min Sketch** — 스트림 전체에서 영화별 평가 횟수를 추정합니다.

| 실험 | 내용 | 결과 파일 |
|---|---|---|
| 기본 설정 | epsilon=0.001, delta=0.01로 설계한 스케치의 정확도·시간·메모리 | `cms_default.csv`, `cms_timing.csv`, `cms_memory.csv`, `cms_per_key.csv` |
| width 스윕 | depth 4 고정, width 64~16,384 | `cms_width_sweep.csv` |
| depth 스윕 | width 1,024 고정, depth 1~8 | `cms_depth_sweep.csv` |
| 고정 예산 | 카운터 4,096개를 width x depth로 나누는 방식만 변경 | `cms_budget_sweep.csv` |
| 스트림 길이 | 표 크기 고정, 10만 건마다 오차 측정 | `cms_growth.csv` |

정확도 실험은 해시 seed를 바꿔 반복합니다. 해시 계산이 seed로 정해지므로 같은 데이터와 같은 seed에서는 정확도 수치가 다시 실행해도 같게 나옵니다.
처리 시간과 메모리 실측값은 실행 환경에 따라 달라지며, 측정한 환경은 `results/environment.json`에 기록됩니다.

## 구현 방식

- 알고리즘 로직은 파이썬 표준 라이브러리만으로 직접 구현했습니다.
- 해시 함수는 `hashlib`의 BLAKE2b를 사용하고, 해시 값으로 비트·카운터 위치를 정하는 부분은 직접 구현했습니다.
  - Bloom Filter: 해시를 한 번 계산해 얻은 두 값으로 k개 위치를 만드는 double hashing
  - Count-Min Sketch: 행마다 무작위 계수 (a, b)를 뽑아 `((a*x + b) mod p) mod w`로 위치 계산
- 비트 배열은 `bytearray`, 카운터 표는 `array('I')`(부호 없는 32비트 정수)를 사용합니다.
