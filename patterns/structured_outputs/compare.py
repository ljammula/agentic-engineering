"""With and without structured outputs, on 20 event texts with a known record (title, date, seats, online).

Both arms use the example's SYSTEM prompt on the same text. `correct` parses the answer with the example's own
`extract_json` and requires `validate` to pass and the record to equal the case's expected record exactly;
an answer that does not parse is wrong. The texts use messy dates (day-first, month-first, relative, a moved
date, a leap day), word and computed seat counts, and an online flag that is only implied.
"""
import json

from .example import SYSTEM, GuardError, extract_json, run, validate

WITHOUT = "One call with the example's SYSTEM prompt; the reply is taken as is."
WITH = "Validate in code (keys, types, date format) and re-ask once with the exact errors (run); a second failure is wrong."


def _case(n, text, title, date, seats, online):
    return {"id": f"so{n:02d}", "text": text, "expected": {"title": title, "date": date, "seats": seats, "online": online}}


CASES = [
    _case(1, 'The "Intro to Beekeeping" session runs on 3rd of April, 2027. Room for twelve beginners at the community hall.',
          "Intro to Beekeeping", "2027-04-03", 12, False),
    _case(2, 'Join our webinar "Cloud Costs 101" on 07/16/2027 (American order). Capacity: two dozen attendees; the link arrives by email.',
          "Cloud Costs 101", "2027-07-16", 24, True),
    _case(3, '"Leap Year Party" happens on the last day of February 2028. We have 150 seats and everyone will be at the old mill.',
          "Leap Year Party", "2028-02-29", 150, False),
    _case(4, "Pottery Night: Friday the 9th of July 2027, forty-five places, in the studio.",
          "Pottery Night", "2027-07-09", 45, False),
    _case(5, 'Data Science Meetup, two weeks after 1 June 2027. A hundred and twenty spots. Attend from your couch via video call.',
          "Data Science Meetup", "2027-06-15", 120, True),
    _case(6, 'Registration is open for "Poetry Slam Finals" (30.09.2027, day.month.year). Seating for 80; doors open at the Grand Theatre.',
          "Poetry Slam Finals", "2027-09-30", 80, False),
    _case(7, '"Remote Onboarding Workshop": December 1st 2027. Max 30 participants. Nobody needs to travel.',
          "Remote Onboarding Workshop", "2027-12-01", 30, True),
    _case(8, 'Our "Chess for Kids" afternoon is on the first Saturday of May 2027; 16 chairs are set out, so bring your own board to our clubhouse.',
          "Chess for Kids", "2027-05-01", 16, False),
    _case(9, 'The annual "Tax Q&A" is on Mar 5, 2027, with a limit of 3 x 20 seats. Streamed live only, there is no physical venue.',
          "Tax Q&A", "2027-03-05", 60, True),
    _case(10, '"Winter Choir Concert" on 12 Jan 2028. Tickets: one hundred seats at the church. It will not be streamed.',
          "Winter Choir Concert", "2028-01-12", 100, False),
    _case(11, 'Please note "Open Source Sprint" moved from 2 August to 9 August 2027. It holds 40 people on Discord.',
          "Open Source Sprint", "2027-08-09", 40, True),
    _case(12, '"Marathon Training Kickoff" - Sunday 14 November 2027. Sixty runners maximum; we meet at the park gate.',
          "Marathon Training Kickoff", "2027-11-14", 60, False),
    _case(13, 'Book now for "Sourdough Basics", 2027-10-08. Seats: two fewer than fifty. Taught in our kitchen.',
          "Sourdough Basics", "2027-10-08", 48, False),
    _case(14, '"Python for Biologists" is held the day after Christmas 2027 over Teams. 35 people can join.',
          "Python for Biologists", "2027-12-26", 35, True),
    _case(15, '"Board Game Cafe Night", Aug 21 2027. We have six tables of three seats each at the cafe.',
          "Board Game Cafe Night", "2027-08-21", 18, False),
    _case(16, '"Photography Walk": 5 September 2027. Capacity 25. A guided walk through the old town.',
          "Photography Walk", "2027-09-05", 25, False),
    _case(17, '"Quarterly Town Hall" on 15 October 2027. The Zoom link is below. 200 seats maximum on the call.',
          "Quarterly Town Hall", "2027-10-15", 200, True),
    _case(18, '"Knitting Circle", Wednesday, 2027-06-02. We have room for nine. Meet in the library basement; there is no online option.',
          "Knitting Circle", "2027-06-02", 9, False),
    _case(19, '"Hackathon Weekend" starts Saturday 20 November 2027. Sixty-four seats, and everyone codes from home.',
          "Hackathon Weekend", "2027-11-20", 64, True),
    _case(20, '"Wine Tasting Evening" is at the cellar on 11 June 2027 (not the 10th as announced before). Eight tables of six seats.',
          "Wine Tasting Evening", "2027-06-11", 48, False),
]


def without(complete, case):
    return complete(SYSTEM, case["text"])


def with_pattern(complete, case):
    try:
        return json.dumps(run(complete, case["text"]), sort_keys=True)
    except GuardError as error:
        return f"GuardError: {error}"


def correct(answer, case):
    record = extract_json(answer)
    return record is not None and not validate(record) and record == case["expected"]
