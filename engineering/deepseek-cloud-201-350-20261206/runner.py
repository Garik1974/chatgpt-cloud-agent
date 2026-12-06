"""Send one fixed slice of Cloud-201–350 and seal complete responses."""

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


REPOSITORY = "Garik1974/chatgpt-cloud-agent"
BRANCH = "codex/deepseek-cloud-201-350-20261206"
BATCH_DIRECTORY = "deepseek-cloud-201-350-20261206"
API = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-v4-pro"
CERT_SHA256 = "736f6b75298f0d6e8078b74ad1d8d77357a5261a906976c26787aaf494778475"
TASK_IDS = tuple(f"CLOUD-{number}" for number in range(201, 351))
GROUP_SIZE = 10
GROUP_COUNT = len(TASK_IDS) // GROUP_SIZE
MAX_INPUT_BYTES = 1024 * 1024
MAX_PROMPT_BYTES = 3600
MAX_RESPONSE_BYTES = 384 * 1024
MAX_ANSWER_BYTES = 13000
MAX_ENVELOPE_BYTES = 170000
MAX_WORKERS = 2
REQUEST_TIMEOUT = 95
PART_SIZE = 3500
FINISH_REASONS = frozenset({
    "stop", "length", "content_filter", "tool_calls", "insufficient_system_resource",
})
FIELDS = ("ФАКТ", "СВИДЕТЕЛЬСТВО", "КРИТЕРИЙ", "ИТОГ")
PRIVATE_VALUE = re.compile(
    r"(?i)\b(?:sk-[a-z0-9]{12,}|github_pat_[a-z0-9_]{12,}|gh[pousr]_[a-z0-9]{12,}"
    r"|Bearer[ \t]+[a-z0-9._-]{12,})\b|https?://"
    r"|[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}"
    r"|(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"
)


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        return None


def token_usage(reply):
    usage = reply.get("usage")
    if not isinstance(usage, dict):
        return {}
    result = {}
    for field in (
        "prompt_tokens", "completion_tokens", "total_tokens",
        "prompt_cache_hit_tokens", "prompt_cache_miss_tokens",
    ):
        number = usage.get(field)
        if type(number) is int and 0 <= number <= 2_000_000:
            result[field] = number
    detail = usage.get("completion_tokens_details")
    number = detail.get("reasoning_tokens") if isinstance(detail, dict) else None
    if type(number) is int and 0 <= number <= 2_000_000:
        result["reasoning_tokens"] = number
    return result


def complete_content(answer, task_id):
    lines = [line.strip() for line in answer.strip().splitlines() if line.strip()]
    if len(lines) < 6 or lines[0] != f"ID: {task_id}" or lines[-1] != f"END {task_id}":
        return False

    sections = []
    for line in lines[1:-1]:
        name, separator, value = line.partition(":")
        if separator and name in FIELDS:
            if not value.strip():
                return False
            sections.append(name)
        elif not sections or line.startswith(("ID:", "END ")):
            return False
    return tuple(sections) == FIELDS


def classify(reply, task_id, http_status, key):
    result = {"id": task_id, "status": "UNEXPECTED_RESPONSE", "http_status": http_status}
    if not isinstance(reply, dict):
        return result

    result["usage"] = token_usage(reply)
    choices = reply.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return result

    choice = choices[0]
    reason = choice.get("finish_reason")
    result["finish_reason"] = reason if isinstance(reason, str) and reason in FINISH_REASONS else "unknown"
    message = choice.get("message")
    if not isinstance(message, dict):
        return result

    content = message.get("content")
    if reason == "content_filter":
        result["status"] = "CONTENT_FILTERED"
    elif reason == "tool_calls" or message.get("tool_calls") or message.get("function_call"):
        result["status"] = "UNEXPECTED_TOOL_REQUEST"
    elif content is None or (isinstance(content, str) and not content.strip()):
        result["status"] = "EMPTY_LIMIT" if reason == "length" else "EMPTY_ANSWER"
    elif not isinstance(content, str):
        result["status"] = "INVALID_ANSWER_TYPE"
    elif len(json.dumps(content, ensure_ascii=False).encode("utf-8")) > MAX_ANSWER_BYTES:
        result["status"] = "OVERSIZE_ANSWER"
    elif key in content or PRIVATE_VALUE.search(content):
        result["status"] = "OUTPUT_REJECTED"
    elif reason == "length":
        result["status"] = "PARTIAL_LIMIT"
    elif http_status != 200 or reason != "stop":
        result["status"] = "UNEXPECTED_FINISH"
    elif not complete_content(content, task_id):
        result["status"] = "INCOMPLETE_FORMAT"
    else:
        result["status"] = "DONE"
        result["answer"] = content
    return result


