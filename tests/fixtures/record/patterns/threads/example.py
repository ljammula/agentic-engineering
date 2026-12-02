from concurrent.futures import ThreadPoolExecutor

from model import Request, model_from_env


def classify(model, text):
    return model.complete(Request(system="s", prompt=text)).text


def run(model):
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(lambda t: classify(model, t), ["a", "b", "c", "d"]))


if __name__ == "__main__":
    print("done", len(run(model_from_env())))
