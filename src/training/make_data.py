import json

from curriculum.curriculum import Curriculum
from neural_net.neural_net import chat_messages
from planning.needs import find_needs, make_model_input
from planning.rules import find_mistakes, plan_by_rules
from training.settings import DATA_FILE, STUDENTS
from training.students import make_student


def main():
    curriculum = Curriculum()
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    examples = 0
    with DATA_FILE.open("w", encoding="utf-8") as file:
        for number in range(STUDENTS):
            if number % 10000 == 0:
                print(f"{number} students...", flush=True)
            student = make_student(number, curriculum)
            needs = find_needs(curriculum, student)
            model_input = make_model_input(needs, student["minutes"])
            if not model_input["skills"] or not model_input["budget"]:
                continue
            plan = plan_by_rules(model_input)
            if find_mistakes(plan, model_input):
                raise SystemExit(f"student {number}: the rules broke their own plan")
            file.write(json.dumps({"messages": chat_messages(model_input, plan)}) + "\n")
            examples += 1
    print(f"{examples} examples -> {DATA_FILE}")
