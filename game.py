from dataclasses import dataclass

RED, BLACK, EMPTY = 1, -1, 0
VUA, SI, TUONG, MA, XE, PHAO, TOT = range(1, 8)
DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass(frozen=True, order=True)
class Move:
    src: tuple[int, int]  # ô nguồn
    dst: tuple[int, int]  # ô đích

def inside(row, col):
    return 0 <= row < 10 and 0 <= col < 9

def palace(row, col, player):
    return 3 <= col <= 5 and (7 <= row <= 9 if player == RED else 0 <= row <= 2)

def crossed_river(row, player):
    return row <= 4 if player == RED else row >= 5


class CoTuongGame:
    def __init__(self, board=None, current_player=RED):
        if current_player not in (RED, BLACK):
            raise ValueError("current_player must be RED or BLACK")
        if board is None:
            board = [[EMPTY] * 9 for _ in range(10)]
            back = (XE, MA, TUONG, SI, VUA, SI, TUONG, MA, XE)
            board[0] = [-piece for piece in back]
            board[9] = list(back)
            for row, player in ((2, BLACK), (7, RED)):
                for col in (1, 7):
                    board[row][col] = player * PHAO
            for row, player in ((3, BLACK), (6, RED)):
                for col in range(0, 9, 2):
                    board[row][col] = player * TOT
        if len(board) != 10:
            raise ValueError("The board must have 10 rows and 9 columns")
        for row in board:
            if len(row) != 9:
                raise ValueError("The board must have 10 rows and 9 columns")

        for row in board:
            for piece in row:
                if type(piece) is not int:
                    raise ValueError("Piece codes must be integers in [-7, 7]")
                if abs(piece) > TOT:
                    raise ValueError("Piece codes must be integers in [-7, 7]")
                
        self.board = []
        for row in board:
            copied_row = row.copy()
            self.board.append(copied_row)
        self.current_player = current_player
        self.history = (self.key(),)

    # lưu vị trí quân và bên đến lượt để nhận diện trạng thái lặp
    def key(self):
        pieces = []
        for row in self.board:
            for piece in row:
                pieces.append(piece)

        board_tuple = tuple(pieces)
        current_player = self.current_player
        state_key = (board_tuple, current_player)
        return state_key

    def clone(self):
        other = object.__new__(CoTuongGame)
        other.board = []
        for row in self.board:
            copied_row = row.copy()
            other.board.append(copied_row)
        other.current_player = self.current_player
        other.history = self.history
        return other

    # tạo trạng thái sau nước đi trên bản clone (chưa kiểm tra hợp lệ)
    def _after(self, move):
        child = self.clone()
        row, col = move.src
        nr, nc = move.dst
        child.board[nr][nc] = child.board[row][col]
        child.board[row][col] = EMPTY
        child.current_player = -self.current_player
        child.history += (child.key(),)
        return child

    # kiểm tra nước đi rồi trả trạng thái mới
    def play(self, move):
        moves = self.legal_moves()
        if self.outcome(moves) is not None or move not in moves:
            raise ValueError(f"Illegal move: {move}")
        return self._after(move)

    # tìm tọa độ tướng
    def king_square(self, player):
        target_piece = player * VUA

        for row in range(10):
            for col in range(9):
                if self.board[row][col] == target_piece:
                    return (row, col)
        return None

    # sinh nước đúng cách đi từng quân
    def pseudo_moves(self, player):
        for row in range(10):
            for col in range(9):
                piece = self.board[row][col]
                if piece * player <= 0:
                    continue
                kind = abs(piece)
                targets = []
                if kind in (XE, PHAO):
                    for dr, dc in DIRECTIONS:
                        nr, nc = row + dr, col + dc
                        screen = False  
                        while inside(nr, nc):
                            target = self.board[nr][nc]
                            if kind == XE:
                                if target * player <= 0:
                                    targets.append((nr, nc))
                                if target:
                                    break
                            elif not screen:
                                if not target:
                                    targets.append((nr, nc))
                                else:
                                    screen = True
                            elif target:
    
                                if target * player < 0:
                                    targets.append((nr, nc))
                                break
                            nr, nc = nr + dr, nc + dc
                elif kind == MA:
                    for dr, dc in ((2, 1), (2, -1), (-2, 1), (-2, -1),(1, 2), (-1, 2), (1, -2), (-1, -2)):
                        lr = row + (dr // 2 if abs(dr) == 2 else 0)
                        lc = col + (dc // 2 if abs(dc) == 2 else 0)
                        if inside(row + dr, col + dc) and not self.board[lr][lc]:
                            targets.append((row + dr, col + dc))
                elif kind == TUONG:
                    for dr, dc in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
                        nr, nc = row + dr, col + dc
                        if (inside(nr, nc) and not crossed_river(nr, player)
                                and not self.board[row + dr // 2][col + dc // 2]):
                            targets.append((nr, nc))
                elif kind == SI:
                    targets = [(row + dr, col + dc)
                               for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1))
                               if palace(row + dr, col + dc, player)]
                elif kind == VUA:
                    targets = [(row + dr, col + dc) for dr, dc in DIRECTIONS
                               if palace(row + dr, col + dc, player)]
                    for dr in (-1, 1):
                        nr = row + dr
                        while inside(nr, col):
                            if self.board[nr][col]:
                                if self.board[nr][col] == -player * VUA:
                                    targets.append((nr, col))
                                break
                            nr += dr
                elif kind == TOT:
                    targets = [(row - player, col)]
                    if crossed_river(row, player):
                        targets.extend(((row, col - 1), (row, col + 1)))
                for nr, nc in targets:
                    if inside(nr, nc) and self.board[nr][nc] * player <= 0:
                        yield Move((row, col), (nr, nc))

    # kiểm tra ô `sq` (đang chứa tướng của đối phương) có bị bên `by` ăn được không.
    # Quét tia từ chính ô tướng thay vì sinh toàn bộ nước đi của đối phương
    # (nhanh hơn nhiều lần, kết quả tương đương pseudo_moves(by) có đích == sq).
    def king_attacked(self, sq, by):
        board = self.board
        kr, kc = sq
        for dr, dc in DIRECTIONS:
            nr, nc = kr + dr, kc + dc
            # Xe / Tướng đối mặt: quân đầu tiên gặp trên tia
            first = None
            while inside(nr, nc):
                piece = board[nr][nc]
                if piece:
                    first = piece
                    break
                nr, nc = nr + dr, nc + dc
            if first is not None:
                if first == by * XE:
                    return True
                if first == by * VUA and dc == 0:  # hai tướng đối mặt
                    return True
                # Pháo: quân đầu tiên là ngòi, quân thứ hai phải là Pháo
                nr, nc = nr + dr, nc + dc
                while inside(nr, nc):
                    piece = board[nr][nc]
                    if piece:
                        if piece == by * PHAO:
                            return True
                        break
                    nr, nc = nr + dr, nc + dc
        # Mã: quân Mã ở (kr - dr, kc - dc), chân mã nằm cạnh quân Mã
        for dr, dc in ((2, 1), (2, -1), (-2, 1), (-2, -1),
                       (1, 2), (-1, 2), (1, -2), (-1, -2)):
            r, c = kr - dr, kc - dc
            if inside(r, c) and board[r][c] == by * MA:
                lr = r + (dr // 2 if abs(dr) == 2 else 0)
                lc = c + (dc // 2 if abs(dc) == 2 else 0)
                if not board[lr][lc]:
                    return True
        # Tốt: đi thẳng (row - by) hoặc ngang khi đã qua sông
        r = kr + by
        if inside(r, kc) and board[r][kc] == by * TOT:
            return True
        if crossed_river(kr, by):
            for c in (kc - 1, kc + 1):
                if inside(kr, c) and board[kr][c] == by * TOT:
                    return True
        # Sĩ / Tượng / Tướng (chỉ xảy ra với thế cờ bất thường, giữ cho đúng luật)
        if palace(kr, kc, by):
            for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                r, c = kr + dr, kc + dc
                if inside(r, c) and board[r][c] == by * SI:
                    return True
            for dr, dc in DIRECTIONS:
                r, c = kr + dr, kc + dc
                if inside(r, c) and board[r][c] == by * VUA:
                    return True
        if not crossed_river(kr, by):
            for dr, dc in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
                r, c = kr - dr, kc - dc
                if (inside(r, c) and board[r][c] == by * TUONG
                        and not board[kr - dr // 2][kc - dc // 2]):
                    return True
        return False

    # kiểm tra tướng có đang bị chiếu không
    def in_check(self, player):
        king = self.king_square(player)
        if king is None:
            return True
        return self.king_attacked(king, -player)

    # nước đi (đã đúng cách đi quân) có để tướng của `player` bị chiếu không?
    # đi thử trực tiếp trên bàn cờ rồi hoàn tác -> không phải clone
    def leaves_king_safe(self, move, player, king=None):
        board = self.board
        sr, sc = move.src
        dr, dc = move.dst
        moving = board[sr][sc]
        captured = board[dr][dc]
        if king is None:
            king = self.king_square(player)
        if abs(moving) == VUA:
            king = (dr, dc)
        board[dr][dc] = moving
        board[sr][sc] = EMPTY
        try:
            return not self.king_attacked(king, -player)
        finally:
            board[sr][sc] = moving
            board[dr][dc] = captured

    def legal_moves(self):
        red_king = self.king_square(RED)
        black_king = self.king_square(BLACK)
        if red_king is None or black_king is None:
            return []
        player = self.current_player
        king = red_king if player == RED else black_king
        valid_moves = []

        for move in self.pseudo_moves(player):
            target_row, target_col = move.dst
            if abs(self.board[target_row][target_col]) == VUA:
                continue
            if self.leaves_king_safe(move, player, king):
                valid_moves.append(move)

        return valid_moves

    # trả kết quả: None nếu chưa kết thúc, RED/BLACK là bên thắng, EMPTY là hòa
    def outcome(self, moves=None):
        for player in (RED, BLACK):
            if self.king_square(player) is None:
                return -player
        if moves is None:
            moves = self.legal_moves()
        # hết nước đi là thua kể cả khi không bị chiếu
        if not moves:
            return -self.current_player
        if self.history.count(self.key()) >= 3:
            return EMPTY
        return None