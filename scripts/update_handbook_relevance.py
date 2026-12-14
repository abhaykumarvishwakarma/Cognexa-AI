import json
from pathlib import Path

from app.modules.evaluation.schemas import EvaluationDataset

DATASET_PATH = Path("data/evaluation/handbook_retrieval.json")

DOCUMENT_ID = "f12e61f3-8294-46f1-a7c7-61418b137078"

QUESTIONS = [
    "How many remote-working days can an employee request?",
    "How many annual leave days do full-time employees receive?",
    "When can HR request supporting documentation for sick leave?",
    "When is a leave request considered approved?",
    "What is the annual learning allowance?",
    "What should an employee do after a suspected security incident?",
    "What information must not be submitted to unapproved public AI services?",
    "What must employees return before leaving the organization?",
]

# Each row contains relevance grades for chunks 0 through 12.
GRADES = [
    [0, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 3],
    [0, 0, 0, 0, 3, 0, 3, 0, 0, 0, 0, 0, 3],
    [0, 0, 0, 0, 3, 3, 1, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 1, 0, 3, 0, 0, 0, 0, 0, 3],
    [0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 1, 0, 3],
    [0, 0, 0, 0, 0, 0, 0, 0, 1, 3, 0, 0, 3],
    [0, 0, 1, 0, 0, 0, 0, 0, 1, 3, 0, 0, 3],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0],
]


def main() -> None:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    if len(data["cases"]) != len(QUESTIONS):
        raise ValueError("Unexpected number of evaluation cases.")

    for index, (case, question, grades) in enumerate(
        zip(data["cases"], QUESTIONS, GRADES, strict=True)
    ):
        if case["question"] != question:
            raise ValueError(f"Question mismatch at case {index + 1}.")

        case["relevance_grades"] = {
            f"{DOCUMENT_ID}:{chunk_index}": grade
            for chunk_index, grade in enumerate(grades)
        }

    # Validate the complete dataset before writing it.
    validated = EvaluationDataset.model_validate(data)

    DATASET_PATH.write_text(
        json.dumps(validated.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8",
    )

    print("Benchmark relevance judgments updated successfully.")
    print(f"Dataset: {validated.name}")
    print(f"Questions: {len(validated.cases)}")
    print(f"Judgments: {sum(len(c.relevance_grades) for c in validated.cases)}")
    print(
        "Relevant judgments:",
        sum(
            grade > 0
            for case in validated.cases
            for grade in case.relevance_grades.values()
        ),
    )
    print(
        "Irrelevant judgments:",
        sum(
            grade == 0
            for case in validated.cases
            for grade in case.relevance_grades.values()
        ),
    )


if __name__ == "__main__":
    main()
