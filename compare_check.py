"""The "comparisons valid" check: each compare.py is complete and each results/<label>.json is consistent with it."""
import json
import math
import re
from pathlib import Path

from compare_load import ATTRIBUTES, load_compare
from cost import PRICE_KEYS

LABEL = re.compile(r"[a-z0-9-]+")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
ADAPTERS = {"claude-cli", "codex-cli", "openai"}
HEADER = ("pattern", "label", "adapter", "model", "date", "cases", "runs")
ARM_COUNTS = ("correct", "errors", "calls", "retries", "input_tokens", "cached_input_tokens", "output_tokens")
ARMS = ("without", "with")


def is_count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def check_module(root, pid):
    """(problems, case ids) for patterns/<pid>/compare.py."""
    label = f"compare {pid}"
    try:
        module = load_compare(root, pid)
    except Exception as exc:  # any failure to import is the finding
        return [f"{label}: not importable ({type(exc).__name__}: {exc})"], None
    missing = [a for a in ATTRIBUTES if not hasattr(module, a)]
    if missing:
        return [f"{label}: missing {', '.join(missing)}"], None
    problems = [f"{label}: {n} must be a non-empty string" for n in ("WITHOUT", "WITH")
                if not (isinstance(getattr(module, n), str) and getattr(module, n).strip())]
    problems += [f"{label}: {n} must be callable" for n in ("without", "with_pattern", "correct")
                 if not callable(getattr(module, n))]
    ids, case_problems = case_ids(label, module.CASES)
    return problems + case_problems, ids


def case_ids(label, cases):
    if not (isinstance(cases, list) and cases):
        return None, [f"{label}: CASES must be a non-empty list"]
    ids = [c.get("id") if isinstance(c, dict) else None for c in cases]
    problems = [f"{label}: every case needs a non-empty string id" for i in ids if not (isinstance(i, str) and i)][:1]
    problems += [f"{label}: duplicate case id {i}" for i in sorted({i for i in ids if ids.count(i) > 1} - {None}, key=str)]
    return ids, problems


def check_header(label, result, pid, stem):
    problems = [f"{label}: keys must be exactly {', '.join(HEADER)}"] if list(result) != list(HEADER) else []
    expected = (("pattern", pid), ("label", stem))
    problems += [f"{label}: {key} must be {value!r}" for key, value in expected if result.get(key) != value]
    if not LABEL.fullmatch(str(result.get("label"))):
        problems.append(f"{label}: label must match [a-z0-9-]+")
    if result.get("adapter") not in ADAPTERS:
        problems.append(f"{label}: adapter must be one of {sorted(ADAPTERS)}")
    if not (isinstance(result.get("model"), str) and result["model"]):
        problems.append(f"{label}: model must be a non-empty string")
    if not (isinstance(result.get("date"), str) and DATE.fullmatch(result["date"])):
        problems.append(f"{label}: date must be YYYY-MM-DD")
    return problems


def check_arm(label, arm, row, cases):
    where = f"{label} arms.{arm}"
    if not (isinstance(row, dict) and set(row) == {*ARM_COUNTS, "seconds"}):
        return [f"{where}: keys must be {', '.join((*ARM_COUNTS, 'seconds'))}"]
    problems = [f"{where}: {k} must be an integer >= 0" for k in ARM_COUNTS if not is_count(row[k])]
    if not (isinstance(row["seconds"], (int, float)) and not isinstance(row["seconds"], bool) and row["seconds"] >= 0):
        problems.append(f"{where}: seconds must be a number >= 0")
    if not problems and row["correct"] + row["errors"] > cases:
        problems.append(f"{where}: correct + errors exceeds cases")
    return problems


def check_case_row(label, index, arm, row):
    where = f"{label} per_case[{index}].{arm}"
    if not (isinstance(row, dict) and set(row) == {"correct", "error", "calls"}):
        return [f"{where}: keys must be correct, error, calls"]
    problems = [f"{where}: correct must be true or false"] if not isinstance(row["correct"], bool) else []
    problems += [f"{where}: error must be null or a string"] if not (row["error"] is None or isinstance(row["error"], str)) else []
    problems += [f"{where}: calls must be an integer >= 0"] if not is_count(row["calls"]) else []
    if row["correct"] is True and row["error"] is not None:
        problems.append(f"{where}: a correct run cannot have an error")
    return problems


