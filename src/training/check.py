import time
from concurrent.futures import ThreadPoolExecutor

from curriculum.curriculum import Curriculum
from neural_net.neural_net import NeuralNet
from planning.needs import find_needs, make_model_input
from planning.rules import find_mistakes, plan_by_rules
from settings import PARALLEL_PLANS
from training.settings import CHECK_FIRST_STUDENT, CHECK_STUDENTS
from training.students import make_student


def check_student(number, curriculum, neural_net):
    student = make_student(number, curriculum)
    needs = find_needs(curriculum, student)
    model_input = make_model_input(needs, student["minutes"])
    if not model_input["skills"] or not model_input["budget"]:
        return None
    try:
        plan = neural_net.make_plan(model_input)
    except Exception as error:
        return "failed", f"#{number}: request failed: {error}"
    try:
        mistakes = find_mistakes(plan, model_input)
    except (KeyError, TypeError) as error:
        mistakes = [f"broken answer: {error}"]
    if plan == plan_by_rules(model_input):
        verdict = "exact"
    elif mistakes:
        verdict = "wrong"
    else:
        verdict = "valid"
    message = f"#{number}: {verdict}"
    if mistakes:
        message += f" {mistakes[0]}"
    return verdict, message


def main():
    curriculum = Curriculum()
    neural_net = NeuralNet()
    counts = {"exact": 0, "valid": 0, "wrong": 0, "failed": 0}
    start = time.time()
    numbers = list(range(CHECK_FIRST_STUDENT, CHECK_FIRST_STUDENT + CHECK_STUDENTS))
    try:
        with ThreadPoolExecutor(PARALLEL_PLANS) as pool:
            results = pool.map(check_student, numbers, [curriculum] * len(numbers), [neural_net] * len(numbers))
            for result in results:
                if result is not None:
                    verdict, message = result
                    counts[verdict] += 1
                    print(message, flush=True)
    finally:
        neural_net.close()
    minutes = (time.time() - start) / 60
    print()
    print(f"exact: {counts['exact']}, valid: {counts['valid']}, wrong: {counts['wrong']}, failed: {counts['failed']}")
    print(f"{sum(counts.values()) / minutes:.0f} plans per minute")
