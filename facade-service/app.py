import os
import random
import requests
import uuid
import time
import threading
from flask import Flask, request, jsonify

app = Flask(__name__)

LOGGING_SERVICES = os.environ.get(
    "LOGGING_SERVICES",
    "logging-service-1:5001,logging-service-2:5001,logging-service-3:5001"
).split(",")

COUNTER_URL = os.environ.get("COUNTER_URL", "http://counter-service:5002")

stats_lock = threading.Lock()
logging_total_time = 0.0
counter_total_time = 0.0
logging_calls = 0
counter_calls = 0

def get_logging_url():
    services = LOGGING_SERVICES.copy()
    random.shuffle(services)
    for service in services:
        url = f"http://{service}"
        try:
            resp = requests.get(f"{url}/health", timeout=2)
            if resp.status_code == 200:
                return url
        except:
            print(f"[FACADE] {service} недоступний, пробуємо наступний...", flush=True)
    raise Exception("Всі logging-service недоступні!")

@app.route("/transaction", methods=["POST"])
def post_transaction():
    global logging_total_time, counter_total_time, logging_calls, counter_calls
    data = request.get_json()
    user_id = data["user_id"]
    amount = float(data["amount"])
    tx_id = str(uuid.uuid4())
    timestamp = time.time()

    payload = {"transaction_id": tx_id, "user_id": user_id,
               "amount": amount, "timestamp": timestamp}

    log_result = {}
    counter_result = {}

    def send_log():
        global logging_total_time, logging_calls
        t0 = time.time()
        url = get_logging_url()
        resp = requests.post(f"{url}/log", json=payload, timeout=10)
        elapsed = time.time() - t0
        with stats_lock:
            logging_total_time += elapsed
            logging_calls += 1
        log_result["status"] = resp.status_code

    def send_counter():
        global counter_total_time, counter_calls
        t0 = time.time()
        resp = requests.post(f"{COUNTER_URL}/transaction", json=payload, timeout=10)
        elapsed = time.time() - t0
        with stats_lock:
            counter_total_time += elapsed
            counter_calls += 1
        counter_result["data"] = resp.json()

    t_log = threading.Thread(target=send_log)
    t_cnt = threading.Thread(target=send_counter)
    t_log.start()
    t_cnt.start()
    t_log.join()
    t_cnt.join()

    balance = counter_result["data"]["balance"]
    print(f"[FACADE] tx={tx_id[:8]} user={user_id} amount={amount:+.2f} balance={balance}", flush=True)
    return jsonify({"transaction_id": tx_id, "balance": balance}), 200

@app.route("/user/<user_id>", methods=["GET"])
def get_user(user_id):
    global counter_total_time, counter_calls, logging_total_time, logging_calls
    t0 = time.time()
    balance_resp = requests.get(f"{COUNTER_URL}/balance/{user_id}", timeout=10)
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
    resp = requests.get(f"{COUNTER_URL}/balances", timeout=10)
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
