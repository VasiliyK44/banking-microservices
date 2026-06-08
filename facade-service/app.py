import os
import random
import requests
import uuid
import time
import threading
from flask import Flask, request, jsonify
import hazelcast

app = Flask(__name__)

CONFIG_SERVER = os.environ.get("CONFIG_SERVER", "http://config-server:5003")
HZ_ADDRESSES = os.environ.get("HZ_ADDRESSES", "hazelcast1:5701").split(",")

hz_client = hazelcast.HazelcastClient(
    cluster_members=HZ_ADDRESSES,
    cluster_name="dev"
)
tx_queue = hz_client.get_queue("transactions-queue").blocking()
print("[FACADE] Підключено до Hazelcast Queue!", flush=True)

stats_lock = threading.Lock()
logging_total_time = 0.0
counter_total_time = 0.0
logging_calls = 0
counter_calls = 0

def get_logging_url():
    try:
        resp = requests.get(f"{CONFIG_SERVER}/services/logging-service", timeout=3)
        urls = resp.json().get("urls", [])
        if not urls:
            raise Exception("Немає доступних logging-service")
        random.shuffle(urls)
        for url in urls:
            try:
                r = requests.get(f"{url}/health", timeout=2)
                if r.status_code == 200:
                    return url
            except:
                print(f"[FACADE] {url} недоступний", flush=True)
        raise Exception("Всі logging-service недоступні")
    except Exception as e:
        raise Exception(f"Config server error: {e}")

def get_counter_url():
    try:
        resp = requests.get(f"{CONFIG_SERVER}/services/counter-service", timeout=3)
        urls = resp.json().get("urls", [])
        if urls:
            return urls[0]
        raise Exception("Немає counter-service")
    except Exception as e:
        raise Exception(f"Config server error: {e}")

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

    # Відправляємо в чергу асинхронно
    tx_queue.put(payload)
    print(f"[FACADE] tx={tx_id[:8]} user={user_id} amount={amount:+.2f} -> queue", flush=True)

    # Логуємо синхронно
    t0 = time.time()
    url = get_logging_url()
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
    counter_url = get_counter_url()
    balance_resp = requests.get(f"{counter_url}/balance/{user_id}", timeout=10)
    with stats_lock:
        counter_total_time += time.time() - t0
        counter_calls += 1

    t0 = time.time()
    url = get_logging_url()
    logs_resp = requests.get(f"{url}/logs/{user_id}", timeout=10)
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
    counter_url = get_counter_url()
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
    app.run(host="0.0.0.0", port=5000)
