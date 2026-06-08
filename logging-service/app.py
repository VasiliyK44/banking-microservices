import os
import hazelcast
from flask import Flask, request, jsonify

app = Flask(__name__)

SERVICE_ID = os.environ.get("SERVICE_ID", "logging-service-1")
HZ_ADDRESSES = os.environ.get("HZ_ADDRESSES", "hazelcast1:5701").split(",")

print(f"[{SERVICE_ID}] Підключення до Hazelcast: {HZ_ADDRESSES}", flush=True)

hz_client = hazelcast.HazelcastClient(
    cluster_members=HZ_ADDRESSES,
    cluster_name="dev"
)

transactions = hz_client.get_map("transactions").blocking()
print(f"[{SERVICE_ID}] Підключено до Hazelcast!", flush=True)

@app.route("/log", methods=["POST"])
def log_transaction():
    data = request.get_json()
    tx_id = data["transaction_id"]
    transactions.put(tx_id, data)
    print(f"[{SERVICE_ID}] Збережено tx={tx_id[:8]} user={data['user_id']} amount={data['amount']}", flush=True)
    return jsonify({"status": "ok"}), 200

@app.route("/logs/<user_id>", methods=["GET"])
def get_user_logs(user_id):
    all_values = transactions.values()
    user_txs = [v for v in all_values if v["user_id"] == user_id]
    print(f"[{SERVICE_ID}] GET logs для user={user_id}, знайдено: {len(user_txs)}", flush=True)
    return jsonify(user_txs), 200

@app.route("/logs", methods=["GET"])
def get_all_logs():
    all_txs = list(transactions.values())
    print(f"[{SERVICE_ID}] GET всіх логів: {len(all_txs)}", flush=True)
    return jsonify(all_txs), 200

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": SERVICE_ID}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
