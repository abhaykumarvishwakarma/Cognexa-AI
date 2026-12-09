from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EvaluationCase(BaseModel):
    """One retrieval evaluation question and its expected relevant chunks."""

    model_config = ConfigDict(frozen=True)

    question: str = Field(min_length=1, max_length=4000)
    relevance_grades: dict[str, int]


    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Evaluation question cannot be empty.")
        return normalized


    @field_validator("relevance_grades")
    @classmethod
    def validate_relevance_grades(
        cls,
        value: dict[str, int],
    ) -> dict[str, int]:
        if not value:
            raise ValueError("Relevance grades cannot be empty.")

        if any(not chunk_id.strip() for chunk_id in value):
            raise ValueError("Relevance chunk IDs cannot be empty.")

        if any(
            isinstance(grade, bool)
            or not isinstance(grade, int)
            or grade < 0
            for grade in value.values()
        ):
            raise ValueError("Relevance grades must be non-negative integers.")

        return value

    @model_validator(mode="after")
    def validate_relevant_chunks(self) -> "EvaluationCase":
        if not any(grade > 0 for grade in self.relevance_grades.values()):
            raise ValueError("At least one relevant chunk is required.")
        return self


class EvaluationDataset(BaseModel):
    """Collection of manually labeled retrieval evaluation cases."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=200)
    cases: list[EvaluationCase] = Field(min_length=1)


