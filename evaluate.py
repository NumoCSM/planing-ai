import random
import time
from concurrent.futures import ThreadPoolExecutor

from config import EVAL_FIRST_STUDENT, EVAL_STUDENTS, PARALLEL_PLANS
from planner.model import ask_model, start_model
from planner.prepare import load_curriculum, prepare
from planner.rules import build_plan, check_plan
from planner.students import make_student


def check_student(cur, k):
    state = make_student(random.Random(k), cur)
    model_input, _ = prepare(cur, state)
    if not model_input["skills"] or not model_input["budget"]:
        return None
    try:
        plan, sec = ask_model(model_input)
    except Exception as e:
        return "failed", f"#{k}: request failed: {e}", None
    try:
        problems = check_plan(plan, model_input)
    except (KeyError, TypeError) as e:
        problems = [f"broken answer: {e}"]
    result = "exact" if plan == build_plan(model_input) else "wrong" if problems else "valid"
    line = (f"#{k} {state['context']['scenario']}, {len(model_input['skills'])} skills, "
            f"days {model_input['day_tasks']}: {result}{': ' + problems[0] if problems else ''}  [{sec:.1f}s]")
    return result, line, sec


def main():
    cur = load_curriculum()
    counts = {"exact": 0, "valid": 0, "wrong": 0, "failed": 0}
    seconds = []
    server = start_model()
    if server is None:
        raise SystemExit("no trained model in out/, run train.py first")
    t0 = time.time()
    try:
        students = range(EVAL_FIRST_STUDENT, EVAL_FIRST_STUDENT + EVAL_STUDENTS)
        with ThreadPoolExecutor(PARALLEL_PLANS) as pool:
            for answer in pool.map(lambda k: check_student(cur, k), students):
                if answer is None:
                    continue
                result, line, sec = answer
                counts[result] += 1
                if sec is not None:
                    seconds.append(sec)
                print(line, flush=True)
    finally:
        server.terminate()
    wall = time.time() - t0

    print(f"\n{sum(counts.values())} students the model never saw")
    print(f"exact like the rules: {counts['exact']}, other but valid: {counts['valid']}, "
          f"wrong (the app falls back to the rules): {counts['wrong']}, failed: {counts['failed']}")
    if seconds:
        print(f"{sum(seconds) / len(seconds):.1f}s per plan, {PARALLEL_PLANS} plans at once: "
              f"{len(seconds) / wall * 60:.0f} plans per minute")


if __name__ == "__main__":
    main()
