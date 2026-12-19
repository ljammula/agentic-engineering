import json
import unittest

from patterns.council_of_models import example


class Member:
    """One member's model: its proposal, then a ranking built from the labels it is shown, then (as chair) a merge."""

    def __init__(self, proposal, prefer=None, ballot=None):
        self.proposal, self.prefer, self.ballot = proposal, prefer, ballot
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        if system == example.PROPOSE_SYSTEM:
            return self.proposal
        if system == example.RANK_SYSTEM:
            if self.ballot is not None:
                return self.ballot
            shown = [line.split()[1].rstrip(":") for line in prompt.splitlines() if line.startswith("Proposal ")]
            # Rank by a word the judge likes, then label order.
            texts = dict(zip(shown, prompt.split("Proposal ")[1:]))
            ranking = sorted(shown, key=lambda label: (self.prefer not in texts[label], label))
            return json.dumps({"ranking": ranking})
        return "merged answer"


def council(**overrides):
    members = {
        "seat1": Member("Route by topic so the right team sees it first.", prefer="triage"),
        "seat2": Member("Add auto-triage with a 1-hour target and track median first reply.", prefer="triage"),
        "seat3": Member("Hire more staff.", prefer="triage"),
    }
    members.update(overrides)
    return members


class CouncilTest(unittest.TestCase):
    def test_the_proposal_the_others_rank_first_leads_the_chairs_briefing(self):
        members = council()
        answer, points, author, counted = example.run(members)
        self.assertEqual((answer, counted), ("merged answer", 3))
        best = max(points, key=points.get)
        self.assertEqual(author[best], "seat2")
        chair_prompt = members["seat1"].calls[-1][1]
        self.assertTrue(chair_prompt.split("Proposal ")[1].startswith(f"{best}:"))

    def test_judges_never_see_names_or_their_own_proposal(self):
        members = council(seat3=Member("As seat1 said, hire more staff.", prefer="triage"))
        example.run(members)
        for name, member in members.items():
            ballot = next(p for s, p in member.calls if s == example.RANK_SYSTEM)
            self.assertNotIn(member.proposal.strip(), ballot)
            self.assertNotIn("seat", ballot)
            self.assertEqual(ballot.count("Proposal "), 2)

    def test_a_ballot_that_is_not_a_full_ranking_is_dropped(self):
        for bad in ['{"ranking": ["A"]}', '{"ranking": ["A", "A"]}', "B is best", '{"ranking": ["A", "Z"]}']:
            members = council(seat3=Member("Hire more staff.", ballot=bad))
            self.assertEqual(example.run(members)[3], 2, bad)

    def test_no_readable_ballot_or_too_few_members_has_no_result(self):
        bad = {n: Member("x", ballot="no") for n in ("a", "b", "c")}
        with self.assertRaises(example.NoQuorum):
            example.run(bad)
        with self.assertRaises(example.NoQuorum):
            example.run({"a": Member("x"), "b": Member("y")})

    def test_borda_and_name_hiding(self):
        self.assertEqual(example.borda([["B", "A"], ["B", "C"], ["A", "C"]], "ABC"), {"A": 1, "B": 2, "C": 0})
        self.assertEqual(example.hide_names("Claude and seat2 agree; seat20 not", ["seat2", "claude"]),
                         "[member] and [member] agree; seat20 not")


if __name__ == "__main__":
    unittest.main()
