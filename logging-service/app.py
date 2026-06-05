from flask import Flask, request, jsonify
import threading

app = Flask(__name__)
lock = threading.Lock()
transactions = {}

@app.route("/log", methods=["POST"])
def log_transaction():
    data = request.get_json()
    tx_id = data["transaction_id"]
    with lock:
        transactions[tx_id] = data
    print(f"[LOG] tx={tx_id} user={data['user_id']} amount={data['amount']}", flush=True)
    return jsonify({"status": "ok"}), 200

@app.route("/logs/<user_id>", methods=["GET"])
def get_user_logs(user_id):
    with lock:
        user_txs = [v for v in transactions.values() if v["user_id"] == user_id]
    return jsonify(user_txs), 200

@app.route("/logs", methods=["GET"])
def get_all_logs():
    with lock:
        all_txs = list(transactions.values())
    return jsonify(all_txs), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, threaded=True)
