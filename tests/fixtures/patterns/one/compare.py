WITHOUT = "Ask once and use the reply."
WITH = "Ask, check in code, then ask again."
CASES = [{"id": "c1", "q": "one", "answer": "1"}, {"id": "c2", "q": "two", "answer": "2"}]


def without(complete, case):
    return complete("s", case["q"])


def with_pattern(complete, case):
    return complete("s", case["q"])


def correct(answer, case):
    return answer == case["answer"]
