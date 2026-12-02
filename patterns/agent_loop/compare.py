"""With and without the agent loop, on 40 questions that need stored facts and exact large-number arithmetic.

Each case brings its own small fact table. Without: the facts sit in the prompt and the model does the arithmetic
itself. With: the model must `lookup` each fact and run the sum through the code `calculator`.
Tiers: easy (al01-al20) is a*b - c from 3 facts; hard (al21-al40) is a*b - c*d + e from 5 facts and 2 distractors.
"""
import re

from .example import run

WITHOUT = "One call: the facts are written in the prompt, the model reasons briefly and does the arithmetic itself."
# The case set's most steps (5 facts + 1 calculator call + 1 Final Answer) plus 2 to spare; the without arm has no cap.
MAX_STEPS = 9
WITH = "The agent loop: the model looks each fact up and sends the arithmetic to the code calculator, up to 9 steps."
SYSTEM = (
    "Answer the question from the facts given. Think briefly, then finish with one last line in exactly "
    "this form: Answer: <number only>"
)
FINAL_FORMAT = "Give the Final Answer as one number only, with no working."
ANSWER_LINE = re.compile(r"^\s*\**Answer:\**\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")

CASES = [
    {"id": "al01", "tier": "easy", "answer": 3445120, "question": (
        "How many grams of good produce are left in the Orlen depot, after the spoiled grams are removed from the total?"),
     "facts": {
         "crates stored in the orlen depot": "4862",
         "grams of produce per crate": "735",
         "grams of spoiled produce in the orlen depot": "128450",
     }},
    {"id": "al02", "tier": "easy", "answer": 16951565, "question": (
        "What was the Calder ferry's net fare income in cents for the season, after refunds?"),
     "facts": {
         "passengers carried by the calder ferry this season": "38417",
         "fare per passenger in cents": "465",
         "cents refunded to passengers this season": "912340",
     }},
    {"id": "al03", "tier": "easy", "answer": 6327617, "question": (
        "How many pages of the Halden library are still readable, once the torn pages are taken off?"),
     "facts": {
         "books in the halden library": "21586",
         "pages per book on average in the halden library": "312",
         "torn pages in the halden library": "407215",
     }},
    {"id": "al04", "tier": "easy", "answer": 6725520, "question": (
        "How many liters of rain water does the Veshan reservoir hold at the end of the storm, after evaporation?"),
     "facts": {
         "surface area of the veshan reservoir in square meters": "52430",
         "millimeters of rain in the veshan storm": "164",
         "liters evaporated from the veshan reservoir": "1873000",
     }},
    {"id": "al05", "tier": "easy", "answer": 2749580, "question": (
        "How many bricks are left to lay on the Morrow wall project after the bricks already laid are taken off?"),
     "facts": {
         "bricks per pallet at the morrow yard": "1250",
         "pallets delivered to the morrow wall project": "3748",
         "bricks already laid on the morrow wall project": "1935420",
     }},
    {"id": "al06", "tier": "easy", "answer": 1208600, "question": (
        "How many dollars does the Tindle stadium keep from its season, after paying the costs?"),
     "facts": {
         "seats sold at the tindle stadium this season": "41750",
         "ticket price in dollars at the tindle stadium": "86",
         "operating costs in dollars at the tindle stadium": "2381900",
     }},
    {"id": "al07", "tier": "easy", "answer": 252884436, "question": (
        "How many bytes did the Kessel server send to customers, not counting the bytes of health checks?"),
     "facts": {
         "requests served by the kessel server today": "94218",
         "bytes per response on the kessel server": "2736",
         "bytes sent for health checks by the kessel server": "4896012",
     }},
    {"id": "al08", "tier": "easy", "answer": 12960490, "question": (
        "How many milliliters of juice does the Pell bottling line deliver to stores, not counting spilled milliliters?"),
     "facts": {
         "bottles filled by the pell line in march": "28640",
         "milliliters per bottle on the pell line": "473",
         "milliliters spilled on the pell line in march": "586230",
     }},
    {"id": "al09", "tier": "easy", "answer": 2739070, "question": (
        "How many seeds are planted on the Arden farm once the seeds that failed to sprout are taken off?"),
     "facts": {
         "packets of seed bought by the arden farm": "7315",
         "seeds per packet at the arden farm": "428",
         "seeds that failed to sprout at the arden farm": "391750",
     }},
    {"id": "al10", "tier": "easy", "answer": 23537880, "question": (
        "How many words does the Wexley press print in a year, taking away the words in pages that were rejected?"),
     "facts": {
         "pages printed by the wexley press this year": "63280",
         "words per page at the wexley press": "391",
         "words in rejected pages at the wexley press": "1204600",
     }},
    {"id": "al11", "tier": "easy", "answer": 12492680, "question": (
        "What is the Dunmore farm's wool income in cents for the year after the cost of shearing is taken off?"),
     "facts": {
         "kilograms of wool sold by the dunmore farm": "18240",
         "cents per kilogram of dunmore wool": "842",
         "cents spent on shearing at the dunmore farm": "2865400",
     }},
    {"id": "al12", "tier": "easy", "answer": 33889310, "question": (
        "How many steps did the Harrow charity walkers take in total, minus the steps that were not counted?"),
     "facts": {
         "walkers in the harrow charity walk": "3846",
         "steps per walker in the harrow charity walk": "9275",
         "steps not counted in the harrow charity walk": "1782340",
     }},
    {"id": "al13", "tier": "easy", "answer": 33530625, "question": (
        "How many milliliters of fuel does the Brenn bus fleet use in a year, less the milliliters saved by the new engines?"),
     "facts": {
         "kilometers driven by the brenn fleet this year": "69300",
         "milliliters of fuel per kilometer in the brenn fleet": "487",
         "milliliters of fuel saved by the new brenn engines": "218475",
     }},
    {"id": "al14", "tier": "easy", "answer": 5453750, "question": (
        "How many square centimeters of tile are left to buy for the Sorrel hall, after the tiles already in stock?"),
     "facts": {
         "tiles needed for the sorrel hall": "14260",
         "square centimeters per tile in the sorrel hall": "625",
         "square centimeters of tile in stock for the sorrel hall": "3458750",
     }},
    {"id": "al15", "tier": "easy", "answer": 11326190, "question": (
        "How many calories are in the Quill school's lunches for the term, less the calories of the lunches that were thrown away?"),
     "facts": {
         "lunches served at the quill school this term": "17925",
         "calories per lunch at the quill school": "684",
         "calories thrown away at the quill school": "934510",
     }},
    {"id": "al16", "tier": "easy", "answer": 15391200, "question": (
        "How many liters flow through the Tamsin canal in a day, less the liters taken out by the mill?"),
     "facts": {
         "seconds in a day at the tamsin canal gauge": "86400",
         "liters per second through the tamsin canal": "235",
         "liters taken by the tamsin mill per day": "4912800",
     }},
    {"id": "al17", "tier": "easy", "answer": 15992080, "question": (
        "How many cents does the Lorne museum raise from its summer, after the cents it pays the guides?"),
     "facts": {
         "visitors to the lorne museum in summer": "26390",
         "entry fee in cents at the lorne museum": "725",
         "cents paid to the lorne museum guides": "3140670",
     }},
    {"id": "al18", "tier": "easy", "answer": 1161818, "question": (
        "How many meters of cable are still on the Fenwick drum, once the meters used are taken off?"),
     "facts": {
         "coils on the fenwick drum": "5128",
         "meters of cable per coil at fenwick": "346",
         "meters of cable used at fenwick": "612470",
     }},
    {"id": "al19", "tier": "easy", "answer": 309860, "question": (
        "How many grams of coffee does the Ostrel cafe sell in a month, less the grams of coffee it gives away free?"),
     "facts": {
         "cups sold at the ostrel cafe in a month": "19840",
         "grams of coffee per cup at the ostrel cafe": "18",
         "grams of coffee given away free at the ostrel cafe": "47260",
     }},
    {"id": "al20", "tier": "easy", "answer": 11140500, "question": (
        "How many milliliters of paint does the Gantry bridge crew still need after the milliliters already applied?"),
     "facts": {
         "square meters to paint on the gantry bridge": "48750",
         "milliliters of paint per square meter on the gantry bridge": "380",
         "milliliters of paint already applied on the gantry bridge": "7384500",
     }},    {"id": "al21", "tier": "hard", "answer": 56264023, "question": (
        "What is the Zennor market's income in cents from jar sales, after the refunds for returned jars, plus the sponsor's payment?"),
     "facts": {
         'parking spaces at the zennor market': '70',
         'cents paid by the zennor market sponsor': '521809',
         'jars returned to the zennor market': '4149',
         'jars sold at the zennor market': '94245',
         'year the zennor market opened': '1933',
         'cents refunded per returned jar at the zennor market': '989',
         'cents per jar sold at the zennor market': '635',
     }},
    {"id": "al22", "tier": "hard", "answer": 16081288, "question": (
        'What is the total liters the Marden water board bills in a month for household use, less the free allowance, plus the factory contract?'),
     "facts": {
         'free liters per allowance household at the marden water board': '994',
         'households on the free allowance at the marden water board': '8726',
         'staff at the marden water board': '15',
         'liters per month billed to the marden factory contract': '616223',
         'households served by the marden water board': '43337',
         'pumping stations of the marden water board': '44',
         'liters per household per month at the marden water board': '557',
     }},
    {"id": "al23", "tier": "hard", "answer": 2095166, "question": (
        'What is the total screws the Ulsby plant sold in packed boxes, less those in recalled pallets, plus the loose screws sold at the trade counter?'),
     "facts": {
         'pallets recalled from the ulsby plant': '4489',
         'loose screws sold at the ulsby trade counter': '230837',
         'boxes packed at the ulsby plant': '11523',
         'screws per recalled pallet from the ulsby plant': '306',
         'forklifts at the ulsby plant': '26',
         'shifts per day at the ulsby plant': '55',
         'screws per box at the ulsby plant': '281',
     }},
    {"id": "al24", "tier": "hard", "answer": 42428340, "question": (
        'What is the total passenger miles Pellow air flew this year, less the miles of cancelled bookings, plus the charter flight miles?'),
     "facts": {
         'aircraft owned by pellow air': '53',
         'passenger miles per cancelled booking at pellow air': '405',
         'passenger miles from pellow air charter flights': '406242',
         'flights flown by pellow air this year': '95207',
         'cancelled bookings at pellow air this year': '4143',
         'passenger miles per flight at pellow air': '459',
         'pilots employed by pellow air': '68',
     }},
    {"id": "al25", "tier": "hard", "answer": 22470212, "question": (
        'What is the total kilograms of grain the Netley farm has to sell from its harvest, less the spoiled sacks, plus the grain bought from neighbours?'),
     "facts": {
         'cows on the netley farm': '54',
         'hectares harvested at the netley farm': '60326',
         'kilograms of grain bought from neighbours by the netley farm': '700652',
         'sacks spoiled in the netley farm barn': '9538',
         'tractors at the netley farm': '54',
         'kilograms of grain per hectare at the netley farm': '500',
         'kilograms per spoiled sack at the netley farm': '880',
     }},
    {"id": "al26", "tier": "hard", "answer": 24674399, "question": (
        'What is the total pages the Gilden press printed in copies, less the pages in proof sets, plus the catalogue pages?'),
     "facts": {
         'printing machines at the gilden press': '95',
         'editors at the gilden press': '74',
         'pages per copy at the gilden press': '701',
         'copies printed by the gilden press': '35971',
         'proof sets made at the gilden press': '6314',
         'pages printed for the gilden press catalogue': '184838',
         'pages per proof set at the gilden press': '115',
     }},
    {"id": "al27", "tier": "hard", "answer": 35135124, "question": (
        "What is the Elstow market's income in cents from jar sales, after the refunds for returned jars, plus the sponsor's payment?"),
     "facts": {
         'jars returned to the elstow market': '9182',
         'year the elstow market opened': '2017',
         'jars sold at the elstow market': '43009',
         'cents refunded per returned jar at the elstow market': '828',
         'parking spaces at the elstow market': '93',
         'cents paid by the elstow market sponsor': '416964',
         'cents per jar sold at the elstow market': '984',
     }},
    {"id": "al28", "tier": "hard", "answer": 17231414, "question": (
        'What is the total liters the Varden water board bills in a month for household use, less the free allowance, plus the factory contract?'),
     "facts": {
         'households on the free allowance at the varden water board': '1254',
         'staff at the varden water board': '66',
         'households served by the varden water board': '17148',
         'liters per household per month at the varden water board': '998',
         'liters per month billed to the varden factory contract': '463814',
         'pumping stations of the varden water board': '93',
         'free liters per allowance household at the varden water board': '276',
     }},
    {"id": "al29", "tier": "hard", "answer": 4224399, "question": (
        'What is the total screws the Dunlow plant sold in packed boxes, less those in recalled pallets, plus the loose screws sold at the trade counter?'),
     "facts": {
         'pallets recalled from the dunlow plant': '3569',
         'screws per box at the dunlow plant': '292',
         'shifts per day at the dunlow plant': '17',
         'loose screws sold at the dunlow trade counter': '113447',
         'screws per recalled pallet from the dunlow plant': '752',
         'boxes packed at the dunlow plant': '23270',
         'forklifts at the dunlow plant': '93',
     }},
    {"id": "al30", "tier": "hard", "answer": 22308971, "question": (
        'What is the total passenger miles Bexton air flew this year, less the miles of cancelled bookings, plus the charter flight miles?'),
     "facts": {
         'passenger miles per flight at bexton air': '634',
         'aircraft owned by bexton air': '69',
         'flights flown by bexton air this year': '35530',
         'pilots employed by bexton air': '14',
         'passenger miles per cancelled booking at bexton air': '310',
         'cancelled bookings at bexton air this year': '2417',
         'passenger miles from bexton air charter flights': '532221',
     }},
    {"id": "al31", "tier": "hard", "answer": 56296680, "question": (
        'What is the total kilograms of grain the Ashby farm has to sell from its harvest, less the spoiled sacks, plus the grain bought from neighbours?'),
     "facts": {
         'kilograms per spoiled sack at the ashby farm': '174',
         'sacks spoiled in the ashby farm barn': '3830',
         'cows on the ashby farm': '70',
         'tractors at the ashby farm': '68',
         'hectares harvested at the ashby farm': '97298',
         'kilograms of grain per hectare at the ashby farm': '582',
         'kilograms of grain bought from neighbours by the ashby farm': '335664',
     }},
    {"id": "al32", "tier": "hard", "answer": 7400880, "question": (
        'What is the total pages the Orrin press printed in copies, less the pages in proof sets, plus the catalogue pages?'),
     "facts": {
         'copies printed by the orrin press': '64782',
         'pages per copy at the orrin press': '161',
         'proof sets made at the orrin press': '6128',
         'editors at the orrin press': '86',
         'pages per proof set at the orrin press': '618',
         'printing machines at the orrin press': '98',
         'pages printed for the orrin press catalogue': '758082',
     }},
    {"id": "al33", "tier": "hard", "answer": 23584401, "question": (
        "What is the Stanway market's income in cents from jar sales, after the refunds for returned jars, plus the sponsor's payment?"),
     "facts": {
         'jars sold at the stanway market': '58680',
         'jars returned to the stanway market': '3503',
         'cents per jar sold at the stanway market': '418',
         'cents refunded per returned jar at the stanway market': '355',
         'year the stanway market opened': '1875',
         'parking spaces at the stanway market': '87',
         'cents paid by the stanway market sponsor': '299726',
     }},
    {"id": "al34", "tier": "hard", "answer": 53779060, "question": (
        'What is the total liters the Corfe water board bills in a month for household use, less the free allowance, plus the factory contract?'),
     "facts": {
         'liters per month billed to the corfe factory contract': '961350',
         'liters per household per month at the corfe water board': '668',
         'staff at the corfe water board': '91',
         'households served by the corfe water board': '80645',
         'free liters per allowance household at the corfe water board': '357',
         'pumping stations of the corfe water board': '41',
         'households on the free allowance at the corfe water board': '2950',
     }},
    {"id": "al35", "tier": "hard", "answer": 13357035, "question": (
        'What is the total screws the Kilner plant sold in packed boxes, less those in recalled pallets, plus the loose screws sold at the trade counter?'),
     "facts": {
         'boxes packed at the kilner plant': '38907',
         'pallets recalled from the kilner plant': '7845',
         'shifts per day at the kilner plant': '29',
         'screws per recalled pallet from the kilner plant': '733',
         'screws per box at the kilner plant': '476',
         'forklifts at the kilner plant': '16',
         'loose screws sold at the kilner trade counter': '587688',
     }},
    {"id": "al36", "tier": "hard", "answer": 33907338, "question": (
        'What is the total passenger miles Dellin air flew this year, less the miles of cancelled bookings, plus the charter flight miles?'),
     "facts": {
         'pilots employed by dellin air': '97',
         'flights flown by dellin air this year': '41153',
         'passenger miles per cancelled booking at dellin air': '333',
         'passenger miles from dellin air charter flights': '186529',
         'passenger miles per flight at dellin air': '856',
         'aircraft owned by dellin air': '57',
         'cancelled bookings at dellin air this year': '4523',
     }},
    {"id": "al37", "tier": "hard", "answer": 16011152, "question": (
        'What is the total kilograms of grain the Rendle farm has to sell from its harvest, less the spoiled sacks, plus the grain bought from neighbours?'),
     "facts": {
         'kilograms per spoiled sack at the rendle farm': '818',
         'kilograms of grain bought from neighbours by the rendle farm': '147361',
         'hectares harvested at the rendle farm': '30663',
         'kilograms of grain per hectare at the rendle farm': '553',
         'tractors at the rendle farm': '98',
         'sacks spoiled in the rendle farm barn': '1336',
         'cows on the rendle farm': '53',
     }},
    {"id": "al38", "tier": "hard", "answer": 7286561, "question": (
        'What is the total pages the Harlow press printed in copies, less the pages in proof sets, plus the catalogue pages?'),
     "facts": {
         'editors at the harlow press': '61',
         'pages per proof set at the harlow press': '139',
         'printing machines at the harlow press': '98',
         'copies printed by the harlow press': '61919',
         'pages printed for the harlow press catalogue': '415584',
         'pages per copy at the harlow press': '114',
         'proof sets made at the harlow press': '1351',
     }},
    {"id": "al39", "tier": "hard", "answer": 62832480, "question": (
        "What is the Brydon market's income in cents from jar sales, after the refunds for returned jars, plus the sponsor's payment?"),
     "facts": {
         'cents per jar sold at the brydon market': '685',
         'year the brydon market opened': '1882',
         'jars sold at the brydon market': '96357',
         'parking spaces at the brydon market': '46',
         'cents refunded per returned jar at the brydon market': '475',
         'cents paid by the brydon market sponsor': '810810',
         'jars returned to the brydon market': '8385',
     }},
    {"id": "al40", "tier": "hard", "answer": 39129189, "question": (
        'What is the total liters the Jessop water board bills in a month for household use, less the free allowance, plus the factory contract?'),
     "facts": {
         'liters per month billed to the jessop factory contract': '795009',
         'free liters per allowance household at the jessop water board': '522',
         'households served by the jessop water board': '44170',
         'households on the free allowance at the jessop water board': '4495',
         'liters per household per month at the jessop water board': '921',
         'staff at the jessop water board': '67',
         'pumping stations of the jessop water board': '54',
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
    return "Answer: " + str(first_number(run(complete, question, facts=case["facts"], max_steps=MAX_STEPS)))


def correct(answer, case):
    return extract_answer(answer) == str(case["answer"])
