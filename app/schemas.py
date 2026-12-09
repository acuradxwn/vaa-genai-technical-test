from typing import Annotated, Optional

from pydantic import BaseModel, Field, StringConstraints


class TravelQuery(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    previous_question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)] | None = None


class HelpResponse(BaseModel):
    answer: str
    sources: list[str]
    source_titles: dict[str, str] = Field(default_factory=dict)
    follow_up_questions: list[str] = Field(default_factory=list)
    context_question: str | None = None
    confidence: Optional[float] = Field(
        None, description="Cosine similarity of the closest cited excerpt"
    )
