"""Run one synthetic DeepSeek benchmark and report aggregate metrics."""

import collections
import math
import concurrent.futures
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


REPO = "Garik1974/chatgpt-cloud-agent"
BRANCH = "codex/deepseek-capacity-backlog-240"
BATCH = "deepseek-capacity-backlog-240"
TEMP = Path(os.environ["RUNNER_TEMP"]) / BATCH
INPUT = TEMP / "batch.json"
CHECKPOINT = TEMP / "results.jsonl"
METER = TEMP / "meter.json"
PROVIDER = "https://api.deepseek.com/chat/completions"
EXPECTED = {
    "primary": ("deepseek-flash", "disabled", None, 420),
    "reviewer": ("deepseek-v4-pro", "enabled", "max", 3200),
}
BODY_LIMIT = 256 * 1024
FORBIDDEN_INPUT = re.compile(r"https?://|sk-[A-Za-z0-9]{15,}", re.IGNORECASE)
SOURCE_ID = re.compile(r"deepseek-qa1000(?:-review)?-20261206-[0-9]{4}-[a-z]+")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        return None


class ConcurrencyMeter:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = 0
        self.peak = 0

    def begin(self):
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)

    def end(self):
        with self.lock:
            self.active -= 1


def get_jobs():
    payload = json.loads(INPUT.read_text(encoding="utf-8"))
    if (payload["schema"], payload["batch_id"], payload["planned_concurrency"]) != (
        "deepseek-synthetic-capacity/v1", BATCH, 18
    ):
        raise ValueError("Invalid batch")
    jobs = payload["jobs"]
    if len(jobs) != 240 or len({job["source_id"] for job in jobs}) != 240:
        raise ValueError("Invalid job count or duplicate source ID")
    if collections.Counter(job["role"] for job in jobs) != {"primary": 200, "reviewer": 40}:
        raise ValueError("Unexpected role counts")
    for job in jobs:
        role = job["role"]
        actual = (job["model"], job["thinking"], job["reasoning_effort"], job["max_tokens"])
        if actual != EXPECTED[role] or not SOURCE_ID.fullmatch(job["source_id"]):
            raise ValueError("Unexpected source ID or model profile")
        prompt = job["prompt"]
        if not 0 < len(prompt.encode("utf-8")) <= 1700 or FORBIDDEN_INPUT.search(prompt):
            raise ValueError("Input exceeds the approved synthetic scope")
    guidance = payload["guidance"]
    if not 0 < len(guidance.encode("utf-8")) <= 500 or FORBIDDEN_INPUT.search(guidance):
        raise ValueError("Invalid synthetic guidance")
    return jobs, guidance


def read_limited(response, limit):
    body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("Response exceeds the byte limit")
    return json.loads(body)


