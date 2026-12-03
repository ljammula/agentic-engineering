"""With and without retrieval, on 35 questions about made-up towns whose facts a model cannot know.

Easy tier (rt01-rt15): 40 documents about one town. Hard tier (rt16-rt35): 600 documents in `hard_corpus.py`, one
fact template repeated across 25 towns, so every document has 24 siblings that differ only in the town and number.
Both arms see the same corpus for a case. Without: all of it goes into one prompt. With: code ranks it against the
question and the model sees only the top 3, then code checks the answer's citations.
"""
import re

from .example import SYSTEM, run
from .hard_corpus import HARD_CORPUS

WITHOUT = "One call with the whole corpus (40 documents, or 600 in the hard tier) in the prompt, using the example's SYSTEM."
WITH = "Retrieval: code keeps the 3 best documents for the question, the model answers from them, and code checks the citations."

CORPUS = {
    "d1": "The Pellowick town hall opens at 08:45 on weekdays, and the registry counter there closes at 15:20.",
    "d2": "The Aldmere footbridge was rebuilt in 1931 and may carry at most 14 people at a time.",
    "d3": "The Tuesday market in Pellowick has 63 stalls selling produce, and the market bell rings at 06:30 to open trading.",
    "d4": "The Pellowick library holds 18,450 books and lends each one for 21 days.",
    "d5": "Bus route 7 runs from Pellowick station to Harrowgate Cross every 40 minutes, with the first bus at 05:50.",
    "d6": "The Quenby clock tower has a bell named Old Margit that weighs 2,300 kilograms.",
    "d7": "Pellowick primary school teaches 212 pupils in 9 classes.",
    "d8": "The Lantern Festival is held on the second Saturday of October, and its lanterns are made of willow and paper.",
    "d9": "The Aldmere water mill grinds barley and produces about 400 kilograms of flour on a working day.",
    "d10": "Dr Ostrander sees patients at the Pellowick clinic on Monday, Wednesday and Friday, and holds an evening surgery on Thursdays from 18:10.",
    "d11": "Glass is collected in Pellowick on the first Monday of each month, and the green bins hold 240 litres.",
    "d12": "The Hollin Wood walking trail is 11.6 kilometres long and has 4 shelters.",
    "d13": "The Pellowick Brass Band was founded in 1887 and rehearses on Wednesdays at the Grange.",
    "d14": "The Mill Lane car park has 56 spaces; parking is free for the first 2 hours, then costs 1.40 florins an hour.",
    "d15": "Crumb and Co, the Pellowick bakery, sells its saffron bun for 2 florins and bakes 300 of them each morning.",
    "d16": "Fishing on the Aldmere needs a permit costing 18 florins a season, which allows 3 trout a day.",
    "d17": "The Skerry Hill weather station recorded its wettest month in November 1998, with 412 millimetres of rain.",
    "d18": "The Aldmere ferry crosses at Thorne Landing in 7 minutes and takes 6 cars at a time.",
    "d19": "The Pellowick fire station has 3 engines and 22 volunteers, and tests its siren at noon on the last Friday of the month.",
    "d20": "Pellowick Blue cheese is aged for 14 weeks in the caves under Hollin Hill.",
    "d21": "The Pellowick baths opened in 1964; the main pool is 25 metres long and kept at 28 degrees.",
    "d22": "The Pellowick post office takes its last collection from the red box at 16:00 and stamps letters until 16:30.",
    "d23": "The Pellowick Rovers play football at Stannard Field, which seats 1,850 spectators.",
    "d24": "The high road to Harrowgate Cross is closed when snow lies deeper than 30 centimetres.",
    "d25": "The ruins of Pellowick castle date from 1204; visitors pay 5 florins and the site is open from April to September.",
    "d26": "Pellowick's founding charter was granted in 1342 by Lady Isolde Varney.",
    "d27": "The station hires out 24 bicycles for 9 florins a day, helmets included.",
    "d28": "The hydro plant at Aldmere Weir produces 1.8 megawatts of electricity.",
    "d29": "The Pellowick beekeepers keep 75 hives and sell heather honey in 340 gram jars at the Tuesday market.",
    "d30": "The Pellowick allotments have 48 plots at an annual rent of 12 florins, and 31 people are on the waiting list.",
    "d31": "The choir Voices of Aldmere has 41 members and gives its winter concert on 21 December.",
    "d32": "The Gilded Heron pub closes at 23:30 and holds its quiz night on Sundays.",
    "d33": "Pellowick's only taxi is driven by Mr Bellamy and is booked on extension 5521.",
    "d34": "The Pellowick skate park opened in 2019 and has a bowl 3 metres deep.",
    "d35": "The visitor centre sells a day pass for every museum in town for 7 florins and is open from 10:00 to 16:00.",
    "d36": "The Pellowick museum of clocks keeps 312 clocks, the oldest of them made in 1612.",
    "d37": "The Pellowick Gala Run is a 10 kilometre race held in May, and 850 runners entered last year.",
    "d38": "The council stores 140 tonnes of road salt at Barrow Depot for the winter.",
    "d39": "The Quenby almshouses were built in 1752 and consist of 8 cottages.",
    "d40": "Pellowick had 5,930 residents at the last census, taken in 2021.",
}

