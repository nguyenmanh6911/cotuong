"""Thực nghiệm đánh giá AI cờ tướng: Minimax / Alpha-Beta / MCTS+UCT.

Chạy từ thư mục gốc dự án:
    python experiments/run_experiments.py --quick     # chạy thử nhanh (vài phút)
    python experiments/run_experiments.py             # cấu hình mặc định
    python experiments/run_experiments.py --only c    # chỉ một nhóm thí nghiệm

Nhóm thí nghiệm (--only): ab, c, iters, rollout, mm
Kết quả CSV ghi vào thư mục results/.
"""
import argparse
import csv
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from game import CoTuongGame, RED, BLACK, EMPTY  # noqa: E402
from ai.minimax import find_best_move  # noqa: E402
from ai.mcts import mcts_best_move  # noqa: E402

RESULTS = os.path.join(ROOT, "results")
MAX_PLIES = 120  # quá giới hạn -> xử hòa (tránh ván quá dài)


# ---------------------------------------------------------------------------
# Các "người chơi" AI: mỗi hàm nhận game, trả dict {move, nodes, time, W, N}
# ---------------------------------------------------------------------------
def make_player(spec):
    kind = spec["kind"]
    if kind == "minimax":
        def play(game):
            r = find_best_move(game, depth=spec["depth"],
                               use_pruning=spec.get("pruning", True),
                               return_stats=True, quiescence_depth=spec.get("q", 0))
            return {"move": r["move"], "nodes": r["nodes"], "time": r["time"], "W": 0, "N": 0}
        return play
    if kind == "mcts":
        def play(game):
            r = mcts_best_move(game, iterations=spec["iters"], c=spec["c"],
                               rollout_type=spec.get("rollout", "random"), return_stats=True)
            return {"move": r["move"], "nodes": r["root_N"], "time": r["time"],
                    "W": r["W"], "N": r["N"]}
        return play
    if kind == "random":
        def play(game):
            return {"move": random.choice(game.legal_moves()), "nodes": 0, "time": 0.0, "W": 0, "N": 0}
        return play
    raise ValueError(kind)


def play_game(spec_red, spec_black, seed, max_plies=MAX_PLIES):
    """Một ván; trả (winner, plies, stats từng bên)."""
    random.seed(seed)
    players = {RED: make_player(spec_red), BLACK: make_player(spec_black)}
    stats = {RED: {"moves": 0, "time": 0.0, "nodes": 0, "W": 0.0, "N": 0},
             BLACK: {"moves": 0, "time": 0.0, "nodes": 0, "W": 0.0, "N": 0}}
    game = CoTuongGame()
    for ply in range(max_plies):
        moves = game.legal_moves()
        outcome = game.outcome(moves)
        if outcome is not None:
            return outcome, ply, stats
        side = game.current_player
        r = players[side](game)
        s = stats[side]
        s["moves"] += 1
        s["time"] += r["time"]
        s["nodes"] += r["nodes"]
        s["W"] += r["W"]
        s["N"] += r["N"]
        game = game._after(r["move"])
    return EMPTY, max_plies, stats  # hết giới hạn -> hòa


def _job(args):
    spec_a, spec_b, a_is_red, seed = args
    red, black = (spec_a, spec_b) if a_is_red else (spec_b, spec_a)
    winner, plies, st = play_game(red, black, seed)
    a_side = RED if a_is_red else BLACK
    res = "win" if winner == a_side else ("draw" if winner == EMPTY else "loss")
    sa, sb = st[a_side], st[-a_side]
    return {"result": res, "plies": plies, "a_first": int(a_is_red),
            "a_time_per_move": sa["time"] / max(sa["moves"], 1),
            "a_nodes_per_move": sa["nodes"] / max(sa["moves"], 1),
            "a_W": sa["W"], "a_N": sa["N"],
            "b_time_per_move": sb["time"] / max(sb["moves"], 1)}