def check_per_case(label, per_case, ids):
    if not isinstance(per_case, list):
        return [f"{label}: per_case must be a list"]
    if [c.get("id") if isinstance(c, dict) else None for c in per_case] != ids:
        return [f"{label}: per_case ids must equal the compare.py case ids, in order"]
    problems = []
    for i, case in enumerate(per_case):
        for arm in ARMS:
            problems += check_case_row(label, i, arm, case.get(arm))
    return problems


def check_totals(label, run):
    """Each arm's correct, errors and calls equal the sums over per_case (assumes the rows are well formed)."""
    problems = []
    for arm in ARMS:
        rows = [c[arm] for c in run["per_case"]]
        sums = {"correct": sum(r["correct"] for r in rows), "errors": sum(r["error"] is not None for r in rows),
                "calls": sum(r["calls"] for r in rows)}
        problems += [f"{label} arms.{arm}.{k}: {run['arms'][arm][k]} but per_case sums to {v}"
                     for k, v in sums.items() if run["arms"][arm][k] != v]
    return problems


def check_run(label, run, cases, ids):
    """One repeat: {arms, per_case} validated like a whole document was before repeats existed."""
    if not (isinstance(run, dict) and list(run) == ["arms", "per_case"]):
        return [f"{label}: keys must be arms, per_case"]
    per_case = run["per_case"]
    problems = []
    if not (isinstance(per_case, list) and cases == len(per_case)):
        problems.append(f"{label}: cases must equal the number of per_case rows")
    arms = run["arms"] if isinstance(run["arms"], dict) else {}
    for arm in ARMS:
        problems += check_arm(label, arm, arms.get(arm), cases)
    if ids is not None:
        problems += check_per_case(label, per_case, ids)
    return problems or (check_totals(label, run) if ids is not None else [])


def check_result(pid, path, ids):
    label = f"result {pid}/{Path(path).name}"
    try:
        result = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{label}: unreadable ({type(exc).__name__})"]
    if not isinstance(result, dict):
        return [f"{label}: must be a JSON object"]
    problems = check_header(label, result, pid, Path(path).stem)
    runs = result.get("runs")
    if not (isinstance(runs, list) and runs):
        return problems + [f"{label}: runs must be a non-empty list"]
    cases = result["cases"] if is_count(result.get("cases")) else 0
    for index, run in enumerate(runs):
        problems += check_run(f"{label} runs[{index}]", run, cases, ids)
    return problems


def is_price(value):
    """A finite number >= 0 (JSON allows Infinity and NaN, which would make every cost meaningless)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def check_price_entry(label, entry):
    if not isinstance(entry, dict):
        return [f"{label}: must be an object"]
    problems = [f"{label}: keys must be exactly model, {', '.join(PRICE_KEYS)}, source, checked"] \
        if set(entry) != {"model", *PRICE_KEYS, "source", "checked"} else []
    if not (isinstance(entry.get("model"), str) and entry["model"]):
        problems.append(f"{label}: model must be a non-empty string")
    problems += [f"{label}: {k} must be a number >= 0" for k in PRICE_KEYS if not is_price(entry.get(k))]
    if not (isinstance(entry.get("source"), str) and entry["source"].startswith("https://")):
        problems.append(f"{label}: source must start with https://")
    if not (isinstance(entry.get("checked"), str) and DATE.fullmatch(entry["checked"])):
        problems.append(f"{label}: checked must be YYYY-MM-DD")
    return problems


def check_prices(root):
    """prices.json (when present) is well formed, and every result label under patterns/*/results/ has a price."""
    path = Path(root) / "prices.json"
    prices = {}
    if path.is_file():
        try:
            prices = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return [f"prices.json: unreadable ({type(exc).__name__})"]
        if not isinstance(prices, dict):
            return ["prices.json: must be a JSON object"]
    problems = []
    for label, entry in prices.items():
        problems += check_price_entry(f"prices.json {label}", entry)
    for result in sorted((Path(root) / "patterns").glob("*/results/*.json")):
        if result.stem not in prices:
            problems.append(f"result {result.parent.parent.name}/{result.name}: no price for label {result.stem} in prices.json")
    return problems


def check_comparisons(root):
    problems = check_prices(root)
    for folder in sorted(p for p in (Path(root) / "patterns").glob("*") if p.is_dir()):
        results = sorted((folder / "results").glob("*.json"))
        if not (folder / "compare.py").is_file():
            problems += [f"result {folder.name}/{r.name}: the pattern has no compare.py" for r in results]
            continue
        module_problems, ids = check_module(root, folder.name)
        problems += module_problems
        for path in results:
            problems += check_result(folder.name, path, ids)
    return problems
