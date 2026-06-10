import os
import time
import threading
import consul
import hazelcast
import psycopg2
import psycopg2.pool
from flask import Flask, request, jsonify

app = Flask(__name__)
lock = threading.Lock()

SERVICE_ID = os.environ.get("SERVICE_ID", "counter-service")
SERVICE_HOST = os.environ.get("SERVICE_HOST", "counter-service")
SERVICE_PORT = int(os.environ.get("SERVICE_PORT", 5002))
CONSUL_HOST = os.environ.get("CONSUL_HOST", "consul")
DB_HOST = os.environ.get("DB_HOST", "postgres")
DB_NAME = os.environ.get("DB_NAME", "banking")
DB_USER = os.environ.get("DB_USER", "admin")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "admin123")

def get_consul_client():
    for i in range(10):
        try:
            c = consul.Consul(host=CONSUL_HOST)
            c.agent.self()
            return c
        except:
            print(f"[COUNTER] Очікування Consul... ({i+1}/10)", flush=True)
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
        print(f"[COUNTER] Очікування KV {key}... ({i+1}/10)", flush=True)
        time.sleep(3)
    raise Exception(f"KV {key} не знайдено")

pool = None

def init_db():
    global pool
    for i in range(10):
        try:
            pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=2, maxconn=20,
                host=DB_HOST, dbname=DB_NAME,
                user=DB_USER, password=DB_PASSWORD
            )
            conn = pool.getconn()
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS balances (
                    user_id VARCHAR(255) PRIMARY KEY,
                    balance DOUBLE PRECISION NOT NULL DEFAULT 0
                )
            """)
            conn.commit()
            cur.close()
            pool.putconn(conn)
            print("[COUNTER] БД ініціалізована!", flush=True)
            return
        except Exception as e:
            print(f"[COUNTER] Очікування БД... ({i+1}/10): {e}", flush=True)
            time.sleep(3)

def apply_transaction(user_id, amount):
    with lock:
        conn = pool.getconn()
        try:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO balances (user_id, balance)
                VALUES (%s, %s)
                ON CONFLICT (user_id)
                DO UPDATE SET balance = balances.balance + EXCLUDED.balance
                RETURNING balance
            """, (user_id, amount))
            new_balance = cur.fetchone()[0]
            conn.commit()
            cur.close()
            return new_balance
        finally:
            pool.putconn(conn)

def queue_worker():
    print("[COUNTER] Очікування KV для queue...", flush=True)
    hz_addresses = get_kv("config/queue/hazelcast-addresses").split(",")
    queue_name = get_kv("config/queue/name")
    print(f"[COUNTER] Queue worker: {queue_name} на {hz_addresses}", flush=True)

    hz_client = hazelcast.HazelcastClient(
        cluster_members=hz_addresses,
        cluster_name="dev"
    )
    queue = hz_client.get_queue(queue_name).blocking()

    while True:
        try:
            msg = queue.take()
            user_id = msg["user_id"]
            amount = float(msg["amount"])
            new_balance = apply_transaction(user_id, amount)
            print(f"[COUNTER] Queue: user={user_id} amount={amount:+.2f} balance={new_balance}", flush=True)
        except Exception as e:
            print(f"[COUNTER] Queue error: {e}", flush=True)
            time.sleep(1)

init_db()

consul_client.agent.service.register(
    name="counter-service",
    service_id=SERVICE_ID,
    address=SERVICE_HOST,
    port=SERVICE_PORT,
    check=consul.Check.http(
        f"http://{SERVICE_HOST}:{SERVICE_PORT}/health",
        interval="10s",
        timeout="5s"
    )
)
print("[COUNTER] Зареєстровано в Consul", flush=True)

worker_thread = threading.Thread(target=queue_worker, daemon=True)
worker_thread.start()

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": SERVICE_ID}), 200

@app.route("/balance/<user_id>", methods=["GET"])
def get_balance(user_id):
    conn = pool.getconn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT balance FROM balances WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        pool.putconn(conn)
    balance = row[0] if row else 0
    return jsonify({"user_id": user_id, "balance": balance}), 200

@app.route("/balances", methods=["GET"])
def get_all_balances():
    conn = pool.getconn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT user_id, balance FROM balances")
        rows = cur.fetchall()
        cur.close()
    finally:
        pool.putconn(conn)
    return jsonify({row[0]: row[1] for row in rows}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=SERVICE_PORT)
