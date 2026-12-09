"""Flesch-Kincaid grade for patient-facing text."""

import textstat

TARGET_GRADE = 6.0


def fk_grade(text: str) -> float:
    return round(float(textstat.flesch_kincaid_grade(text)), 1)
