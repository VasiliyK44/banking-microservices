import os
import random
import requests
import uuid
import time
import threading
import consul
import hazelcast
from flask import Flask, request, jsonify

app = Flask(__name__)

SERVICE_ID = os.environ.get("SERVICE_ID", "facade-service")
SERVICE_HOST = os.environ.get("SERVICE_HOST", "facade-service")
SERVICE_PORT = int(os.environ.get("SERVICE_PORT", 5000))
CONSUL_HOST = os.environ.get("CONSUL_HOST", "consul")

def get_consul_client():
    for i in range(10):
        try:
            c = consul.Consul(host=CONSUL_HOST)
            c.agent.self()
            return c
        except:
            print(f"[FACADE] Очікування Consul... ({i+1}/10)", flush=True)
            time.sleep(3)
    raise Exception("Consul недоступний")

consul_client = get_consul_client()

def get_kv(key):
    for i in range(10):
        try:
            _, data = consul_client.kv.get(key)
            if data:
                return data["Value"].decode("utf-8")
        except:
            pass
        print(f"[FACADE] Очікування KV {key}... ({i+1}/10)", flush=True)
        time.sleep(3)
    raise Exception(f"KV {key} не знайдено")

hz_addresses = get_kv("config/queue/hazelcast-addresses").split(",")
queue_name = get_kv("config/queue/name")

print(f"[FACADE] Підключення до Hazelcast Queue: {hz_addresses}", flush=True)
hz_client = hazelcast.HazelcastClient(
    cluster_members=hz_addresses,
    cluster_name="dev"
)
tx_queue = hz_client.get_queue(queue_name).blocking()
print(f"[FACADE] Підключено до Queue: {queue_name}", flush=True)

consul_client.agent.service.register(
    name="facade-service",
    service_id=SERVICE_ID,
    address=SERVICE_HOST,
    port=SERVICE_PORT,
    check=consul.Check.http(
        f"http://{SERVICE_HOST}:{SERVICE_PORT}/health",
        interval="10s",
        timeout="5s"
    )
)
print("[FACADE] Зареєстровано в Consul", flush=True)

stats_lock = threading.Lock()
logging_total_time = 0.0
counter_total_time = 0.0
logging_calls = 0
counter_calls = 0

def get_service_url(service_name):
    _, services = consul_client.health.service(service_name, passing=True)
    if not services:
        raise Exception(f"Немає доступних {service_name}")
    service = random.choice(services)
    address = service["Service"]["Address"]
    port = service["Service"]["Port"]
    return f"http://{address}:{port}"

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": SERVICE_ID}), 200

@app.route("/transaction", methods=["POST"])
def post_transaction():
    global logging_total_time, logging_calls
    data = request.get_json()
    user_id = data["user_id"]
    amount = float(data["amount"])
    tx_id = str(uuid.uuid4())
    timestamp = time.time()

    payload = {"transaction_id": tx_id, "user_id": user_id,
               "amount": amount, "timestamp": timestamp}

    tx_queue.put(payload)
    print(f"[FACADE] tx={tx_id[:8]} user={user_id} amount={amount:+.2f} -> queue", flush=True)

    t0 = time.time()
    url = get_service_url("logging-service")
    requests.post(f"{url}/log", json=payload, timeout=10)
    elapsed = time.time() - t0
    with stats_lock:
        logging_total_time += elapsed
        logging_calls += 1

    return jsonify({"transaction_id": tx_id, "queued": True}), 200

@app.route("/user/<user_id>", methods=["GET"])
def get_user(user_id):
    global counter_total_time, counter_calls, logging_total_time, logging_calls

    t0 = time.time()
    counter_url = get_service_url("counter-service")
    balance_resp = requests.get(f"{counter_url}/balance/{user_id}", timeout=10)
    with stats_lock:
        counter_total_time += time.time() - t0
        counter_calls += 1

    t0 = time.time()
    log_url = get_service_url("logging-service")
    logs_resp = requests.get(f"{log_url}/logs/{user_id}", timeout=10)
    with stats_lock:
        logging_total_time += time.time() - t0
        logging_calls += 1

    return jsonify({
        "balance": balance_resp.json()["balance"],
        "transactions": logs_resp.json()
    }), 200

@app.route("/accounts", methods=["GET"])
def get_accounts():
    global counter_total_time, counter_calls
    t0 = time.time()
    counter_url = get_service_url("counter-service")
    resp = requests.get(f"{counter_url}/balances", timeout=10)
    with stats_lock:
        counter_total_time += time.time() - t0
        counter_calls += 1
    return jsonify(resp.json()), 200

@app.route("/stats", methods=["GET"])
def get_stats():
    with stats_lock:
        return jsonify({
            "logging_total_time_s": round(logging_total_time, 4),
            "logging_calls": logging_calls,
            "counter_total_time_s": round(counter_total_time, 4),
            "counter_calls": counter_calls
        }), 200

@app.route("/stats/reset", methods=["POST"])
def reset_stats():
    global logging_total_time, counter_total_time, logging_calls, counter_calls
    with stats_lock:
        logging_total_time = counter_total_time = 0.0
        logging_calls = counter_calls = 0
    return jsonify({"status": "reset"}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=SERVICE_PORT)
