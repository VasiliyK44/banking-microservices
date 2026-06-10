import os
import time
import consul
import hazelcast
from flask import Flask, request, jsonify

app = Flask(__name__)

SERVICE_ID = os.environ.get("SERVICE_ID", "logging-service-1")
SERVICE_HOST = os.environ.get("SERVICE_HOST", "logging-service-1")
SERVICE_PORT = int(os.environ.get("SERVICE_PORT", 5001))
CONSUL_HOST = os.environ.get("CONSUL_HOST", "consul")

def get_consul_client():
    for i in range(10):
        try:
            c = consul.Consul(host=CONSUL_HOST)
            c.agent.self()
            return c
        except Exception as e:
            print(f"[{SERVICE_ID}] Очікування Consul... ({i+1}/10)", flush=True)
            time.sleep(3)
    raise Exception("Consul недоступний")

consul_client = get_consul_client()

# Читаємо KV з Consul
def get_kv(key):
    for i in range(10):
        try:
            _, data = consul_client.kv.get(key)
            if data:
                return data["Value"].decode("utf-8")
        except:
            pass
        print(f"[{SERVICE_ID}] Очікування KV {key}... ({i+1}/10)", flush=True)
        time.sleep(3)
    raise Exception(f"KV {key} не знайдено")

hz_addresses = get_kv("config/hazelcast/addresses").split(",")
hz_cluster = get_kv("config/hazelcast/cluster-name")

print(f"[{SERVICE_ID}] Підключення до Hazelcast: {hz_addresses}", flush=True)
hz_client = hazelcast.HazelcastClient(
    cluster_members=hz_addresses,
    cluster_name=hz_cluster
)
transactions = hz_client.get_map("transactions").blocking()
print(f"[{SERVICE_ID}] Підключено до Hazelcast!", flush=True)

# Реєстрація в Consul
consul_client.agent.service.register(
    name="logging-service",
    service_id=SERVICE_ID,
    address=SERVICE_HOST,
    port=SERVICE_PORT,
    check=consul.Check.http(
        f"http://{SERVICE_HOST}:{SERVICE_PORT}/health",
        interval="10s",
        timeout="5s"
    )
)
print(f"[{SERVICE_ID}] Зареєстровано в Consul", flush=True)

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
    app.run(host="0.0.0.0", port=SERVICE_PORT)
