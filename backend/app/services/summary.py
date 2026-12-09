"""Plain-language summary from staff-reviewed items. Never sees the raw note."""

import logging

from app.models import CarePlan
from app.schemas import SummaryItem
from app.services import llm
from app.services.readability import TARGET_GRADE, fk_grade

log = logging.getLogger(__name__)


def summary_items(plan: CarePlan) -> list[SummaryItem]:
    """Only these fields go to the model: no note text, no quotes, no patient details."""
    return [
        SummaryItem(
            type=i.type, description=i.description, due_date=i.due_date, frequency=i.frequency
        )
        for i in plan.items
    ]


def generate_summary(plan: CarePlan) -> tuple[str, float]:
    items = summary_items(plan)
    text = llm.summarize(items)
    grade = fk_grade(text)
    if grade > TARGET_GRADE and llm.mode() != "mock":
        log.info("summary grade %.1f above target, retrying once", grade)
        retry = llm.summarize(
            items,
            feedback=f"Your last draft scored Flesch-Kincaid grade {grade}. Rewrite it at grade 5: "
            "shorter sentences and words with fewer syllables.",
        )
        retry_grade = fk_grade(retry)
        if retry_grade < grade:
            text, grade = retry, retry_grade
    return text, grade
