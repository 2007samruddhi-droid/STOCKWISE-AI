import random
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

WIN_LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]


def check_winner(board):
    for a, b, c in WIN_LINES:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a], [a, b, c]
    if all(board):
        return "draw", []
    return None, []


def minimax(board, player, ai, human):
    winner, _ = check_winner(board)
    if winner == ai:
        return 1
    if winner == human:
        return -1
    if winner == "draw":
        return 0

    scores = []
    for i in range(9):
        if not board[i]:
            board[i] = player
            nxt = human if player == ai else ai
            scores.append(minimax(board, nxt, ai, human))
            board[i] = ""
    return max(scores) if player == ai else min(scores)


def best_move(board, ai, human, difficulty):
    empty = [i for i in range(9) if not board[i]]
    if not empty:
        return None

    # Easy: random, Medium: mix, Hard: unbeatable
    if difficulty == "easy" or (difficulty == "medium" and random.random() < 0.5):
        return random.choice(empty)

    best_score, best_moves = -2, []
    for i in empty:
        board[i] = ai
        score = minimax(board, human, ai, human)
        board[i] = ""
        if score > best_score:
            best_score, best_moves = score, [i]
        elif score == best_score:
            best_moves.append(i)
    return random.choice(best_moves)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/ai-move", methods=["POST"])
def ai_move():
    data = request.get_json(force=True)
    board = data.get("board", [""] * 9)
    ai = data.get("ai", "O")
    human = "X" if ai == "O" else "O"
    difficulty = data.get("difficulty", "hard")

    if not isinstance(board, list) or len(board) != 9:
        return jsonify({"error": "Invalid board"}), 400

    move = best_move(board, ai, human, difficulty)
    return jsonify({"move": move})


if __name__ == "__main__":
    app.run(debug=True)