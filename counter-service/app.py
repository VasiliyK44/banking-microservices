import os
import psycopg2
import psycopg2.pool
from flask import Flask, request, jsonify
import threading
import time

app = Flask(__name__)
lock = threading.Lock()

DB_HOST = os.environ.get("DB_HOST", "postgres")
DB_NAME = os.environ.get("DB_NAME", "banking")
DB_USER = os.environ.get("DB_USER", "admin")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "admin123")

pool = None

def init_db():
    global pool
    for i in range(10):
        try:
            pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=2,
                maxconn=20,
                host=DB_HOST,
                dbname=DB_NAME,
                user=DB_USER,
                password=DB_PASSWORD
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
            print("[COUNTER] БД ініціалізована з connection pool!", flush=True)
            return
        except Exception as e:
            print(f"[COUNTER] Очікування БД... ({i+1}/10): {e}", flush=True)
            time.sleep(3)

init_db()

@app.route("/transaction", methods=["POST"])
def apply_transaction():
    data = request.get_json()
    user_id = data["user_id"]
    amount = float(data["amount"])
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
        finally:
            pool.putconn(conn)
    print(f"[COUNTER] user={user_id} amount={amount:+.2f} balance={new_balance}", flush=True)
    return jsonify({"user_id": user_id, "balance": new_balance}), 200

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
    app.run(host="0.0.0.0", port=5002)
