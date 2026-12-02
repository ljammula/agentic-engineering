from model import Request, model_from_env


def _shout(text):
    return text.upper()


def classify(model, text):
    return _shout(model.complete(Request(system="Classify.", prompt=text)).text)


def decide(label):
    return len(label) > 3


def start():
    return "set-up before the run"


start()
if __name__ == "__main__":
    model = model_from_env()
    label = classify(model, "first")
    print("done", label, decide(label))
    classify(model, "second")
