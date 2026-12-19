import random
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

EMOJIS = ["🚀", "🐱", "🍕", "🎸", "🌈", "🦄", "🍩", "⚡",
          "🐙", "🎲", "🌵", "🍉", "👾", "🔥", "🎧", "🪐"]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/cards")
def cards():
    pairs = request.args.get("pairs", default=8, type=int)
    pairs = max(2, min(pairs, len(EMOJIS)))
    deck = random.sample(EMOJIS, pairs) * 2
    random.shuffle(deck)
    return jsonify(deck)


if __name__ == "__main__":
    app.run(debug=True)