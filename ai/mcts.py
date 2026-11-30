import math
import random
import time

from game import EMPTY
from ai.rollout import rollout, ROLLOUTS


class Node:
    def __init__(self, game, parent=None, move=None):
        self.game = game
        self.parent = parent
        self.move = move
        self.children = []
        self.moves = game.legal_moves()
        self.outcome = game.outcome(self.moves)  # None nếu chưa kết thúc
        self.untried = list(self.moves) if self.outcome is None else []
        random.shuffle(self.untried)
        self.N = 0
        self.W = 0.0

    # UCT = W/N (khai thác) + c * sqrt(ln N_cha / N) (khám phá)
    def uct(self, c):
        return (self.W / self.N
                + c * math.sqrt(math.log(self.parent.N) / self.N))


def mcts_best_move(game, iterations=300, time_limit=None, c=1.41,
                   rollout_type=None, return_stats=False):
    """MCTS + UCT.

    rollout_type: None -> rollout mặc định cũ (ăn quân ưu tiên);
                  "random" / "heuristic" -> chiến lược dùng cho thực nghiệm.
    return_stats=True -> trả dict gồm move, W, N, W/N của nước chọn, thời gian...
    """
    start = time.perf_counter()
    rollout_fn = rollout if rollout_type is None else ROLLOUTS[rollout_type]
    root = Node(game)

    def pack(move, iters):
        if not return_stats:
            return move
        ch = next((x for x in root.children if x.move == move), None)
        return {
            "move": move,
            "iterations": iters,
            "N": ch.N if ch else 0,
            "W": ch.W if ch else 0.0,
            "W_over_N": (ch.W / ch.N) if ch and ch.N else 0.0,
            "root_N": root.N,
            "time": time.perf_counter() - start,
            "children": {(x.move.src, x.move.dst): (x.N, x.W) for x in root.children},
        }

    if not root.moves:
        return pack(None, 0)
    if len(root.moves) == 1:
        return pack(root.moves[0], 0)

    deadline = None if time_limit is None else start + time_limit
    i = 0
    while i < iterations if deadline is None else time.perf_counter() < deadline:
        i += 1
        # 1. Selection
        node = root
        while not node.untried and node.children:
            node = max(node.children, key=lambda ch: ch.uct(c))

        # 2. Expansion
        if node.untried:
            move = node.untried.pop()
            child = Node(node.game._after(move), node, move)
            node.children.append(child)
            node = child

        # 3. Simulation
        result = node.outcome if node.outcome is not None else rollout_fn(node.game)

        # 4. Backpropagation
        while node is not None:
            node.N += 1
            mover = -node.game.current_player
            node.W += 0.5 if result == EMPTY else (1.0 if result == mover else 0.0)
            node = node.parent

    for ch in root.children:
        if ch.outcome == game.current_player:
            return pack(ch.move, i)
    # chọn theo N lớn nhất (robust child), không chọn theo W/N
    return pack(max(root.children, key=lambda ch: ch.N).move, i)