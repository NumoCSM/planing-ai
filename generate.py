import json
import random
import time
from collections import Counter

from config import PLANS_FILE, STUDENTS_TO_GENERATE
from planner.answer import make_plan
from planner.prepare import load_curriculum, messages, prepare
from planner.rules import build_plan, check_plan
from planner.students import make_student


def show(cur, state):
    plan = make_plan(cur, state)
    m = plan["minutes"]
    print(f"{state['grade']}. klase, week {state['week']}, {state['context']['scenario']}, goal {', '.join(state['goal'])}")
    print(f"  minutes chosen {m['chosen']}, planned {m['planned']}; covers {plan['covered']:.0%}, "
          f"everything on 10 needs {m['for_everything']} min per study day")
    for s in plan["skills"]:
        acc = "new" if s["accuracy"] is None else f"{s['accuracy']:.0%}"
        print(f"  {s['role']:7}{s['skill']:9}{acc:>5}  {s['tasks']}/{s['need']} tasks, for {', '.join(s['for'])}")
    print("  skipped: " + ", ".join(f"{n} {why}" for why, n in Counter(s["why"] for s in plan["skipped"]).items()))
    for d in plan["days"]:
        what = ", ".join(f"{i['skill']} {i['mode']} x{i['tasks']}" for i in d["items"])
        print(f"  day {d['day']}: {'rest' if d['rest'] else what or 'free'}")
    print(flush=True)


def main():
    cur = load_curriculum()
    PLANS_FILE.parent.mkdir(parents=True, exist_ok=True)
    t0, kept, cut = time.time(), 0, 0
    with PLANS_FILE.open("w", encoding="utf-8") as f:
        for k in range(STUDENTS_TO_GENERATE):
            state = make_student(random.Random(k), cur)
            model_input, _ = prepare(cur, state)
            if not model_input["skills"] or not model_input["budget"]:
                continue
            plan = build_plan(model_input)
            problems = check_plan(plan, model_input)
            if problems:
                raise SystemExit(f"student {k}: the rules broke their own plan: {problems[0]}")
            f.write(json.dumps({"messages": messages(model_input, plan),
                                "meta": {"student": k, **state["context"]}}, ensure_ascii=False) + "\n")
            kept += 1
            cut += sum(s["tasks"] for s in plan["split"]) < sum(s["need"] for s in model_input["skills"])
            if k < 3:
                show(cur, state)
            if k % 10000 == 0 and k:
                print(f"{k} students...", flush=True)
    print(f"{kept} plans in {time.time() - t0:.0f}s -> {PLANS_FILE}")
    print(f"the chosen time was too short for everything in {cut / kept:.0%} of them")


if __name__ == "__main__":
    main()
