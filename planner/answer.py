import math

from config import MINUTE_OPTIONS, MINUTES_PER_TASK
from planner.prepare import prepare
from planner.rules import build_plan, check_plan, main_part


def make_plan(cur, state, ask=None):
    model_input, info = prepare(cur, state)
    plan, source = None, "rules"
    if ask and model_input["skills"] and model_input["budget"]:
        try:
            answer = ask(model_input)
            if not check_plan(answer, model_input):
                plan, source = answer, "model"
        except Exception:
            pass
    return describe(cur, state, info, plan or build_plan(model_input), source)


def describe(cur, state, info, plan, source):
    took = {s["skill"]: s["tasks"] for s in plan["split"]}
    by_id = {s["id"]: s for s in info["plan"]}
    goals = info["goal_topics"]
    chosen = state["minutes"][:len(plan["days"])]
    study_days = sum(1 for m in chosen if m > 0)
    need = sum(s["need"] for s in info["plan"])

    def serves(topic):
        return [topic] if topic in goals else [g for g in goals if topic in cur.ancestors(g)]

    done, days = {}, []
    for d, minutes in zip(plan["days"], chosen):
        items = []
        for it in d["items"]:
            s = by_id[it["skill"]]
            before = done.get(it["skill"], 0)
            done[it["skill"]] = before + it["tasks"]
            mode = ("check" if s["role"] == "check" else "review" if before >= main_part(took[it["skill"]])
                    else "learn" if s["role"] == "learn" else "practice")
            items.append({"skill": it["skill"], "topic": s["topic"], "tasks": it["tasks"], "mode": mode})
        days.append({"day": d["day"], "minutes": sum(i["tasks"] for i in items) * MINUTES_PER_TASK,
                     "rest": minutes == 0, "items": items})

    return {
        "source": source,
        "goal": state["goal"],
        "minutes": {
            "chosen": chosen,
            "planned": [d["minutes"] for d in days],
            "for_everything": math.ceil(need / study_days) * MINUTES_PER_TASK if study_days else None,
            "enough_option": next((m for m in MINUTE_OPTIONS if m // MINUTES_PER_TASK * study_days >= need), None)
            if need else None,
        },
        "covered": round(sum(took.values()) / need, 2) if need else 1.0,
        "skills": [{"skill": s["id"], "topic": s["topic"], "role": s["role"], "accuracy": s["accuracy"],
                    "tasks": took[s["id"]], "need": s["need"], "for": serves(s["topic"])}
                   for s in info["plan"] if s["id"] in took],
        "skipped": [{"skill": s["id"], "topic": s["topic"], "accuracy": s["accuracy"], "why": "no_time"}
                    for s in info["plan"] if s["id"] not in took]
                   + [{"skill": s["id"], "topic": s["topic"], "accuracy": s["accuracy"], "why": s["why"]}
                      for s in info["skipped"]],
        "days": days,
    }
