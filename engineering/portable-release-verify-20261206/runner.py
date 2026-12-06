"""Submit one approved queue-finalization task and return a sealed reply with diagnostics."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPOSITORY = "Garik1974/chatgpt-cloud-agent"
BRANCH = "codex/deepseek-cloud-queue-finalization-20261206"
API = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-v4-pro"
TASK_ID = "CLOUD-QUEUE-FINALIZATION-03"
MAX_RESPONSE_BYTES = 512 * 1024
MAX_ANSWER_BYTES = 50000
FINISH_REASONS = frozenset({"stop", "length", "content_filter", "tool_calls", "insufficient_system_resource"})


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        return None


def token_usage(reply):
    usage = reply.get("usage")
    if not isinstance(usage, dict):
        return {}
    result = {}
    for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
        number = usage.get(field)
        if type(number) is int and 0 <= number <= 2_000_000:
            result[field] = number
    detail = usage.get("completion_tokens_details")
    number = detail.get("reasoning_tokens") if isinstance(detail, dict) else None
    if type(number) is int and 0 <= number <= 2_000_000:
        result["reasoning_tokens"] = number
    return result


def classify(reply, http_status, key):
    result = {"id": TASK_ID, "status": "UNEXPECTED_RESPONSE", "http_status": http_status}
    if not isinstance(reply, dict):
        return result
    result["usage"] = token_usage(reply)
    choices = reply.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return result
    choice = choices[0]
    reason = choice.get("finish_reason")
    result["finish_reason"] = reason if isinstance(reason, str) and reason in FINISH_REASONS else "unknown"
    message = choice.get("message")
    if not isinstance(message, dict):
        return result
    answer = message.get("content")
    if reason == "content_filter":
        result["status"] = "CONTENT_FILTERED"
    elif answer is None or (isinstance(answer, str) and not answer.strip()):
        result["status"] = "EMPTY_LIMIT" if reason == "length" else "EMPTY_ANSWER"
    elif not isinstance(answer, str):
        result["status"] = "INVALID_ANSWER_TYPE"
    elif len(answer.encode("utf-8")) > MAX_ANSWER_BYTES:
        result["status"] = "OVERSIZE_ANSWER"
    elif key in answer:
        result["status"] = "OUTPUT_REJECTED"
    elif reason == "length":
        result["status"] = "PARTIAL_LIMIT"
    elif reason == "stop" and answer.strip().splitlines()[-1].strip() == f"END {TASK_ID}":
        result["status"] = "DONE"
        result["answer"] = answer
    elif reason == "stop":
        result["status"] = "MISSING_END"
    else:
        result["status"] = "UNEXPECTED_FINISH"
    return result


def request_once(prompt, key):
    body = {
        "model": MODEL,
        "max_tokens": 8000,
        "stream": False,
        "thinking": {"type": "enabled"},
        "reasoning_effort": "low",
        "messages": [
            {"role": "system", "content": "Подготовь компактный, пригодный к независимой проверке инженерный результат. Не выдумывай факты о действующем продукте, не запрашивай секреты, не ослабляй защиту. Не выполняй внешних действий."},
            {"role": "user", "content": prompt},
        ],
    }
    request = Request(API, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                      method="POST")
    try:
        with build_opener(NoRedirects()).open(request, timeout=110) as response:
            http_status = response.getcode()
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        return {"id": TASK_ID, "status": "HTTP_ERROR", "http_status": error.code}
    except (URLError, OSError, TimeoutError):
        return {"id": TASK_ID, "status": "TRANSPORT_OUTCOME_UNKNOWN"}
    if len(raw) > MAX_RESPONSE_BYTES:
        return {"id": TASK_ID, "status": "OVERSIZE_RESPONSE", "http_status": http_status}
    try:
        return classify(json.loads(raw), http_status, key)
    except (ValueError, UnicodeError):
        return {"id": TASK_ID, "status": "INVALID_RESPONSE", "http_status": http_status}


def main():
    os.umask(0o077)
    if os.environ.get("GITHUB_REPOSITORY") != REPOSITORY or os.environ.get("GITHUB_REF_NAME") != BRANCH:
        raise ValueError("Unexpected repository or branch")
    batch = Path(os.environ["RUNNER_TEMP"]) / "deepseek-cloud-queue-finalization-20261206"
    data = json.loads((batch / "jobs.json").read_text(encoding="utf-8"))
    jobs = data["jobs"]
    if data["schema"] != "engineering-delivery/v1" or [job["id"] for job in jobs] != [TASK_ID]:
        raise ValueError("Unexpected work items")
    prompt = jobs[0]["prompt"]
    if not isinstance(prompt, str) or not 0 < len(prompt.encode("utf-8")) <= 3600:
        raise ValueError("Unexpected prompt")
    key = os.environ.get("DEEPSEEK_KEY")
    openssl = Path("/usr/bin/openssl")
    if not key or not openssl.is_file() or not os.access(openssl, os.X_OK):
        raise ValueError("Required secret or sealed return channel unavailable")
    answer = request_once(prompt, key)
    clear = json.dumps({"schema": "engineering-replies/v1", "answers": [answer]}, ensure_ascii=False).encode("utf-8")
    sealed = subprocess.run(
        [str(openssl), "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(batch / "receiver.pem")],
        input=clear, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, timeout=20, check=True,
    ).stdout
    if not 0 < len(sealed) <= 165000:
        raise ValueError("Invalid encrypted reply size")
    encoded = base64.b64encode(sealed).decode("ascii")
    parts = [encoded[i:i+3500] for i in range(0, len(encoded), 3500)]
    summary = {k: v for k, v in answer.items() if k != "answer"}
    summary.update(parts=len(parts), sha256=hashlib.sha256(sealed).hexdigest())
    print("ENGINEERING_RESULT " + json.dumps(summary, ensure_ascii=True))
    for index, part in enumerate(parts):
        print(f"ENGINEERING_CMS {index:03d} {part}")
    if answer["status"] != "DONE":
        raise ValueError("Engineering answer not completed")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Engineering workflow stopped safely")
