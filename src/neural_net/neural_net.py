import json
import subprocess
import time
import urllib.request

from settings import LLAMA_PORT, LLAMA_SERVER, MODEL_FILE, PARALLEL_PLANS, TOKENS_PER_PLAN

PROMPT = ("You are a math study planner. Split the budget between the skills in the given order, "
          "then fill each day up to its task limit; a day with limit 0 is a rest day. Answer with JSON.")

URL = f"http://localhost:{LLAMA_PORT}"


class NeuralNet:
    def __init__(self):
        if not MODEL_FILE.exists():
            raise SystemExit(f"no model at {MODEL_FILE}")
        command = [str(LLAMA_SERVER), "-m", str(MODEL_FILE), "--port", str(LLAMA_PORT), "-ngl", "99",
                   "-np", str(PARALLEL_PLANS), "-c", str(PARALLEL_PLANS * TOKENS_PER_PLAN), "--jinja"]
        self.process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for second in range(180):
            if self.is_ready():
                return
            time.sleep(1)
        self.process.kill()
        raise SystemExit("llama-server did not start")

    def is_ready(self):
        try:
            urllib.request.urlopen(f"{URL}/health", timeout=2).close()
            return True
        except OSError:
            return False

    def make_plan(self, model_input):
        body = {
            "messages": chat_messages(model_input),
            "temperature": 0,
            "max_tokens": 3000,
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "plan", "schema": answer_schema(model_input)}},
            "chat_template_kwargs": {"enable_thinking": False},
        }
        request = urllib.request.Request(f"{URL}/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=300) as response:
            reply = json.load(response)
        return json.loads(reply["choices"][0]["message"]["content"])

    def close(self):
        self.process.terminate()


def chat_messages(model_input, plan=None):
    messages = [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": json.dumps(model_input, separators=(",", ":"))},
    ]
    if plan is not None:
        messages.append({"role": "assistant", "content": json.dumps(plan, separators=(",", ":"))})
    return messages


def answer_schema(model_input):
    skill_ids = [skill["id"] for skill in model_input["skills"]]
    day_count = len(model_input["day_tasks"])
    skill = {"type": "string", "enum": skill_ids}
    number = {"type": "integer"}
    split_part = json_object({"skill": skill, "tasks": number, "left": number})
    day_item = json_object({"skill": skill, "tasks": number})
    day = json_object({"day": number, "items": {"type": "array", "items": day_item}})
    return json_object({
        "split": {"type": "array", "items": split_part},
        "days": {"type": "array", "items": day, "minItems": day_count, "maxItems": day_count},
    })


def json_object(properties):
    return {"type": "object", "properties": properties, "required": list(properties.keys()),
            "additionalProperties": False}
