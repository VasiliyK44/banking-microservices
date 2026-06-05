import requests
import threading
import time
import argparse

FACADE_URL = "http://localhost:5000"

def run_transactions(user_id, count, amount, results, idx):
    start = time.time()
    for _ in range(count):
        requests.post(f"{FACADE_URL}/transaction", json={
            "user_id": user_id,
            "amount": amount
        })
    elapsed = time.time() - start
    results[idx] = elapsed
    print(f"[client {idx+1}] user={user_id} завершив за {elapsed:.2f}s")

def run_scenario(name, num_clients, count_per_client, same_account=False):
    print(f"\n{'='*55}")
    print(f"Сценарій: {name}")
    print(f"Клієнтів: {num_clients}, транзакцій кожен: {count_per_client}")
    print('='*55)

    requests.post(f"{FACADE_URL}/stats/reset")

    threads = []
    results = [0.0] * num_clients

    wall_start = time.time()

    for i in range(num_clients):
        user_id = "user_shared" if same_account else f"user_{i+1}"
        t = threading.Thread(
            target=run_transactions,
            args=(user_id, count_per_client, 1, results, i)
        )
        threads.append(t)

    for t in threads:
        t.start()
    for t in threads:
        t.join()

    wall_time = time.time() - wall_start
    total_requests = num_clients * count_per_client
    rps = total_requests / wall_time

    stats = requests.get(f"{FACADE_URL}/stats").json()

    print(f"\n--- Результати ---")
    print(f"Всього запитів  : {total_requests}")
    print(f"Загальний час   : {wall_time:.2f}s")
    print(f"Запитів/сек     : {rps:.1f}")
    print(f"logging-service : {stats['logging_total_time_s']:.2f}s ({stats['logging_calls']} викликів)")
    print(f"counter-service : {stats['counter_total_time_s']:.2f}s ({stats['counter_calls']} викликів)")

    print(f"\n--- Перевірка балансів ---")
    if same_account:
        r = requests.get(f"{FACADE_URL}/user/user_shared").json()
        expected = num_clients * count_per_client
        actual = r["balance"]
        status = "OK" if actual == expected else "ПОМИЛКА"
        print(f"Очікується: {expected}, Фактично: {actual} [{status}]")
    else:
        balances = requests.get(f"{FACADE_URL}/accounts").json()
        expected = float(count_per_client)
        errors = [(u, b) for u, b in balances.items() if b != expected]
        if errors:
            print(f"Неправильні баланси: {errors}")
        else:
            print(f"Всі 10 рахунків мають правильний баланс {int(expected)}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario",
                        choices=["10accounts", "1account", "both"],
                        default="both")
    parser.add_argument("--count", type=int, default=10000,
                        help="Кількість транзакцій на клієнта")
    args = parser.parse_args()

    if args.scenario in ("10accounts", "both"):
        run_scenario(
            "10 рахунків — кожен клієнт на свій",
            num_clients=10,
            count_per_client=args.count,
            same_account=False
        )

    if args.scenario in ("1account", "both"):
        run_scenario(
            "1 рахунок — всі клієнти на один",
            num_clients=10,
            count_per_client=args.count,
            same_account=True
        )
