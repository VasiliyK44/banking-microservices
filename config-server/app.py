from flask import Flask, request, jsonify
import threading

app = Flask(__name__)
lock = threading.Lock()
registry = {}  # {service_name: [url1, url2, ...]}

@app.route("/register", methods=["POST"])
def register():
    data = request.get_json()
    name = data["name"]
    url = data["url"]
    with lock:
        if name not in registry:
            registry[name] = []
        if url not in registry[name]:
            registry[name].append(url)
    print(f"[CONFIG] Зареєстровано: {name} -> {url}", flush=True)
    return jsonify({"status": "ok"}), 200

@app.route("/services/<name>", methods=["GET"])
def get_services(name):
    with lock:
        urls = registry.get(name, [])
    return jsonify({"name": name, "urls": urls}), 200

@app.route("/services", methods=["GET"])
def get_all_services():
    with lock:
        all_services = dict(registry)
    return jsonify(all_services), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5003)