def evaluate(job, key, meter, guidance, stop_admission):
    started = time.monotonic()
    record = {"source_id": job["source_id"], "role": job["role"], "model": job["model"]}

    def done(status, **metadata):
        return {
            **record, **metadata, "status": status,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        }

    if stop_admission.is_set():
        return done("NOT_STARTED_LIMIT")

    payload = {
        "model": job["model"],
        "messages": [{"role": "system", "content": guidance}, {"role": "user", "content": job["prompt"]}],
        "max_tokens": job["max_tokens"],
        "stream": False,
        "thinking": {"type": job["thinking"]},
    }
    if job["reasoning_effort"]:
        payload["reasoning_effort"] = job["reasoning_effort"]
    request = Request(
        PROVIDER, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    meter.begin()
    try:
        with build_opener(NoRedirects()).open(request, timeout=130) as response:
            data = read_limited(response, BODY_LIMIT)
    except HTTPError as error:
        if error.code in (401, 402, 403, 429):
            stop_admission.set()
        return done("HTTP_ERROR", http_status=error.code)
    except (URLError, TimeoutError, OSError):
        return done("OUTCOME_UNKNOWN_TRANSPORT")
    except (ValueError, UnicodeError):
        return done("FAIL_RESPONSE_FORMAT")
    finally:
        meter.end()

    try:
        choice = data["choices"][0]
        content = choice["message"]["content"]
        reason = choice["finish_reason"]
        usage = data["usage"]
        incoming = usage["prompt_tokens"]
        outgoing = usage["completion_tokens"]
        if type(incoming) is not int or type(outgoing) is not int:
            return done("FAIL_RESPONSE_FORMAT")
        if not 0 <= incoming <= 2300 or not 0 <= outgoing <= job["max_tokens"]:
            return done("FAIL_TOKEN_BOUNDS", prompt_tokens=incoming, completion_tokens=outgoing)
    except (KeyError, IndexError, TypeError):
        return done("FAIL_RESPONSE_FORMAT")

    metadata = {"prompt_tokens": incoming, "completion_tokens": outgoing}
    if not isinstance(content, str) or not content.strip():
        return done("FAIL_NO_ANSWER", **metadata)
    if key in content or len(content.encode("utf-8")) > 24000:
        return done("FAIL_OUTPUT_BOUNDS", **metadata)
    if reason == "stop":
        return done("PASS", **metadata)
    if reason == "length":
        return done("PARTIAL_LENGTH", **metadata)
    return done("FAIL_FINISH_REASON", **metadata)


def run():
    jobs, guidance = get_jobs()
    key = os.environ.get("DEEPSEEK_KEY")
    if not key:
        raise ValueError("Configured pilot secret is unavailable")
    meter = ConcurrencyMeter()
    run_started = time.monotonic()
    stop_admission = threading.Event()
    with CHECKPOINT.open("x", encoding="utf-8") as results:
        with concurrent.futures.ThreadPoolExecutor(max_workers=18) as pool:
            futures = {pool.submit(evaluate, job, key, meter, guidance, stop_admission): job for job in jobs}
            for future in concurrent.futures.as_completed(futures):
                job = futures[future]
                try:
                    record = future.result()
                except Exception:
                    record = {"source_id": job["source_id"], "role": job["role"],
                              "model": job["model"], "status": "OUTCOME_UNKNOWN_INTERNAL"}
                results.write(json.dumps(record, ensure_ascii=False) + "\n")
                results.flush()
    meter_pending = METER.with_suffix(".tmp")
    meter_pending.write_text(json.dumps({"peak_requests_in_flight": meter.peak, "elapsed_s": round(time.monotonic() - run_started, 3)}), encoding="utf-8")
    meter_pending.replace(METER)



def report():
    jobs, _ = get_jobs()
    observed = {}
    if CHECKPOINT.is_file():
        for line in CHECKPOINT.read_bytes().splitlines(keepends=True):
            if not line.endswith(b"\n"):
                break
            row = json.loads(line)
            observed[row["source_id"]] = row
    records = [
        observed.get(job["source_id"], {
            "role": job["role"], "status": "NOT_RECORDED" if CHECKPOINT.is_file() else "NOT_STARTED",
        })
        for job in jobs
    ]
    admitted = [row for row in records if not row["status"].startswith("NOT_")]
    latency = sorted(row["elapsed_ms"] for row in admitted if "elapsed_ms" in row)
    meter = json.loads(METER.read_text(encoding="utf-8")) if METER.is_file() else {}
    results = {
        "batch": BATCH,
        "planned": len(jobs),
        "attempted_records": len(admitted),
        "by_role": {
            role: dict(collections.Counter(row["status"] for row in records if row["role"] == role))
            for role in EXPECTED
        },
        "http": dict(collections.Counter(row["http_status"] for row in records if "http_status" in row)),
        "input_tokens": sum(row.get("prompt_tokens", 0) for row in records),
        "output_tokens": sum(row.get("completion_tokens", 0) for row in records),
        "p95_request_ms": latency[math.ceil(0.95 * len(latency)) - 1] if latency else None,
        **meter,
    }
    print("DEEPSEEK_CAPACITY_RESULT " + json.dumps(results, sort_keys=True))
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as summary:
            summary.write("### DeepSeek synthetic capacity\n\n" + json.dumps(results) + "\n")
    if any(row["status"] not in ("PASS", "PARTIAL_LENGTH", "FAIL_NO_ANSWER") for row in records):
        sys.exit(1)


if __name__ == "__main__":
    os.umask(0o077)
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF_NAME") != BRANCH:
        sys.exit("Unexpected repository or branch")
    try:
        {"run": run, "report": report}[sys.argv[1]]()
    except Exception:
        sys.exit("Synthetic benchmark stopped safely")
