import json
import subprocess
import time
import urllib.request

from config import LLAMA_PORT, LLAMA_SERVER, MAX_TOKENS, MODEL_DIR, OUT_DIR, PARALLEL_PLANS
from planner.prepare import messages, schema_for


def find_gguf():
    files = [f for d in (OUT_DIR, MODEL_DIR) if d.exists() for f in d.rglob("*.gguf")
             if "mmproj" not in f.name.lower()]
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def start_model():
    gguf = find_gguf()
    if gguf is None:
        return None
    print(f"small model: {gguf}", flush=True)
    proc = subprocess.Popen([str(LLAMA_SERVER), "-m", str(gguf), "--port", str(LLAMA_PORT), "-ngl", "99",
                             "-np", str(PARALLEL_PLANS), "-c", str(PARALLEL_PLANS * MAX_TOKENS), "--jinja"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"http://localhost:{LLAMA_PORT}/health", timeout=2):
                return proc
        except OSError:
            time.sleep(1)
    proc.kill()
    raise SystemExit("llama-server did not start")


def ask_model(model_input):
    body = {
        "messages": messages(model_input),
        "temperature": 0,
        "max_tokens": 3000,
        "response_format": {"type": "json_schema", "json_schema": {"name": "plan", "schema": schema_for(model_input)}},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(f"http://localhost:{LLAMA_PORT}/v1/chat/completions",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=300) as resp:
        answer = json.load(resp)
    return json.loads(answer["choices"][0]["message"]["content"]), time.time() - t
