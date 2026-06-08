import os
import time
import hazelcast
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

SERVICE_ID = os.environ.get("SERVICE_ID", "logging-service-1")
SERVICE_URL = os.environ.get("SERVICE_URL", "http://logging-service-1:5001")
HZ_ADDRESSES = os.environ.get("HZ_ADDRESSES", "hazelcast1:5701").split(",")
CONFIG_SERVER = os.environ.get("CONFIG_SERVER", "http://config-server:5003")

print(f"[{SERVICE_ID}] Підключення до Hazelcast: {HZ_ADDRESSES}", flush=True)

hz_client = hazelcast.HazelcastClient(
    cluster_members=HZ_ADDRESSES,
    cluster_name="dev"
)

transactions = hz_client.get_map("transactions").blocking()
print(f"[{SERVICE_ID}] Підключено до Hazelcast!", flush=True)

def register_on_config_server():
    for i in range(10):
        try:
            requests.post(f"{CONFIG_SERVER}/register", json={
                "name": "logging-service",
                "url": SERVICE_URL
            }, timeout=5)
            print(f"[{SERVICE_ID}] Зареєстровано в config-server", flush=True)
            return
        except Exception as e:
            print(f"[{SERVICE_ID}] Очікування config-server... ({i+1}/10)", flush=True)
            time.sleep(3)

register_on_config_server()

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
    return jsonify(user_txs), 200

@app.route("/logs", methods=["GET"])
def get_all_logs():
    return jsonify(list(transactions.values())), 200

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": SERVICE_ID}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
