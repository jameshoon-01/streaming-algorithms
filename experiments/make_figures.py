"""결과 CSV(results/)로 보고서용 그래프(figures/)를 만든다.

    python experiments/make_figures.py

그래프 규칙: 한 그래프에 y축은 하나만 쓴다(단위가 다른 값은 칸을 나눈다).
실측값은 파란 점, 이론값·기준선은 회색 선으로 그린다. seed를 바꿔 반복한 실험은
평균을 점으로, 최소~최대를 세로선으로 표시한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 폴더를 import 경로에 추가

import csv
import json
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")  # 화면 없이 파일로만 저장한다
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter, NullLocator

from experiments.common import ROOT, Settings, configure, log

# 색: 글자는 검정/회색 계열만 쓰고, 색은 데이터 표시에만 쓴다
SURFACE = "#ffffff"
INK = "#191919"            # 제목, 값 라벨
INK_SECONDARY = "#666666"  # 축 글자, 이론값·기준선
GRID = "#e7e7e7"
AXIS = "#c2c2c2"           # 축선, 강조하지 않는 막대
BLUE = "#257de0"           # 실측값, 강조하는 막대
ORANGE = "#f47230"         # 두 번째 계열
BAND_BLUES = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]  # 순서가 있는 구간(연한 색 -> 진한 색)
# 한글을 그릴 수 있는 글꼴 후보(Windows, macOS, Linux 순). 설치된 것 중 앞에 있는 것을 쓴다.
KOREAN_FONTS = ["Malgun Gothic", "Gulim", "AppleGothic", "Apple SD Gothic Neo",
                "NanumGothic", "NanumBarunGothic", "Noto Sans CJK KR", "Noto Sans KR"]


def apply_style():
    """그래프 공통 모양을 정한다. 한글 글꼴을 찾지 못하면 False를 돌려준다."""
    installed = {font.name for font in font_manager.fontManager.ttflist}
    korean = [name for name in KOREAN_FONTS if name in installed]
    if not korean:
        return False
    plt.rcParams["font.family"] = korean[0]
    plt.rcParams.update({
        "axes.unicode_minus": False,
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": AXIS, "axes.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "axes.axisbelow": True,
        "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-",
        "xtick.color": INK_SECONDARY, "ytick.color": INK_SECONDARY,
        "xtick.major.size": 3, "ytick.major.size": 3,
        "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
        "axes.labelcolor": INK_SECONDARY, "axes.labelsize": 9,
        "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlecolor": INK,
        "axes.titlelocation": "left", "axes.titlepad": 10,
        "legend.frameon": False, "legend.fontsize": 8.5,
        "lines.linewidth": 2, "lines.markersize": 7,
        "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
        "savefig.dpi": 200, "savefig.bbox": "tight", "savefig.pad_inches": 0.15,
    })
    return True


# ---------------------------------------------------------------- 도우미

def read_rows(filename):
    with open(Settings.results_dir / filename, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def summarize(rows, key, value):
    """rows를 key 값별로 묶어 value의 평균, 최소, 최대를 낸다(seed 반복 결과를 한 점으로 만든다)."""
    groups = defaultdict(list)
    for row in rows:
        groups[float(row[key])].append(float(row[value]))
    keys = sorted(groups)
    mean = [sum(groups[k]) / len(groups[k]) for k in keys]
    return keys, mean, [min(groups[k]) for k in keys], [max(groups[k]) for k in keys]


def plot_measured(ax, x, mean, low=None, high=None, color=BLUE, label=None, line=False):
    """실측값: 점(흰 테두리)과, 반복 실행의 최소~최대를 잇는 세로선."""
    if low is not None:
        ax.vlines(x, low, high, color=color, linewidth=1.5, zorder=3)
    ax.plot(x, mean, linestyle="-" if line else "none", marker="o", color=color,
            markeredgecolor=SURFACE, markeredgewidth=1.5, label=label, zorder=4)


def plot_reference(ax, x, y, label=None):
    """이론값: 회색 선."""
    ax.plot(x, y, color=INK_SECONDARY, linewidth=1.5, label=label, zorder=2)


def note(ax, x, y, text, dx=6, dy=6, ha="left", va="bottom"):
    """점 옆에 붙이는 값 라벨(필요한 점에만 쓴다)."""
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points",
                fontsize=8.5, color=INK, ha=ha, va=va, zorder=5)


def percent(value, _position=None):
    if value <= 0:
        return "0%"
    scaled = value * 100
    if scaled >= 10:
        return f"{scaled:,.0f}%"
    return f"{scaled:.3g}%"


def number(value, _position=None):
    """축 눈금·값 라벨용 숫자 표기: 100 이상은 정수(천 단위 쉼표), 그보다 작으면 유효숫자 2자리."""
    return f"{value:,.0f}" if value >= 100 else f"{value:.2g}"


def human_bytes(size):
    """바이트를 읽기 쉬운 단위로(1KB = 1,000바이트)."""
    if size >= 1e6:
        return f"{size / 1e6:.3g}MB"
    return f"{size / 1e3:.3g}KB"


def bar_chart(ax, labels, values, emphasized, value_text):
    """가로 막대 그래프. 강조할 막대만 파란색, 나머지는 회색. 값은 막대 끝에 적는다."""
    ax.set_ylim(len(values) - 0.5, -0.5)  # 첫 항목이 위로 오게
    ax.set_xlim(0, max(values) * 1.22)
    ax.set_yticks(range(len(values)))
    ax.set_yticklabels(labels)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.figure.canvas.draw()  # 축 범위를 확정한 뒤 화면 좌표 -> 데이터 좌표 비율을 구한다
    (x0, y0), (x1, y1) = ax.transData.inverted().transform([(0, 0), (1, 1)])
    unit_x, unit_y = abs(x1 - x0), abs(y1 - y0)  # 1픽셀의 데이터 길이
    radius, thickness = 4 * unit_x, min(0.42, 22 * unit_y)  # 모서리 반지름 4픽셀, 막대 두께는 22픽셀 이하
    for position, value in enumerate(values):
        color = BLUE if labels[position] in emphasized else AXIS
        # 끝만 둥근 막대: 둥근 사각형을 왼쪽 축 밖에서 시작해 왼쪽 모서리는 잘려 보이지 않게 한다
        ax.add_patch(FancyBboxPatch(
            (-4 * radius, position - thickness / 2), value + 4 * radius, thickness,
            boxstyle=f"round,pad=0,rounding_size={radius}", mutation_aspect=unit_y / unit_x,
            facecolor=color, edgecolor="none", zorder=3))
        ax.annotate(value_text(value), (value, position), xytext=(5, 0), textcoords="offset points",
                    fontsize=8.5, color=INK, va="center", zorder=5)


def save(fig, name):
    Settings.figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(Settings.figures_dir / name)
    plt.close(fig)
    log(f"  저장: {(Settings.figures_dir / name).relative_to(ROOT)}")


# ---------------------------------------------------------------- 그래프

def figure_data_distribution():
    rows = read_rows("movie_counts.csv")
    ranks = [int(row["rank"]) for row in rows]
    counts = [int(row["count"]) for row in rows]
    middle = len(rows) // 2
    once = sum(1 for count in counts if count == 1)

    fig, ax = plt.subplots(figsize=(6.0, 3.5))
    ax.plot(ranks, counts, color=BLUE)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.xaxis.set_major_formatter(FuncFormatter(number))
    ax.yaxis.set_major_formatter(FuncFormatter(number))
    ax.set_title("영화별 평가 횟수 (많이 평가된 순)")
    ax.set_xlabel("순위 (로그 눈금)")
    ax.set_ylabel("평가 횟수 (로그 눈금)")
    for index, text, offset in [
        (0, f"1위 {rows[0]['title']}: {counts[0]:,}회", (6, 8)),
        (middle, f"가운데 순위({ranks[middle]:,}위): {counts[middle]:,}회", (-8, -14)),
        (len(rows) - 1, f"1회만 평가된 영화 {once}편", (-8, 6)),
    ]:
        ax.plot([ranks[index]], [counts[index]], marker="o", color=BLUE, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=4)
        note(ax, ranks[index], counts[index], text, dx=offset[0], dy=offset[1],
             ha="left" if offset[0] > 0 else "right", va="bottom")
    ax.set_ylim(top=counts[0] * 3)
    save(fig, "fig01_data_distribution.png")


def figure_bloom_bits():
    rows = read_rows("bloom_bits_sweep.csv")
    x, mean, low, high = summarize(rows, "bits_per_item", "fpr")
    _, theory, _, _ = summarize(rows, "bits_per_item", "fpr_theory")
    _, hashes, _, _ = summarize(rows, "bits_per_item", "num_hashes")
    inserted = int(rows[0]["inserted"])
    floor = min(value for value in mean if value > 0) / 3
    low = [max(value, floor) for value in low]

    fig, ax = plt.subplots(figsize=(6.4, 3.7))
    plot_reference(ax, x, theory, "이론값")
    plot_measured(ax, x, mean, low, high, label="실측 (반복 평균, 세로선은 최소~최대)")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(percent))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_xticks(x)
    ax.set_xticklabels([f"{bits:g}\nk={k:g}\n{human_bytes(bits * inserted / 8)}" for bits, k in zip(x, hashes)])
    ax.set_xlabel("원소당 비트 수 / 그 크기에서의 최적 해시 수 k / 필터 크기")
    ax.set_ylabel("거짓 양성률 (로그 눈금)")
    ax.set_title("Bloom Filter: 원소당 비트 수와 거짓 양성률")
    ax.legend(loc="upper right")
    for index in (0, len(x) // 2, len(x) - 1):
        note(ax, x[index], mean[index], percent(mean[index]), dx=7, dy=4)
    save(fig, "fig02_bloom_fpr_vs_bits.png")


def figure_bloom_hashes():
    rows = read_rows("bloom_hash_sweep.csv")
    x, mean, low, high = summarize(rows, "num_hashes", "fpr")
    _, theory, _, _ = summarize(rows, "num_hashes", "fpr_theory")
    _, seconds, seconds_low, seconds_high = summarize(rows, "num_hashes", "insert_seconds")
    inserted = int(rows[0]["inserted"])
    best = min(range(len(x)), key=lambda index: mean[index])

    fig, (left, right) = plt.subplots(1, 2, figsize=(7.4, 3.3), gridspec_kw={"wspace": 0.32})
    plot_reference(left, x, theory, "이론값")
    plot_measured(left, x, mean, low, high, label="실측")
    left.yaxis.set_major_formatter(FuncFormatter(percent))
    left.set_ylim(0, max(high) * 1.12)
    left.set_xticks(x[::3] if len(x) > 8 else x)
    left.set_xlabel("해시 수 k")
    left.set_ylabel("거짓 양성률")
    left.set_title("해시 수와 거짓 양성률 (원소당 10비트 고정)")
    left.legend(loc="upper center")
    note(left, x[best], mean[best], f"최소: k={x[best]:g}, {percent(mean[best])}", dx=0, dy=20, ha="center", va="bottom")
    note(left, x[0], mean[0], percent(mean[0]), dx=7, dy=0, va="center")
    note(left, x[-1], mean[-1], percent(mean[-1]), dx=-7, dy=6, ha="right")

    plot_measured(right, x, seconds, seconds_low, seconds_high, line=True)
    right.set_ylim(0, max(seconds_high) * 1.15)
    right.set_xticks(x[::3] if len(x) > 8 else x)
    right.set_xlabel("해시 수 k")
    right.set_ylabel("삽입에 걸린 시간 (초)")
    right.set_title(f"해시 수와 삽입 시간 ({inserted:,}건)")
    note(right, x[0], seconds[0], f"{seconds[0]:.2f}초", dx=6, dy=-12, va="top")
    note(right, x[-1], seconds[-1], f"{seconds[-1]:.2f}초", dx=-4, dy=8, ha="right")
    save(fig, "fig03_bloom_hash_sweep.png")


def figure_bloom_capacity():
    rows = read_rows("bloom_capacity.csv")
    x = [float(row["load"]) for row in rows]
    measured = [float(row["fpr"]) for row in rows]
    theory = [float(row["fpr_theory"]) for row in rows]
    design_items = int(rows[0]["design_items"])
    size = human_bytes(int(rows[0]["num_bits"]) / 8)

    fig, ax = plt.subplots(figsize=(6.0, 3.5))
    ax.axvline(1, color=AXIS, linewidth=1, zorder=1)
    ax.annotate("설계 용량", (1, max(measured)), xytext=(4, -2), textcoords="offset points",
                fontsize=8.5, color=INK_SECONDARY, va="top")
    plot_reference(ax, x, theory, "이론값")
    plot_measured(ax, x, measured, label="실측")
    ax.yaxis.set_major_formatter(FuncFormatter(percent))
    ax.set_ylim(0, max(measured) * 1.1)
    ax.set_xlabel(f"삽입한 원소 수 / 설계 용량({design_items:,}개)")
    ax.set_ylabel("거짓 양성률")
    ax.set_title(f"Bloom Filter: 크기({size})를 고정하고 원소를 계속 넣을 때")
    ax.legend(loc="lower right")
    for target in (1, 2, 4):
        index = min(range(len(x)), key=lambda i: abs(x[i] - target))
        note(ax, x[index], measured[index], f"{x[index]:g}배: {percent(measured[index])}", dx=-8, dy=6, ha="right")
    save(fig, "fig04_bloom_capacity.png")


def width_axis(ax, widths, bytes_per_width):
    ax.set_xscale("log", base=2)
    shown = widths[::2]
    ax.set_xticks(shown)
    ax.set_xticklabels([f"{width:,.0f}\n{human_bytes(width * bytes_per_width)}" for width in shown])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xlabel("width (아래 줄: 표 크기)")


def figure_cms_width():
    rows = read_rows("cms_width_sweep.csv")
    depth = int(rows[0]["depth"])
    bytes_per_width = int(rows[0]["size_bytes"]) / int(rows[0]["width"])
    widths, mean, low, high = summarize(rows, "width", "mean_abs_error")
    dense = next(int(row["bytes"]) for row in read_rows("cms_memory.csv") if row["structure"] == "dense_array")
    floor = min(value for value in mean if value > 0) / 3

    fig, (left, right) = plt.subplots(1, 2, figsize=(7.6, 3.5), gridspec_kw={"wspace": 0.42})
    left.axvline(dense / bytes_per_width, color=AXIS, linewidth=1, zorder=1)
    left.annotate(f"정확한 배열({human_bytes(dense)})과\n같은 메모리", (dense / bytes_per_width, max(mean)),
                  xytext=(5, 0), textcoords="offset points", fontsize=8.5, color=INK_SECONDARY, va="top")
    plot_measured(left, widths, mean, [max(v, floor) for v in low], high, line=True)
    left.set_yscale("log")
    left.set_ylim(bottom=floor * 0.6)
    left.yaxis.set_major_formatter(FuncFormatter(number))
    left.yaxis.set_minor_locator(NullLocator())
    width_axis(left, widths, bytes_per_width)
    left.set_ylabel("평균 절대오차 (로그 눈금)")
    left.set_title(f"width와 평균 절대오차 (depth={depth})")
    for index in (0, len(widths) - 1):
        note(left, widths[index], mean[index], number(mean[index]), dx=7 if index == 0 else -7, dy=4,
             ha="left" if index == 0 else "right")

    bands = [column[len("rel_error_"):] for column in rows[0] if column.startswith("rel_error_")]
    for band, color in zip(bands, BAND_BLUES):
        band_rows = [row for row in rows if row[f"rel_error_{band}"] != ""]
        x, band_mean, _, _ = summarize(band_rows, "width", f"rel_error_{band}")
        points = [(w, v) for w, v in zip(x, band_mean) if v > 0]  # 로그 눈금에는 0을 그릴 수 없어 제외한다
        right.plot([w for w, _ in points], [v for _, v in points], marker="o", color=color,
                   markeredgecolor=SURFACE, markeredgewidth=1.5, label=band.replace("-", "~") + "회")
    right.set_yscale("log")
    right.yaxis.set_major_formatter(FuncFormatter(number))
    right.yaxis.set_minor_locator(NullLocator())
    width_axis(right, widths, bytes_per_width)
    right.set_ylabel("평균 상대오차 = 오차 / 실제 횟수 (로그 눈금)")
    right.set_title("실제 횟수 구간별 상대오차 (1 = 100%)")
    right.legend(title="실제 평가 횟수", title_fontsize=8.5, loc="lower left")
    save(fig, "fig05_cms_width_sweep.png")


def figure_cms_depth():
    fixed_width = read_rows("cms_depth_sweep.csv")
    budget = read_rows("cms_budget_sweep.csv")
    depths, mean, low, high = summarize(fixed_width, "depth", "mean_abs_error")
    _, seconds, seconds_low, seconds_high = summarize(fixed_width, "depth", "update_seconds")
    budget_depths, budget_mean, budget_low, budget_high = summarize(budget, "depth", "mean_abs_error")
    width = int(fixed_width[0]["width"])
    counters = int(budget[0]["counters"])
    with open(Settings.results_dir / "data_profile.json", "r", encoding="utf-8") as f:
        events = int(json.load(f)["events"])

    fig, axes = plt.subplots(1, 3, figsize=(7.6, 3.1), gridspec_kw={"wspace": 0.42})
    first, second, third = axes
    plot_measured(first, depths, mean, low, high, line=True)
    first.set_ylim(0, max(high) * 1.12)
    first.set_xticks(depths)
    first.set_xlabel("depth")
    first.set_ylabel("평균 절대오차")
    first.set_title(f"width={width:,} 고정\n(depth만큼 메모리 증가)")
    note(first, depths[0], mean[0], f"{mean[0]:,.0f}", dx=7, dy=-2, va="center")
    note(first, depths[-1], mean[-1], f"{mean[-1]:,.0f}", dx=-2, dy=8, ha="right")

    positions = list(range(len(budget_depths)))
    plot_measured(second, positions, budget_mean, budget_low, budget_high, line=True)
    second.set_ylim(0, max(budget_high) * 1.12)
    second.set_xticks(positions)
    second.set_xticklabels([f"{depth:g}\n{counters / depth:,.0f}" for depth in budget_depths])
    second.set_xlabel("depth (아래 줄: width)")
    second.set_title(f"카운터 {counters:,}개 고정\n(메모리 동일)")
    best = min(positions, key=lambda index: budget_mean[index])
    note(second, positions[best], budget_mean[best], f"최소 {budget_mean[best]:,.0f}", dx=6, dy=-12, va="top")
    note(second, positions[-1], budget_mean[-1], f"{budget_mean[-1]:,.0f}", dx=-7, dy=0, ha="right", va="center")

    plot_measured(third, depths, seconds, seconds_low, seconds_high, line=True)
    third.set_ylim(0, max(seconds_high) * 1.12)
    third.set_xticks(depths)
    third.set_xlabel("depth")
    third.set_ylabel("갱신에 걸린 시간 (초)")
    third.set_title(f"width={width:,} 고정\n({events:,}건 갱신 시간)")
    note(third, depths[0], seconds[0], f"{seconds[0]:.2f}초", dx=7, dy=-4, va="top")
    note(third, depths[-1], seconds[-1], f"{seconds[-1]:.2f}초", dx=-4, dy=8, ha="right")
    save(fig, "fig06_cms_depth.png")


def figure_cms_per_key():
    rows = read_rows("cms_per_key.csv")
    configs = []
    for row in rows:
        if row["config"] not in configs:
            configs.append(row["config"])
    configs.sort(key=lambda name: int(next(r["width"] for r in rows if r["config"] == name)))
    highest = max(max(int(row["true_count"]), int(row["estimate"])) for row in rows) * 1.5

    fig, axes = plt.subplots(1, len(configs), figsize=(7.4, 3.6), sharex=True, sharey=True, gridspec_kw={"wspace": 0.12})
    for ax, config in zip(axes, configs):
        selected = [row for row in rows if row["config"] == config]
        truth = [int(row["true_count"]) for row in selected]
        estimate = [int(row["estimate"]) for row in selected]
        width, depth = int(selected[0]["width"]), int(selected[0]["depth"])
        exact = sum(1 for t, e in zip(truth, estimate) if t == e) / len(truth)
        ax.plot([1, highest], [1, highest], color=INK_SECONDARY, linewidth=1.2, zorder=2)
        ax.scatter(truth, estimate, s=9, color=BLUE, alpha=0.35, linewidths=0, zorder=3)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(0.8, highest)
        ax.set_ylim(0.8, highest)
        ax.xaxis.set_major_formatter(FuncFormatter(number))
        ax.yaxis.set_major_formatter(FuncFormatter(number))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xlabel("실제 평가 횟수 (로그 눈금)")
        ax.set_title(f"w={width:,}, d={depth} ({human_bytes(width * depth * 4)})\n정확히 맞힌 영화 {exact:.0%}")
        ax.annotate("대각선: 추정값 = 실제값", (4, 4), xytext=(8, -6), textcoords="offset points",
                    fontsize=8.5, color=INK_SECONDARY, ha="left", va="top")
    axes[0].set_ylabel("추정값 (로그 눈금)")
    save(fig, "fig07_cms_estimate_vs_true.png")


def figure_cms_growth():
    rows = read_rows("cms_growth.csv")
    x = [int(row["events"]) for row in rows]
    y = [float(row["mean_abs_error"]) for row in rows]
    width, depth = int(rows[0]["width"]), int(rows[0]["depth"])

    fig, ax = plt.subplots(figsize=(6.0, 3.3))
    plot_measured(ax, x, y, line=True)
    ax.set_ylim(0, max(y) * 1.15)
    ax.set_xlim(0, max(x) * 1.06)
    ax.xaxis.set_major_formatter(FuncFormatter(number))
    ax.set_xlabel("처리한 이벤트 수")
    ax.set_ylabel("평균 절대오차")
    ax.set_title(f"Count-Min Sketch: 표 크기(w={width:,}, d={depth})를 고정하고 스트림이 길어질 때")
    note(ax, x[0], y[0], f"{y[0]:,.0f}", dx=0, dy=9, ha="center")
    note(ax, x[-1], y[-1], f"{y[-1]:,.0f}", dx=-4, dy=8, ha="right")
    save(fig, "fig08_cms_growth.png")


def figure_memory():
    bloom = {row["structure"]: int(row["bytes"]) for row in read_rows("bloom_memory.csv")}
    cms = {row["structure"]: int(row["bytes"]) for row in read_rows("cms_memory.csv")}
    names = {
        "exact_set": "정확한 집합\n(파이썬 set)", "dense_bitmap": "비트맵\n(쌍마다 1비트)", "bloom_filter": "Bloom Filter",
        "exact_dict": "정확한 횟수\n(파이썬 dict)", "count_min_sketch": "Count-Min Sketch", "dense_array": "카운터 배열\n(영화 ID = 위치)",
    }
    fig, (left, right) = plt.subplots(1, 2, figsize=(7.6, 2.7), gridspec_kw={"wspace": 0.75})
    for ax, sizes, sketch, unit, title in [
        (left, bloom, "bloom_filter", 1e6, "쌍 포함 여부 판정에 쓰는 메모리 (MB)"),
        (right, cms, "count_min_sketch", 1e3, "영화별 횟수 집계에 쓰는 메모리 (KB)"),
    ]:
        order = sorted(sizes, key=sizes.get, reverse=True)
        bar_chart(ax, [names[key] for key in order], [sizes[key] / unit for key in order],
                  emphasized={names[sketch]}, value_text=lambda value: f"{value:,.3g}")
        ax.set_title(title)
    save(fig, "fig09_memory.png")


def figure_throughput():
    bloom = {row["operation"]: int(row["algorithm_events_per_second"]) for row in read_rows("bloom_timing.csv")}
    cms = {row["operation"]: int(row["algorithm_events_per_second"]) for row in read_rows("cms_timing.csv")}
    names = {
        "bloom_insert": "Bloom Filter 삽입", "bloom_query": "Bloom Filter 질의",
        "exact_set_insert": "set 삽입", "exact_set_query": "set 질의",
        "cms_update": "Count-Min Sketch 갱신", "cms_estimate": "Count-Min Sketch 추정",
        "exact_dict_update": "dict 갱신", "exact_dict_lookup": "dict 조회",
    }
    fig, (left, right) = plt.subplots(1, 2, figsize=(7.6, 2.9), gridspec_kw={"wspace": 0.8})
    for ax, speeds, sketch_ops, title in [
        (left, bloom, ("bloom_insert", "bloom_query"), "처리량: Bloom Filter와 set (만 건/초)"),
        (right, cms, ("cms_update", "cms_estimate"), "처리량: Count-Min Sketch와 dict (만 건/초)"),
    ]:
        order = list(speeds)
        bar_chart(ax, [names[key] for key in order], [speeds[key] / 1e4 for key in order],
                  emphasized={names[key] for key in sketch_ops}, value_text=lambda value: f"{value:,.0f}")
        ax.set_title(title)
    save(fig, "fig10_throughput.png")


FIGURES = [
    ("movie_counts.csv", figure_data_distribution),
    ("bloom_bits_sweep.csv", figure_bloom_bits),
    ("bloom_hash_sweep.csv", figure_bloom_hashes),
    ("bloom_capacity.csv", figure_bloom_capacity),
    ("cms_width_sweep.csv", figure_cms_width),
    ("cms_budget_sweep.csv", figure_cms_depth),
    ("cms_per_key.csv", figure_cms_per_key),
    ("cms_growth.csv", figure_cms_growth),
    ("cms_memory.csv", figure_memory),
    ("cms_timing.csv", figure_throughput),
]


def main():
    if not apply_style():
        log("[그래프] 한글 글꼴을 찾지 못해 그래프를 만들지 않습니다. 찾는 글꼴: " + ", ".join(KOREAN_FONTS))
        return
    log("[그래프]")
    for required, draw in FIGURES:
        if (Settings.results_dir / required).exists():
            draw()
        else:
            log(f"  건너뜀: results/{required} 가 없습니다.")


if __name__ == "__main__":
    configure("그래프 생성")
    main()