CASES = [
    {"id": "rt01", "tier": "easy", "question": "What time does the market bell ring to open trading?", "doc": "d3", "answer": "06:30"},
    {"id": "rt02", "tier": "easy", "question": "How many kilograms does the bell Old Margit weigh?", "doc": "d6", "answer": "2,?300"},
    {"id": "rt03", "tier": "easy", "question": "What is the most people allowed on the Aldmere footbridge at once?", "doc": "d2", "answer": "14 (people|at a time)|fourteen"},
    {"id": "rt04", "tier": "easy", "question": "How many weeks is Pellowick Blue cheese aged?", "doc": "d20", "answer": "14 weeks|fourteen weeks"},
    {"id": "rt05", "tier": "easy", "question": "How many spaces does the Mill Lane car park have?", "doc": "d14", "answer": "\\b56\\b"},
    {"id": "rt06", "tier": "easy", "question": "How much does a fishing permit for the Aldmere cost for a season?", "doc": "d16", "answer": "18 florins"},
    {"id": "rt07", "tier": "easy", "question": "On which day of the month is the fire station siren tested?", "doc": "d19", "answer": "last Friday"},
    {"id": "rt08", "tier": "easy", "question": "How many spectators does Stannard Field seat?", "doc": "d23", "answer": "1,?850"},
    {"id": "rt09", "tier": "easy", "question": "In what year was the Pellowick Brass Band founded?", "doc": "d13", "answer": "1887"},
    {"id": "rt10", "tier": "easy", "question": "How many members does the choir Voices of Aldmere have?", "doc": "d31", "answer": "\\b41\\b"},
    {"id": "rt11", "tier": "easy", "question": "How long is the Hollin Wood walking trail?", "doc": "d12", "answer": "11\\.6"},
    {"id": "rt12", "tier": "easy", "question": "How deep is the bowl at the skate park?", "doc": "d34", "answer": "\\b3 ?(m\\b|metre|meter)"},
    {"id": "rt13", "tier": "easy", "question": "How much does it cost to hire a bicycle at the station for a day?", "doc": "d27", "answer": "\\b9 florins"},
    {"id": "rt14", "tier": "easy", "question": "How much rain fell in the wettest month at the Skerry Hill weather station?", "doc": "d17", "answer": "\\b412\\b"},
    {"id": "rt15", "tier": "easy", "question": "How many tonnes of road salt does the council keep at Barrow Depot?", "doc": "d38", "answer": "\\b140\\b"},
    {"id": "rt16", "tier": "hard", "question": "How many swims did the Ingholt swimming pool count last year?", "doc": "d97", "answer": "\\b13,?968\\b"},
    {"id": "rt17", "tier": "hard", "question": "How many beds does the Ulford hospital have?", "doc": "d456", "answer": "\\b22,?199\\b"},
    {"id": "rt18", "tier": "hard", "question": "How many cars a day does the Tarwick toll bridge carry?", "doc": "d109", "answer": "\\b5,?054\\b"},
    {"id": "rt19", "tier": "hard", "question": "How many sheep does the Ulford sheep farm shear each spring?", "doc": "d497", "answer": "\\b42,?178\\b"},
    {"id": "rt20", "tier": "hard", "question": "How many calls did the Rosholt fire brigade answer last year?", "doc": "d391", "answer": "\\b11,?993\\b"},
    {"id": "rt21", "tier": "hard", "question": "How many calls did the Tarford fire brigade answer last year?", "doc": "d399", "answer": "\\b48,?627\\b"},
    {"id": "rt22", "tier": "hard", "question": "How many maps does the Selholt archive store?", "doc": "d525", "answer": "\\b23,?745\\b"},
    {"id": "rt23", "tier": "hard", "question": "How many loaves a month does the Ingholt bakery sell?", "doc": "d79", "answer": "\\b16,?542\\b"},
    {"id": "rt24", "tier": "hard", "question": "How many books does the Tarcombe library hold?", "doc": "d396", "answer": "\\b77,?466\\b"},
    {"id": "rt25", "tier": "hard", "question": "How many kilograms of potatoes a year do the Corham allotments yield?", "doc": "d49", "answer": "\\b7,?369\\b"},
    {"id": "rt26", "tier": "hard", "question": "How many baptisms does the Ingholt parish register list?", "doc": "d430", "answer": "\\b93,?732\\b"},
    {"id": "rt27", "tier": "hard", "question": "How many calls did the Rosworth fire brigade answer last year?", "doc": "d585", "answer": "\\b83,?386\\b"},
    {"id": "rt28", "tier": "hard", "question": "How many cars a day does the Ingham toll bridge carry?", "doc": "d111", "answer": "\\b15,?793\\b"},
    {"id": "rt29", "tier": "hard", "question": "How many swims did the Rosholt swimming pool count last year?", "doc": "d187", "answer": "\\b17,?411\\b"},
    {"id": "rt30", "tier": "hard", "question": "How many millimetres of rain did the Selcombe weather station record last year?", "doc": "d56", "answer": "\\b21,?531\\b"},
    {"id": "rt31", "tier": "hard", "question": "How many books does the Corham library hold?", "doc": "d90", "answer": "\\b95,?317\\b"},
    {"id": "rt32", "tier": "hard", "question": "How many millimetres of rain did the Tarcombe weather station record last year?", "doc": "d168", "answer": "\\b63,?013\\b"},
    {"id": "rt33", "tier": "hard", "question": "How many concerts has the Ulwick choir sung since its founding?", "doc": "d197", "answer": "\\b16,?051\\b"},
    {"id": "rt34", "tier": "hard", "question": "How many pupils does the Ulford primary school teach?", "doc": "d230", "answer": "\\b83,?306\\b"},
    {"id": "rt35", "tier": "hard", "question": "How many baptisms does the Selcombe parish register list?", "doc": "d470", "answer": "\\b46,?920\\b"},
]


def corpus(case):
    return HARD_CORPUS if case["tier"] == "hard" else CORPUS


def without(complete, case):
    documents = "\n".join(f"[{doc_id}] {text}" for doc_id, text in corpus(case).items())
    return complete(SYSTEM, f"Documents:\n{documents}\n\nQuestion: {case['question']}").strip()


def with_pattern(complete, case):
    return run(complete, case["question"], corpus=corpus(case))


def correct(answer, case):
    """The answer holds the case's fact (a regex); the [dN] citation markers are not part of the text."""
    return bool(re.search(case["answer"], re.sub(r"\[d\d+\]", "", answer), re.IGNORECASE))

