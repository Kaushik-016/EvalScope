from typing import Literal, Annotated
from pydantic import BaseModel, Field, ConfigDict, StringConstraints, model_validator

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Case(Strict):
    id: Short
    question: Long
    reference: Long
    context: str = Field(default="", max_length=12000)
    required: list[Short] = Field(default_factory=list, max_length=20)
    category: Short = "general"

class Dataset(Strict):
    name: Short
    description: str = Field(default="", max_length=1000)
    cases: list[Case] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_cases(self):
        if len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError("Case IDs must be unique")
        return self

class RunRequest(Strict):
    dataset_id: Short = "support-v1"
    name: Short
    provider: Literal["fixture-baseline", "fixture-candidate", "compatible"] = "fixture-candidate"
    system_prompt: str = Field(default="Answer the question using the provided context. Be concise.", max_length=4000)
    baseline_id: str | None = Field(default=None, max_length=120)
    pass_threshold: float = Field(default=0.65, ge=0, le=1)
    max_pass_drop: float = Field(default=0.05, ge=0, le=1)

class TraceInput(Strict):
    model: Short
    question: Long
    response: str = Field(max_length=24000)
    latency_ms: float = Field(ge=0, le=3600000, allow_inf_nan=False)
    input_tokens: int | None = Field(default=None, ge=0, le=10000000)
    output_tokens: int | None = Field(default=None, ge=0, le=10000000)
    cost_usd: float | None = Field(default=None, ge=0, le=100000, allow_inf_nan=False)
    status: Literal["ok", "error"] = "ok"
