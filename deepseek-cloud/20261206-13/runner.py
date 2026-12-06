"""Execute one approved synthetic batch and persist results on its private branch."""

import base64
import collections
import concurrent.futures
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


REPO = "Garik1974/chatgpt-cloud-agent"
BRANCH = "codex/deepseek-cloud-batch-20261206-13"
BATCH = "20261206-13"
TEMP = Path(os.environ["RUNNER_TEMP"]) / "deepseek-cloud-20261206-13"
INPUT = TEMP / "batch.json"
CHECKPOINT = TEMP / "results.jsonl"
METER = TEMP / "meter.json"
PROVIDER = "https://api.deepseek.com/chat/completions"
GITHUB = f"https://api.github.com/repos/{REPO}"
EXPECTED = {
    "primary": ("deepseek-flash", "disabled", None, 420),
    "reviewer": ("deepseek-v4-pro", "enabled", "max", 3200),
}
BODY_LIMIT = 256 * 1024
FORBIDDEN_INPUT = re.compile(
    r"https?://|\b(?:ADSRC|ACT|GROWTH)-\d+\b|Garik1974|Timeweb|П55|П59|ВикСейл|VikSale|Wixail|cc131013|sk-[A-Za-z0-9]{15,}",
    re.IGNORECASE,
)
SOURCE_IDS = {
    "primary": re.compile(r"deepseek-qa1000-20261206-05(0[1-9]|[1-4][0-9]|50)-recovery"),
    "reviewer": re.compile(r"deepseek-qa1000-review-20261206-(06(6[1-9]|[7-9][0-9])|070[0-9]|0710)-[a-z]+"),
}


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
        "deepseek-cloud-batch/v2", BATCH, 20
    ):
        raise ValueError("Invalid batch")
    jobs = payload["jobs"]
    if len(jobs) != 100 or len({job["source_id"] for job in jobs}) != 100:
        raise ValueError("Invalid job count or duplicate source ID")
    if collections.Counter(job["role"] for job in jobs) != {"primary": 50, "reviewer": 50}:
        raise ValueError("Unexpected role counts")
    for job in jobs:
        role = job["role"]
        actual = (job["model"], job["thinking"], job["reasoning_effort"], job["max_tokens"])
        if actual != EXPECTED[role] or not SOURCE_IDS[role].fullmatch(job["source_id"]):
            raise ValueError("Unexpected source ID or model profile")
        if not re.fullmatch(r"[a-f0-9]{64}", job["source_list_sha256"]):
            raise ValueError("Missing source digest")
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


def evaluate(job, key, meter, guidance):
    started = time.monotonic()
    record = {"source_id": job["source_id"], "role": job["role"], "model": job["model"]}

    def done(status, **metadata):
        return {
            **record, **metadata, "status": status,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        }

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
        return done("PASS", answer=content, **metadata)
    if reason == "length":
        return done("PARTIAL_LENGTH", answer=content, **metadata)
    return done("FAIL_FINISH_REASON", **metadata)


def run():
    jobs, guidance = get_jobs()
    key = os.environ.get("DEEPSEEK_KEY")
    if not key:
        raise ValueError("Configured pilot secret is unavailable")
    meter = ConcurrencyMeter()
    with CHECKPOINT.open("x", encoding="utf-8") as results:
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            futures = {pool.submit(evaluate, job, key, meter, guidance): job for job in jobs}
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
    meter_pending.write_text(json.dumps({"peak_requests_in_flight": meter.peak}), encoding="utf-8")
    meter_pending.replace(METER)


def publish():
    target = f"deepseek-cloud/results/{BATCH}.json"
    jobs, _ = get_jobs()
    observed = {}
    if CHECKPOINT.exists():
        for line in CHECKPOINT.read_bytes().splitlines(keepends=True):
            if not line.endswith(b"\n"):
                break
            record = json.loads(line)
            observed[record["source_id"]] = record
    records = [
        observed.get(job["source_id"], {
            "source_id": job["source_id"], "role": job["role"], "model": job["model"],
            "status": "OUTCOME_NOT_RECORDED" if CHECKPOINT.exists() else "NOT_STARTED",
        })
        for job in jobs
    ]
    peak = json.loads(METER.read_text(encoding="utf-8"))["peak_requests_in_flight"] if METER.exists() else None
    envelope = {
        "schema": "deepseek-cloud-results/v1", "batch_id": BATCH,
        "workflow_run_id": int(os.environ["GITHUB_RUN_ID"]),
        "execution_commit": os.environ["GITHUB_SHA"],
        "peak_requests_in_flight": peak, "results": records,
    }
    data = (json.dumps(envelope, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    token = os.environ["RESULT_GITHUB_TOKEN"]
    encoded = base64.b64encode(data).decode("ascii")
    payload = {"message": "Save bounded DeepSeek cloud batch 20261206-13",
               "content": encoded, "branch": BRANCH}
    request = Request(
        f"{GITHUB}/contents/{quote(target)}", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28"},
        method="PUT",
    )
    try:
        with build_opener(NoRedirects()).open(request, timeout=40) as response:
            if response.status != 201:
                raise ValueError("Result creation was not confirmed")
    except HTTPError as error:
        print(json.dumps({"status": "PERSISTENCE_BLOCKED", "http_status": error.code}))
        sys.exit(1)
    counts = dict(collections.Counter(record["status"] for record in records))
    print(json.dumps({"status_counts": counts, "peak_requests_in_flight": peak, "result_path": target}))
    if counts != {"PASS": len(jobs)}:
        sys.exit(1)


if __name__ == "__main__":
    os.umask(0o077)
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF_NAME") != BRANCH:
        sys.exit("Unexpected repository or branch")
    try:
        {"run": run, "publish": publish}[sys.argv[1]]()
    except Exception:
        sys.exit("Batch step blocked. Reconcile this run before any retry.")
