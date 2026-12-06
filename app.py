from flask import Flask, jsonify, render_template, request

import rag

app = Flask(__name__)


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/ask")
def ask():
    question = request.json["question"].strip()
    answer, hits, kg, trace = rag.ask(question)
    return jsonify(question=question, answer=answer, hits=hits, kg=kg, trace=trace)


if __name__ == "__main__":
    print("ready:", rag.prepare(), "chunks indexed", flush=True)
    app.run(host="0.0.0.0", port=5000)
