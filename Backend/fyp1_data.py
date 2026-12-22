"""FYP 1 pilot data: the 43 responses from the Bilingual Rapid Mini-Survey.

The data lives in data/fyp1_rapid_survey.csv (no names, no free-text comments).
load_fyp1_data() copies it into an empty database, so a fresh deployment starts
with the same results the study already collected.
"""
import csv
import json
from pathlib import Path

import survey

DATA_FILE = Path(__file__).with_name("data") / "fyp1_rapid_survey.csv"
RAPID_INSTRUMENT = "STTB-RAPID-15"

# The rapid survey asks one question per variable, in framework order.
# Its answer stands in for the other four statements of that variable.
RAPID_CODES = ["TA1.2", "TA2.2", "TA3.3", "ER1.3", "ER2.1", "ER3.1", "PC1.2", "PC2.1",
               "PC3.1", "SR1.1", "SR2.2", "SR3.4", "DI1.1", "DI2.3", "DI3.3"]
_VARIABLE_OF = {q["code"]: q["variable"] for q in survey.QUESTIONS}


def expand_rapid_answers(mini):
    """Turn 15 rapid answers {code: 1-5} into answers for all 75 questions."""
    by_variable = {_VARIABLE_OF[code]: value for code, value in mini.items()}
    return {q["code"]: by_variable[q["variable"]] for q in survey.QUESTIONS}


def load_fyp1_data(conn):
    """Load the pilot responses if the database has none. Returns how many were added.

    Does nothing after an admin purge, which sets system_config 'seeded' to 'false'.
    """
    cur = conn.cursor()
    purged = cur.execute("SELECT name FROM sqlite_master WHERE name='system_config'").fetchone() and \
        cur.execute("SELECT val FROM system_config WHERE key='seeded'").fetchone()
    if (purged and purged[0] == "false") or cur.execute("SELECT COUNT(*) FROM respondents").fetchone()[0]:
        return 0
    added = 0
    with open(DATA_FILE, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            mini = {code: int(row[f"q{i}"]) for i, code in enumerate(RAPID_CODES, 1)}
            answers = expand_rapid_answers(mini)
            result = survey.calculate_sttb_index(answers)
            p = result["pillar_scores"]
            cur.execute("INSERT INTO respondents (age_group, gender, occupation, district, submitted_at) VALUES (?,?,?,?,?)",
                        (row["age_group"], row["gender"], row["occupation"], row["district"], row["submitted_at"]))
            rid = cur.lastrowid
            cur.execute("INSERT INTO survey_responses (respondent_id, responses_json, instrument_version) VALUES (?,?,?)",
                        (rid, json.dumps(answers), RAPID_INSTRUMENT))
            cur.execute("INSERT INTO computed_scores (respondent_id, ps1_transparency, ps2_ethics, ps3_privacy, "
                        "ps4_security, ps5_inclusion, sttb_index, trust_level) VALUES (?,?,?,?,?,?,?,?)",
                        (rid, p["P1"], p["P2"], p["P3"], p["P4"], p["P5"],
                         result["sttb_index"], result["trust_evaluation"]["level"]))
            added += 1
    conn.commit()
    return added