def request_once(job, key):
    task_id = job["id"]
    body = {
        "model": MODEL,
        "max_tokens": 2600,
        "stream": False,
        "thinking": {"type": "enabled"},
        "reasoning_effort": "low",
        "messages": [
            {
                "role": "system",
                "content": (
                    "Дай короткий статический инженерный результат на русском. "
                    "Не используй инструменты, веб-поиск, чтение ссылок или внешние действия. "
                    "Не выдумывай факты о действующем продукте. Не включай реальные данные, "
                    "адреса, ссылки, секреты или исполняемый код. Неизвестное отмечай HOLD. "
                    "Верни ровно этот порядок полей простым текстом без Markdown: "
                    f"ID: {task_id}, ФАКТ:, СВИДЕТЕЛЬСТВО:, КРИТЕРИЙ:, ИТОГ:. "
                    "Каждое поле начинается с новой строки и имеет непустое содержание. "
                    f"Последняя отдельная строка: END {task_id}."
                ),
            },
            {"role": "user", "content": job["prompt"]},
        ],
    }
    request = Request(
        API,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        opener = build_opener(ProxyHandler({}), NoRedirects())
        with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
            http_status = response.getcode()
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        status = error.code
        error.close()
        return {"id": task_id, "status": "HTTP_ERROR", "http_status": status}
    except (URLError, OSError, TimeoutError):
        return {"id": task_id, "status": "TRANSPORT_OUTCOME_UNKNOWN"}

    if len(raw) > MAX_RESPONSE_BYTES:
        return {"id": task_id, "status": "OVERSIZE_RESPONSE", "http_status": http_status}
    try:
        return classify(json.loads(raw.decode("utf-8")), task_id, http_status, key)
    except (ValueError, UnicodeError, RecursionError):
        return {"id": task_id, "status": "INVALID_RESPONSE", "http_status": http_status}


def load_group(batch, group):
    with (batch / "jobs.json").open("rb") as source:
        raw = source.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Work-item file exceeds limit")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or set(data) != {"schema", "jobs"}:
        raise ValueError("Invalid work-item file")
    jobs = data["jobs"]
    if data["schema"] != "engineering-delivery/v1" or not isinstance(jobs, list) or len(jobs) != len(TASK_IDS):
        raise ValueError("Unexpected work-item schema or count")
    for job, task_id in zip(jobs, TASK_IDS):
        if not isinstance(job, dict) or set(job) != {"id", "prompt"} or job["id"] != task_id:
            raise ValueError("Unexpected work-item ID")
        prompt = job["prompt"]
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
            raise ValueError("Unexpected work-item prompt")
        if PRIVATE_VALUE.search(prompt):
            raise ValueError("Work-item prompt contains an excluded literal")

    first = GROUP_SIZE * group
    return jobs[first:first + GROUP_SIZE]


def sealing_command(batch):
    recipient = batch / "receiver.pem"
    with recipient.open("rb") as source:
        certificate = source.read(16385)
    if len(certificate) > 16384 or hashlib.sha256(certificate).hexdigest() != CERT_SHA256:
        raise ValueError("Unexpected recipient certificate")
    openssl = Path("/usr/bin/openssl")
    if not openssl.is_file() or not os.access(openssl, os.X_OK):
        raise ValueError("Sealed return channel unavailable")
    return [str(openssl), "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(recipient)]


def seal(command, answers):
    clear = json.dumps(
        {"schema": "engineering-replies/v1", "answers": answers},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    if not 0 < len(clear) < MAX_ENVELOPE_BYTES:
        raise ValueError("Reply set exceeds limit")
    sealed = subprocess.run(
        command,
        input=clear,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        timeout=20,
        check=True,
    ).stdout
    if not 0 < len(sealed) <= MAX_ENVELOPE_BYTES:
        raise ValueError("Encrypted reply set exceeds limit")
    return sealed


def main():
    os.umask(0o077)
    expected = {
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_REF_NAME": BRANCH,
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_RUN_ATTEMPT": "1",
    }
    if any(os.environ.get(name) != value for name, value in expected.items()):
        raise ValueError("Unexpected GitHub context")

    group_name = os.environ.get("GROUP_INDEX", "")
    if not re.fullmatch(r"0|[1-9][0-9]?", group_name) or int(group_name) >= GROUP_COUNT:
        raise ValueError("Unexpected group index")
    group = int(group_name)
    batch = Path(os.environ["RUNNER_TEMP"]) / BATCH_DIRECTORY
    jobs = load_group(batch, group)
    command = sealing_command(batch)
    key = os.environ.pop("DEEPSEEK_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9._-]{16,256}", key):
        raise ValueError("Required secret unavailable")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        answers = list(pool.map(lambda job: request_once(job, key), jobs))
    sealed = seal(command, answers)

    encoded = base64.b64encode(sealed).decode("ascii")
    parts = [encoded[i:i + PART_SIZE] for i in range(0, len(encoded), PART_SIZE)]
    summary = {
        "group": group,
        "jobs": [{name: value for name, value in answer.items() if name != "answer"} for answer in answers],
        "parts": len(parts),
        "sha256": hashlib.sha256(sealed).hexdigest(),
    }
    print("ENGINEERING_RESULT " + json.dumps(summary, ensure_ascii=True))
    for index, part in enumerate(parts):
        print(f"ENGINEERING_CMS {index:03d} {part}", flush=True)

    if any(answer["status"] != "DONE" for answer in answers):
        raise ValueError("One or more answers require review")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Engineering workflow stopped safely")
