"""Send bounded engineering requests and seal answers for the local recipient."""
import base64
import collections
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPO = "Garik1974/chatgpt-cloud-agent"
BRANCH = "codex/portable-release-verify-20261206"
PROVIDER = "https://api.deepseek.com/chat/completions"
ENGINE = "deepseek-v4-pro"
BATCH = Path(os.environ["RUNNER_TEMP"]) / "portable-release-verify-20261206"


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        return None


def resolve_one(task, key):
    body = {
        "model": ENGINE,
        "max_tokens": 6200,
        "stream": False,
        "thinking": {"type": "enabled"},
        "reasoning_effort": "high",
        "messages": [
            {"role": "system", "content": "Ты инженер сопровождения. Ты получаешь только общие технические требования. Не выдумывай факты о действующем продукте или среде. Не предлагай ослабление защит, не запрашивай секреты. Дай полезный законченный результат для рассмотрения инженером."},
            {"role": "user", "content": task["prompt"]},
        ],
    }
    request = Request(PROVIDER, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                      method="POST")
    try:
        with build_opener(NoRedirects()).open(request, timeout=100) as response:
            raw = response.read(384 * 1024 + 1)
        if len(raw) > 384 * 1024:
            return {"id": task["id"], "status": "OVERSIZE"}
        result = json.loads(raw)
        choice = result["choices"][0]
        answer = choice["message"]["content"]
    except HTTPError as error:
        return {"id": task["id"], "status": "HTTP_ERROR", "http_status": error.code}
    except (URLError, OSError, TimeoutError, ValueError, UnicodeError, KeyError, IndexError, TypeError):
        return {"id": task["id"], "status": "UNKNOWN_OUTCOME"}
    if not isinstance(answer, str) or not answer.strip() or len(answer.encode("utf-8")) > 50000:
        return {"id": task["id"], "status": "NO_USABLE_ANSWER"}
    if key in answer:
        return {"id": task["id"], "status": "OUTPUT_REJECTED"}
    return {"id": task["id"], "status": "DONE" if choice.get("finish_reason") == "stop" else "PARTIAL",
            "answer": answer}


def main():
    os.umask(0o077)
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF_NAME") != BRANCH:
        raise ValueError("Unexpected repository or branch")
    data = json.loads((BATCH / "jobs.json").read_text(encoding="utf-8"))
    tasks = data["jobs"]
    if data["schema"] != "engineering-delivery/v1" or [t["id"] for t in tasks] != ["ENG-01", "ENG-02", "ENG-03"]:
        raise ValueError("Unexpected work items")
    if any(not 0 < len(t["prompt"].encode("utf-8")) <= 3600 for t in tasks):
        raise ValueError("Unexpected work item size")
    key = os.environ.get("DEEPSEEK_KEY")
    ssl = Path("/usr/bin/openssl")
    if not key or not ssl.is_file() or not os.access(ssl, os.X_OK):
        raise ValueError("Unable to use configured API or sealed return channel")
    answers = []
    blocked = False
    for task in tasks:
        solved = {"id": task["id"], "status": "NOT_STARTED"} if blocked else resolve_one(task, key)
        answers.append(solved)
        blocked = blocked or solved.get("http_status") in (401, 402, 403, 429)
    envelope = json.dumps({"schema": "engineering-replies/v1", "answers": answers},
                          ensure_ascii=False).encode("utf-8")
    cms = subprocess.run(
        [str(ssl), "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(BATCH / "receiver.pem")],
        input=envelope, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, timeout=20, check=True,
    ).stdout
    if not 0 < len(cms) <= 165000:
        raise ValueError("Invalid encrypted reply size")
    encoded = base64.b64encode(cms).decode("ascii")
    parts = [encoded[i:i+3500] for i in range(0, len(encoded), 3500)]
    print("ENGINEERING_RESULT " + json.dumps({"counts": dict(collections.Counter(a["status"] for a in answers)),
                                               "parts": len(parts), "sha256": hashlib.sha256(cms).hexdigest()}))
    for index, part in enumerate(parts):
        print(f"ENGINEERING_CMS {index:03d} {part}")
    if any(answer["status"] != "DONE" for answer in answers):
        raise ValueError("One or more work items require review")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Engineering workflow stopped safely")
