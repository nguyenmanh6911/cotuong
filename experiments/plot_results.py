"""Vẽ đồ thị từ các file CSV trong results/ (do run_experiments.py tạo).

    python experiments/plot_results.py
Ảnh xuất ra results/figures/*.png
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)


def read(name):
    path = os.path.join(RES, name)
    return pd.read_csv(path) if os.path.exists(path) else None


def wilson(k, n, z=1.96):
    """Khoảng tin cậy 95% (Wilson) cho tỷ lệ k/n."""
    if n == 0:
        return 0, 0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0, centre - half), min(1, centre + half)


def save(fig, name):
    path = os.path.join(FIG, name)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    print("  ->", path)


def plot_c_iterations():
    df = read("c_iterations.csv")
    if df is None:
        return
    for metric, label, fname in (("win_rate", "Tỷ lệ thắng", "c_iterations_winrate.png"),
                                 ("score_rate", "Tỷ lệ điểm (thắng + 0.5·hòa)", "c_iterations_score.png")):
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for c, g in df.groupby("c"):
            g = g.sort_values("iterations")
            ax.plot(g["iterations"], g[metric], marker="o", label=f"c = {c}")
        ax.set_xlabel("Số iteration MCTS mỗi nước đi")
        ax.set_ylabel(label)
        ax.set_title(f"{label} của MCTS+UCT theo số iteration và hằng số c")
        ax.set_ylim(-0.02, 1.02)
        ax.grid(alpha=0.3)
        ax.legend()
        save(fig, fname)


def plot_alphabeta():
    df = read("alphabeta_vs_minimax.csv")
    if df is None:
        return
    for col, label, fname in (("avg_nodes", "Số nút duyệt trung bình", "ab_nodes.png"),
                              ("avg_time", "Thời gian trung bình / nước (s)", "ab_time.png")):
        pv = df.pivot(index="depth", columns="algorithm", values=col)
        fig, ax = plt.subplots(figsize=(7, 4.5))
        pv.plot(kind="bar", ax=ax, logy=True, rot=0)
        ax.set_xlabel("Độ sâu tìm kiếm")
        ax.set_ylabel(label + " (log)")
        ax.set_title("Minimax vs Alpha-Beta: " + label.lower())
        ax.grid(alpha=0.3, axis="y")
        save(fig, fname)


def plot_rollout():
    df = read("rollout_compare.csv")
    if df is None:
        return
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    pv = df.pivot(index="iterations", columns="rollout", values="score_rate")
    pv.plot(kind="bar", ax=axes[0], rot=0)
    axes[0].set_title("Tỷ lệ điểm: Random vs Heuristic rollout")
    axes[0].set_ylabel("Tỷ lệ điểm"); axes[0].set_ylim(0, 1.05); axes[0].grid(alpha=0.3, axis="y")
    pv = df.pivot(index="iterations", columns="rollout", values="time_per_move")
    pv.plot(kind="bar", ax=axes[1], rot=0)
    axes[1].set_title("Thời gian / nước đi (s)"); axes[1].grid(alpha=0.3, axis="y")
    save(fig, "rollout_compare.png")


def plot_head_to_head():
    df = read("head_to_head.csv")
    if df is None:
        return
    fig, ax = plt.subplots(figsize=(9, 4.5))
    labels = df["match"].tolist()
    w, d, l = df["wins"] / df["games"], df["draws"] / df["games"], df["losses"] / df["games"]
    ax.barh(labels, w, color="#2e7d32", label="Thắng")
    ax.barh(labels, d, left=w, color="#9e9e9e", label="Hòa")
    ax.barh(labels, l, left=w + d, color="#c62828", label="Thua")
    ax.set_xlim(0, 1); ax.invert_yaxis()
    ax.set_title("Đấu trực tiếp (kết quả của bên đứng trước, luân phiên đi trước)")
    ax.legend(loc="lower right")
    save(fig, "head_to_head.png")


def make_tables():
    """Xuất bảng markdown để dán vào báo cáo."""
    out = []
    df = read("c_iterations.csv")
    if df is not None:
        out.append("### Bảng: c × iterations (thắng/hòa/thua; tỷ lệ thắng [CI 95%])\n")
        out.append("| c | iterations | T/H/B | Tỷ lệ thắng [CI95%] | Điểm | s/nước | W/N gốc | N tổng |")
        out.append("|---|---|---|---|---|---|---|---|")
        for _, r in df.sort_values(["c", "iterations"]).iterrows():
            lo, hi = wilson(r.wins, r.games)
            out.append(f"| {r.c} | {int(r.iterations)} | {int(r.wins)}/{int(r.draws)}/{int(r.losses)} | "
                       f"{r.win_rate:.2f} [{lo:.2f}; {hi:.2f}] | {r.score_rate:.2f} | "
                       f"{r.time_per_move:.3f} | {r.W_over_N:.2f} | {int(r.N_total)} |")
        out.append("")
    for name, title, key in (("rollout_compare.csv", "Random vs Heuristic rollout", "rollout"),
                             ("head_to_head.csv", "Đấu trực tiếp", "match")):
        df = read(name)
        if df is None:
            continue
        out.append(f"### Bảng: {title}\n")
        out.append(f"| {key} | iters | ván | T/H/B | Tỷ lệ thắng | Điểm | s/nước |")
        out.append("|---|---|---|---|---|---|---|")
        for _, r in df.iterrows():
            it = int(r.iterations) if "iterations" in df else "-"
            out.append(f"| {r[key]} | {it} | {int(r.games)} | {int(r.wins)}/{int(r.draws)}/{int(r.losses)} | "
                       f"{r.win_rate:.2f} | {r.score_rate:.2f} | {r.time_per_move:.3f} |")
        out.append("")
    df = read("alphabeta_vs_minimax.csv")
    if df is not None:
        out.append("### Bảng: Minimax vs Alpha-Beta\n")
        out.append("| Thuật toán | Độ sâu | Nút TB | Thời gian TB (s) |")
        out.append("|---|---|---|---|")
        for _, r in df.sort_values(["depth", "algorithm"]).iterrows():
            out.append(f"| {r.algorithm} | {int(r.depth)} | {r.avg_nodes:.0f} | {r.avg_time:.3f} |")
    path = os.path.join(RES, "tables.md")
    open(path, "w", encoding="utf-8").write("\n".join(out))
    print("  ->", path)


if __name__ == "__main__":
    plot_c_iterations()
    plot_alphabeta()
    plot_rollout()
    plot_head_to_head()
    make_tables()