"""With and without the agent loop, on 20 questions that need stored facts and exact large-number arithmetic.

Each case brings its own small fact table. Without: the facts sit in the prompt and the model does the arithmetic
itself. With: the model must `lookup` each fact and run the sum through the code `calculator`.
"""
import re

from .example import run

WITHOUT = "One call: the facts are written in the prompt, the model reasons briefly and does the arithmetic itself."
WITH = "The agent loop: the model looks each fact up and sends the arithmetic to the code calculator, up to 6 steps."
SYSTEM = (
    "Answer the question from the facts given. Think briefly, then finish with one last line in exactly "
    "this form: Answer: <number only>"
)
FINAL_FORMAT = "Give the Final Answer as one number only, with no working."
ANSWER_LINE = re.compile(r"^\s*\**Answer:\**\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")

CASES = [
    {"id": "al01", "answer": 3445120, "question": (
        "How many grams of good produce are left in the Orlen depot, after the spoiled grams are removed from the total?"),
     "facts": {
         "crates stored in the orlen depot": "4862",
         "grams of produce per crate": "735",
         "grams of spoiled produce in the orlen depot": "128450",
     }},
    {"id": "al02", "answer": 16951565, "question": (
        "What was the Calder ferry's net fare income in cents for the season, after refunds?"),
     "facts": {
         "passengers carried by the calder ferry this season": "38417",
         "fare per passenger in cents": "465",
         "cents refunded to passengers this season": "912340",
     }},
    {"id": "al03", "answer": 6327617, "question": (
        "How many pages of the Halden library are still readable, once the torn pages are taken off?"),
     "facts": {
         "books in the halden library": "21586",
         "pages per book on average in the halden library": "312",
         "torn pages in the halden library": "407215",
     }},
    {"id": "al04", "answer": 6725520, "question": (
        "How many liters of rain water does the Veshan reservoir hold at the end of the storm, after evaporation?"),
     "facts": {
         "surface area of the veshan reservoir in square meters": "52430",
         "millimeters of rain in the veshan storm": "164",
         "liters evaporated from the veshan reservoir": "1873000",
     }},
    {"id": "al05", "answer": 2749580, "question": (
        "How many bricks are left to lay on the Morrow wall project after the bricks already laid are taken off?"),
     "facts": {
         "bricks per pallet at the morrow yard": "1250",
         "pallets delivered to the morrow wall project": "3748",
         "bricks already laid on the morrow wall project": "1935420",
     }},
    {"id": "al06", "answer": 1208600, "question": (
        "How many dollars does the Tindle stadium keep from its season, after paying the costs?"),
     "facts": {
         "seats sold at the tindle stadium this season": "41750",
         "ticket price in dollars at the tindle stadium": "86",
         "operating costs in dollars at the tindle stadium": "2381900",
     }},
    {"id": "al07", "answer": 252884436, "question": (
        "How many bytes did the Kessel server send to customers, not counting the bytes of health checks?"),
     "facts": {
         "requests served by the kessel server today": "94218",
         "bytes per response on the kessel server": "2736",
         "bytes sent for health checks by the kessel server": "4896012",
     }},
    {"id": "al08", "answer": 12960490, "question": (
        "How many milliliters of juice does the Pell bottling line deliver to stores, not counting spilled milliliters?"),
     "facts": {
         "bottles filled by the pell line in march": "28640",
         "milliliters per bottle on the pell line": "473",
         "milliliters spilled on the pell line in march": "586230",
     }},
    {"id": "al09", "answer": 2739070, "question": (
        "How many seeds are planted on the Arden farm once the seeds that failed to sprout are taken off?"),
     "facts": {
         "packets of seed bought by the arden farm": "7315",
         "seeds per packet at the arden farm": "428",
         "seeds that failed to sprout at the arden farm": "391750",
     }},
    {"id": "al10", "answer": 23537880, "question": (
        "How many words does the Wexley press print in a year, taking away the words in pages that were rejected?"),
     "facts": {
         "pages printed by the wexley press this year": "63280",
         "words per page at the wexley press": "391",
         "words in rejected pages at the wexley press": "1204600",
     }},
    {"id": "al11", "answer": 12492680, "question": (
        "What is the Dunmore farm's wool income in cents for the year after the cost of shearing is taken off?"),
     "facts": {
         "kilograms of wool sold by the dunmore farm": "18240",
         "cents per kilogram of dunmore wool": "842",
         "cents spent on shearing at the dunmore farm": "2865400",
     }},
    {"id": "al12", "answer": 33889310, "question": (
        "How many steps did the Harrow charity walkers take in total, minus the steps that were not counted?"),
     "facts": {
         "walkers in the harrow charity walk": "3846",
         "steps per walker in the harrow charity walk": "9275",
         "steps not counted in the harrow charity walk": "1782340",
     }},
    {"id": "al13", "answer": 33530625, "question": (
        "How many milliliters of fuel does the Brenn bus fleet use in a year, less the milliliters saved by the new engines?"),
     "facts": {
         "kilometers driven by the brenn fleet this year": "69300",
         "milliliters of fuel per kilometer in the brenn fleet": "487",
         "milliliters of fuel saved by the new brenn engines": "218475",
     }},
    {"id": "al14", "answer": 5453750, "question": (
        "How many square centimeters of tile are left to buy for the Sorrel hall, after the tiles already in stock?"),
     "facts": {
         "tiles needed for the sorrel hall": "14260",
         "square centimeters per tile in the sorrel hall": "625",
         "square centimeters of tile in stock for the sorrel hall": "3458750",
     }},
    {"id": "al15", "answer": 11326190, "question": (
        "How many calories are in the Quill school's lunches for the term, less the calories of the lunches that were thrown away?"),
     "facts": {
         "lunches served at the quill school this term": "17925",
         "calories per lunch at the quill school": "684",
         "calories thrown away at the quill school": "934510",
     }},
    {"id": "al16", "answer": 15391200, "question": (
        "How many liters flow through the Tamsin canal in a day, less the liters taken out by the mill?"),
     "facts": {
         "seconds in a day at the tamsin canal gauge": "86400",
         "liters per second through the tamsin canal": "235",
         "liters taken by the tamsin mill per day": "4912800",
     }},
    {"id": "al17", "answer": 15992080, "question": (
        "How many cents does the Lorne museum raise from its summer, after the cents it pays the guides?"),
     "facts": {
         "visitors to the lorne museum in summer": "26390",
         "entry fee in cents at the lorne museum": "725",
         "cents paid to the lorne museum guides": "3140670",
     }},
    {"id": "al18", "answer": 1161818, "question": (
        "How many meters of cable are still on the Fenwick drum, once the meters used are taken off?"),
     "facts": {
         "coils on the fenwick drum": "5128",
         "meters of cable per coil at fenwick": "346",
         "meters of cable used at fenwick": "612470",
     }},
    {"id": "al19", "answer": 309860, "question": (
        "How many grams of coffee does the Ostrel cafe sell in a month, less the grams of coffee it gives away free?"),
     "facts": {
         "cups sold at the ostrel cafe in a month": "19840",
         "grams of coffee per cup at the ostrel cafe": "18",
         "grams of coffee given away free at the ostrel cafe": "47260",
     }},
    {"id": "al20", "answer": 11140500, "question": (
        "How many milliliters of paint does the Gantry bridge crew still need after the milliliters already applied?"),
     "facts": {
         "square meters to paint on the gantry bridge": "48750",
         "milliliters of paint per square meter on the gantry bridge": "380",
         "milliliters of paint already applied on the gantry bridge": "7384500",
     }},
]


def _normal(raw):
    """A matched number as a normal string ("14", "2.5"), or None."""
    if raw is None:
        return None
    value = float(raw.group().replace(",", ""))
    return str(int(value)) if value == int(value) else str(value)


def extract_answer(reply):
    """The number on the last `Answer:` line, or None."""
    lines = ANSWER_LINE.findall(reply)
    return _normal(NUMBER.search(lines[-1])) if lines else None


def first_number(text):
    """The first number in a final answer such as "3,445,120 grams, from 4862 x 735 - 128450"."""
    return _normal(NUMBER.search(text))


def without(complete, case):
    listed = "\n".join(f"- {name}: {value}" for name, value in case["facts"].items())
    return complete(SYSTEM, f"Facts:\n{listed}\n\nQuestion: {case['question']}")


def with_pattern(complete, case):
    question = f"{case['question']} {FINAL_FORMAT}"
    return "Answer: " + str(first_number(run(complete, question, facts=case["facts"])))


def correct(answer, case):
    return extract_answer(answer) == str(case["answer"])
