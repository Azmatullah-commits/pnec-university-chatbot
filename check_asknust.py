"""Offline retrieval check for the updated AskNUST FAQ and the supplied IDs.

Run python check_asknust.py from the application directory. These prompts are
a development set. Reserve other student questions for a final evaluation.
"""

from statistics import median
from time import perf_counter

import chatbot as bot


# Each expected ID identifies one answer. Equivalent answer strings count too.
CASES = [
    (57, 'Can I do an internship while studying CS?'),
    (104, 'I need an NOC for my internship. Can the university issue one?'),
    (120, 'Can I take a BS in CS here at PNEC?'),
    (154, 'Is there a gym on the PNEC campus?'),
    (238, 'Will asking for financial aid change my admission chances at NUST?'),
    (248, 'Can I appeal if NUST turns down my financial aid request?'),
    (429, 'What weight does the entry test carry in NUST merit?'),
    (583, 'Where is the campus stationery shop?'),
    (593, 'What dress code do students follow at PNEC?'),
    (595, 'How do I get my exam rechecked?'),
    (696, 'What CGPA do I need for graduation at NUST?'),
    (737, 'What can I do with Qalam and LMS?'),
    (31, 'How many semesters does the academic year have?'),
    (33, 'When does the first class usually start?'),
    (39, 'Do the quizzes and assignments matter?'),
    (41, 'Am I allowed to repeat a course?'),
    (42, 'Is there a summer term at PNEC?'),
    (47, 'How many semesters will it take me to finish BSCS?'),
    (79, 'Do I need a medical exam to get admitted?'),
    (123, 'Which engineering departments are on this campus?'),
    (131, 'Can I pursue an MS in cyber security at PNEC?'),
    (148, 'Do civilians get hostel accommodation?'),
    (159, 'What societies or student clubs can I join at PNEC?'),
    (178, 'I need the short leave form. Where do I get it?'),
    (187, 'As a civilian, do I have to submit police verification?'),
    (223, 'Where is my invoice for the NUST admission fee?'),
    (242, 'Can I pay my NUST fee in instalments?'),
    (391, 'Is there a civilian student adviser here?'),
    (414, 'How can I email PDC?'),
    (437, 'Can an ICS applicant for computing sit NET engineering?'),
    (539, 'Where do I send a complaint about the hostel?'),
    (590, 'I lost my student ID card. What should I do now?'),
    (677, 'Where in Karachi should I buy my PNEC uniform?'),
    (723, 'How can I request my provisional certificate?'),
    (739, 'Can I take a minor during my degree at NUST?'),
    (754, 'Is there a short course in web designing from PDC?'),
]
OFF_TOPIC = [
    'How can I build a spaceship?',
    'What is the weather on Mars?',
    'Explain quantum entanglement in detail.',
    'Where can I buy car insurance?',
    'How do I cook biryani?',
    'What is the stock price of Tesla?',
]


def check():
    targets = {
        int(row.id.rsplit(":", 1)[1]): row.answer
        for row in bot.data.itertuples()
        if row.id.startswith("pnec_dataset")
    }
    missing = {key for key, _ in CASES} - targets.keys()
    if missing:
        raise ValueError(f"FAQ version differs. Check IDs {sorted(missing)}")
    bot.clear_retrieval_cache()
    ranks = []
    durations = []
    declined = 0
    for key, query in CASES + [(None, text) for text in OFF_TOPIC]:
        categories = bot.get_category(query)
        start = perf_counter()
        hit = bot.retrieve_with_metadata(query, categories, top_k=5)
        durations.append((perf_counter() - start) * 1000)
        if key is None:
            declined += int(not hit["confident"])
            continue
        rank = next(
            (position for position, row in enumerate(hit["context"], 1)
             if row["answer"] == targets[key]),
            None,
        )
        ranks.append(rank)
        if rank != 1:
            print(f"FAQ {key} - rank {rank or 'outside top 5'} - {query}")

    for cutoff in (1, 3, 5):
        count = sum(r is not None and r <= cutoff for r in ranks)
        print(f"Top {cutoff} - {count}/{len(CASES)}")
    print(f"Off-topic refusals - {declined}/{len(OFF_TOPIC)}")
    print(f"Median retrieval time over {len(durations)} queries - {median(durations):.2f} ms")


if __name__ == "__main__":
    check()
