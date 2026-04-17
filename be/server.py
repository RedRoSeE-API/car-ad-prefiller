import os
import queue
import threading
import subprocess
import uuid
from flask import Flask, request, jsonify, Response, stream_with_context
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = os.path.join(BASE_DIR, ".venv", "bin", "python")

jobs = {}
jobs_lock = threading.Lock()


def _reader_thread(job_id):
    job = jobs[job_id]
    proc = job["proc"]
    try:
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            with jobs_lock:
                job["lines"].append(line)
            try:
                job["queue"].put_nowait(line)
            except queue.Full:
                pass
        proc.wait()
        with jobs_lock:
            job["status"] = "done" if proc.returncode == 0 else "error"
    except Exception as e:
        with jobs_lock:
            job["lines"].append(f"[ERROR] Reader thread: {e}")
            job["status"] = "error"
    try:
        job["queue"].put_nowait(None)
    except queue.Full:
        pass


def _start_job(cmd):
    job_id = str(uuid.uuid4())
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        cwd=BASE_DIR,
    )
    job = {
        "proc": proc,
        "status": "running",
        "lines": [],
        "queue": queue.Queue(maxsize=1000),
    }
    with jobs_lock:
        jobs[job_id] = job
    t = threading.Thread(target=_reader_thread, args=(job_id,), daemon=True)
    t.start()
    return job_id


@app.post("/api/scrape")
def start_scrape():
    data = request.get_json(force=True)
    car_id = str(data.get("car_id", "")).strip()
    output_folder = str(data.get("output_folder", "car_images")).strip()
    if not car_id:
        return jsonify({"error": "car_id required"}), 400
    url = f"https://fem.encar.com/cars/detail/{car_id}"
    cmd = [PYTHON, "-u", "encar-scraper-with-text.py", url, output_folder]
    job_id = _start_job(cmd)
    return jsonify({"job_id": job_id})


@app.post("/api/post")
def start_post():
    data = request.get_json(force=True)
    folder = str(data.get("folder", "")).strip()
    if not folder:
        return jsonify({"error": "folder required"}), 400
    cmd = [PYTHON, "-u", "mobile_bg_poster.py", folder]
    price = data.get("price")
    if price:
        cmd += ["--price", str(price)]
    job_id = _start_job(cmd)
    return jsonify({"job_id": job_id})


@app.get("/api/jobs/<job_id>/stream")
def stream_job(job_id):
    with jobs_lock:
        if job_id not in jobs:
            return jsonify({"error": "job not found"}), 404

    def generate():
        offset = 0
        while True:
            with jobs_lock:
                job = jobs[job_id]
                new_lines = job["lines"][offset:]
                offset2 = offset + len(new_lines)
                is_done = job["status"] in ("done", "error") and len(new_lines) == 0
            for line in new_lines:
                yield f"data: {line}\n\n"
            offset = offset2
            if is_done:
                yield "event: done\ndata: \n\n"
                return
            try:
                jobs[job_id]["queue"].get(timeout=1)
            except queue.Empty:
                yield ": heartbeat\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/jobs/<job_id>/continue")
def continue_job(job_id):
    with jobs_lock:
        if job_id not in jobs:
            return jsonify({"error": "job not found"}), 404
        proc = jobs[job_id]["proc"]
    try:
        proc.stdin.write("\n")
        proc.stdin.flush()
    except OSError as e:
        return jsonify({"error": str(e)}), 500
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