def match(spec_a, spec_b, games, workers, seed0=0):
    """A đấu B, luân phiên bên đi trước (đỏ đi trước). Trả list kết quả từng ván."""
    jobs = [(spec_a, spec_b, g % 2 == 0, seed0 + g) for g in range(games)]
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            return list(ex.map(_job, jobs))
    return [_job(j) for j in jobs]


def summarize(rows):
    n = len(rows)
    w = sum(r["result"] == "win" for r in rows)
    d = sum(r["result"] == "draw" for r in rows)
    l = n - w - d
    avg = lambda k: sum(r[k] for r in rows) / n
    N = sum(r["a_N"] for r in rows)
    return {"games": n, "wins": w, "draws": d, "losses": l,
            "win_rate": w / n, "score_rate": (w + 0.5 * d) / n,
            "avg_plies": avg("plies"), "time_per_move": avg("a_time_per_move"),
            "nodes_per_move": avg("a_nodes_per_move"),
            "W_over_N": (sum(r["a_W"] for r in rows) / N) if N else 0.0,
            "N_total": N}


def write_csv(name, header, rows):
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=header)
        wr.writeheader()
        wr.writerows(rows)
    print("  -> ghi", path, flush=True)


def load_done(name, keys):
    """Đọc CSV đã có (nếu có) để chạy tiếp từ chỗ dừng. Trả (rows, tập khóa đã xong)."""
    path = os.path.join(RESULTS, name)
    if not os.path.exists(path):
        return [], set()
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows, {tuple(str(r[k]) for k in keys) for r in rows}


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ---------------------------------------------------------------------------
# Thí nghiệm
# ---------------------------------------------------------------------------
def exp_alphabeta(depths, positions):
    """Minimax thuần vs Alpha-Beta: số nút duyệt + thời gian, trên thế cờ khai cuộc
    và các thế giữa ván (sinh bằng cách đi ngẫu nhiên vài nước)."""
    rows = []
    rng = random.Random(123)
    games = []
    for _ in range(positions):
        g = CoTuongGame()
        for _ in range(rng.choice([0, 4, 8, 12])):
            ms = g.legal_moves()
            if not ms or g.outcome(ms) is not None:
                break
            g = g._after(rng.choice(ms))
        games.append(g)
    for depth in depths:
        for pruning in (False, True):
            for ordering in (False, True):
                if not pruning and ordering:
                    continue  # sắp xếp nước chỉ có ý nghĩa khi cắt tỉa
                nodes = secs = 0
                for g in games:
                    r = find_best_move(g, depth=depth, use_pruning=pruning,
                                       use_ordering=ordering, return_stats=True)
                    nodes += r["nodes"]
                    secs += r["time"]
                name = ("Minimax" if not pruning else
                        "AlphaBeta+ordering" if ordering else "AlphaBeta")
                rows.append({"algorithm": name, "depth": depth, "positions": len(games),
                             "avg_nodes": nodes / len(games), "avg_time": secs / len(games)})
                log(f"  {name} d={depth}: {nodes/len(games):.0f} nút, {secs/len(games):.3f}s")
    write_csv("alphabeta_vs_minimax.csv",
              ["algorithm", "depth", "positions", "avg_nodes", "avg_time"], rows)


def exp_c(cs, iters_list, games, workers, opponent):
    """Ảnh hưởng của c và số iteration lên tỷ lệ thắng (MCTS vs đối thủ cố định)."""
    rows, done = load_done("c_iterations.csv", ["c", "iterations", "games"])
    for c in cs:
        for it in iters_list:
            if (str(c), str(it), str(games)) in done:
                continue
            a = {"kind": "mcts", "iters": it, "c": c, "rollout": "random"}
            res = summarize(match(a, opponent, games, workers))
            rows.append({"c": c, "iterations": it, **res})
            log(f"  c={c} iters={it}: W/D/L={res['wins']}/{res['draws']}/{res['losses']} "
                f"score={res['score_rate']:.2f}")
            write_csv("c_iterations.csv", list(rows[0].keys()), rows)  # lưu ngay


