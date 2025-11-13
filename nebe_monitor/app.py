from flask import Flask, jsonify, render_template, Response
import requests
import time
import csv
import sqlite3
from threading import Thread, Lock
from io import StringIO
import os

app = Flask(__name__)

# 🌐 Website to monitor
TARGET_URL = "https://www.observers.nebe-election.org/login"
PING_INTERVAL = 5  # seconds between pings

DB_FILE = "uptime_monitor.db"
lock = Lock()


# 🗄️ Initialize the SQLite database
def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS status_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            status TEXT,
            status_code INTEGER
        )
    ''')
    conn.commit()
    conn.close()


# 🧠 Save a ping result to the database
def log_status(timestamp, status, status_code):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO status_log (timestamp, status, status_code) VALUES (?, ?, ?)",
        (timestamp, status, status_code)
    )
    conn.commit()
    conn.close()


# 🔄 Background thread: continuously ping the website
def ping_website():
    while True:
        try:
            response = requests.get(
                TARGET_URL,
                timeout=5,
                allow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            )
            status_code = response.status_code
            status = "LIVE" if 200 <= status_code < 400 else "DOWN"
        except Exception:
            status = "DOWN"
            status_code = 0  # 0 means no response

        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        # Save result to DB
        with lock:
            log_status(timestamp, status, status_code)

        time.sleep(PING_INTERVAL)


# 🏠 Home route (renders dashboard)
@app.route("/")
def home():
    return render_template("index.html")


# 📊 Get current status
@app.route("/status")
def get_status():
    with lock:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT timestamp, status, status_code FROM status_log ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        conn.close()

    if row:
        return jsonify({"timestamp": row[0], "status": row[1], "code": row[2]})
    else:
        return jsonify({"timestamp": "N/A", "status": "UNKNOWN", "code": 0})


# 🧾 Get the last 50 logs
@app.route("/log")
def get_log():
    with lock:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT timestamp, status, status_code FROM status_log ORDER BY id DESC LIMIT 50")
        rows = cursor.fetchall()
        conn.close()

    logs = [{"timestamp": r[0], "status": r[1], "code": r[2]} for r in rows]
    return jsonify(logs)


# 📤 Export full database log as CSV
@app.route("/export")
def export_csv():
    with lock:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT timestamp, status, status_code FROM status_log ORDER BY id ASC")
        rows = cursor.fetchall()
        conn.close()

    csv_buffer = StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(["timestamp", "status", "status_code"])
    writer.writerows(rows)
    csv_data = csv_buffer.getvalue()

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=downtime_report.csv"}
    )


# 🚀 Start app and background thread
if __name__ == "__main__":
    init_db()
    Thread(target=ping_website, daemon=True).start()
    app.run(debug=True)
