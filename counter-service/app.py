from flask import Flask, request, jsonify
import threading

app = Flask(__name__)
lock = threading.Lock()
balances = {}

@app.route("/transaction", methods=["POST"])
def apply_transaction():
    data = request.get_json()
    user_id = data["user_id"]
    amount = float(data["amount"])
    with lock:
        balances[user_id] = balances.get(user_id, 0) + amount
        new_balance = balances[user_id]
    print(f"[COUNTER] user={user_id} amount={amount:+.2f} balance={new_balance}", flush=True)
    return jsonify({"user_id": user_id, "balance": new_balance}), 200

@app.route("/balance/<user_id>", methods=["GET"])
def get_balance(user_id):
    with lock:
        balance = balances.get(user_id, 0)
    return jsonify({"user_id": user_id, "balance": balance}), 200

@app.route("/balances", methods=["GET"])
def get_all_balances():
    with lock:
        all_balances = dict(balances)
    return jsonify(all_balances), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002, threaded=True)