def exp_rollout(iters_list, games, workers, opponent, c):
    """Random vs Heuristic rollout (cùng số iteration) so với cùng một đối thủ."""
    rows, done = load_done("rollout_compare.csv", ["rollout", "iterations", "games"])
    for it in iters_list:
        for kind in ("random", "heuristic"):
            if (kind, str(it), str(games)) in done:
                continue
            a = {"kind": "mcts", "iters": it, "c": c, "rollout": kind}
            res = summarize(match(a, opponent, games, workers))
            rows.append({"rollout": kind, "iterations": it, **res})
            log(f"  {kind} iters={it}: W/D/L={res['wins']}/{res['draws']}/{res['losses']} "
                f"score={res['score_rate']:.2f} {res['time_per_move']:.2f}s/nước")
            write_csv("rollout_compare.csv", list(rows[0].keys()), rows)


def exp_head_to_head(games, workers, iters, c):
    """Đấu trực tiếp các cặp AI (Minimax, Alpha-Beta, MCTS), đổi bên đi trước."""
    mm2 = {"kind": "minimax", "depth": 2, "pruning": False}
    ab1 = {"kind": "minimax", "depth": 1, "pruning": True}
    ab2 = {"kind": "minimax", "depth": 2, "pruning": True}
    mc = {"kind": "mcts", "iters": iters, "c": c, "rollout": "random"}
    rnd = {"kind": "random"}
    pairs = [("AlphaBeta(d2) vs Random", ab2, rnd), ("MCTS vs Random", mc, rnd),
             ("AlphaBeta(d2) vs Minimax(d2)", ab2, mm2), ("MCTS vs AlphaBeta(d1)", mc, ab1),
             ("MCTS vs AlphaBeta(d2)", mc, ab2)]
    rows, done = load_done("head_to_head.csv", ["match", "games"])
    for name, a, b in pairs:
        if (name, str(games)) in done:
            continue
        res = summarize(match(a, b, games, workers))
        rows.append({"match": name, **res})
        log(f"  {name}: W/D/L={res['wins']}/{res['draws']}/{res['losses']} score={res['score_rate']:.2f}")
        write_csv("head_to_head.csv", list(rows[0].keys()), rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="cấu hình nhỏ để chạy thử")
    ap.add_argument("--only", choices=["ab", "c", "rollout", "mm"], action="append")
    ap.add_argument("--games", type=int, default=50, help="số ván mỗi cấu hình (>=50)")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--iters", type=int, nargs="+", default=[25, 50, 100, 200])
    ap.add_argument("--rollout-iters", type=int, nargs="+", default=[25, 50])
    ap.add_argument("--rollout-games", type=int, default=None)
    ap.add_argument("--opp-depth", type=int, default=1,
                    help="độ sâu Alpha-Beta làm đối thủ cố định cho MCTS (khảo sát c, rollout)")
    ap.add_argument("--c-best", type=float, default=1.4)
    args = ap.parse_args()

    if args.quick:
        args.games, args.iters, args.rollout_iters = 4, [25, 50], [25]
    rg = args.rollout_games or args.games
    only = set(args.only or ["ab", "c", "rollout", "mm"])
    opponent = {"kind": "minimax", "depth": args.opp_depth, "pruning": True}
    log(f"workers={args.workers} games/cấu hình={args.games} đối thủ=AlphaBeta(d={args.opp_depth})")

    if "ab" in only:
        log("[1] Minimax vs Alpha-Beta")
        exp_alphabeta([1, 2] if args.quick else [1, 2, 3], 3 if args.quick else 10)
    if "c" in only:
        log("[2] Ảnh hưởng c và iterations")
        exp_c([0.5, 1.0, 1.4, 2.0], args.iters, args.games, args.workers, opponent)
    if "rollout" in only:
        log("[3] Random vs Heuristic rollout")
        exp_rollout(args.rollout_iters, rg, args.workers, opponent, args.c_best)
    if "mm" in only:
        log("[4] Đấu trực tiếp")
        exp_head_to_head(args.games, args.workers, args.iters[len(args.iters) // 2], args.c_best)
    log("Xong.")


if __name__ == "__main__":
    main()