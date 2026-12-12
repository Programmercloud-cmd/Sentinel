"""Private, validated experiment plans. Never pass plans or rubrics to Eye."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from eye.scenario import Scenario

Business = Literal["marketplace", "support"]


class SupportControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    volume: float = Field(ge=.25, le=3)
    regression: bool
    affected_queue: Literal["specialist", "standard"] | None
    resolution_probability: float = Field(ge=0, le=.9)


class BenchmarkPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    business: Business
    scenario: Scenario | None
    traffic: float = Field(ge=.25, le=3)
    support: SupportControl | None
    benign: bool
    rubric: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_business(self):
        if self.business == "marketplace":
            if self.support is not None:
                raise ValueError("Support controls cannot be used with the marketplace.")
            if self.scenario and self.scenario.duration_hours != 1:
                raise ValueError("Benchmark effects must last exactly one virtual hour.")
            if self.benign != (self.scenario is None):
                raise ValueError("A marketplace effect is scored as non-benign.")
        else:
            if self.scenario is not None or self.support is None or self.traffic != 1:
                raise ValueError("Support uses its own controls, not marketplace controls.")
            if self.benign == self.support.regression:
                raise ValueError("Support regression and benign flags must disagree.")
            if self.support.regression and self.support.resolution_probability >= .9:
                raise ValueError("A support regression must reduce the resolution probability.")
        return self

    def case(self):
        if self.business == "support":
            control = self.support.model_dump()
        else:
            control = {"traffic": self.traffic}
            if self.scenario:
                control["scenarios"] = (self.scenario.model_copy(update={"premise": None}),)
        return ("custom", self.name, control, self.benign, self.rubric)


PLAN_PROMPT = """Plan one private synthetic monitoring benchmark for the requested business.
Return a JSON object matching the schema. Never execute commands or change the monitoring engine.
Use a one-hour intervention followed by three normal hours. Do not invent capabilities.
Marketplace: traffic is a multiplier .25–3; scenario is null for a benign traffic change or one
validated scenario. Effects: reduce_completions at product_view, cart_add, checkout;
payment_timeout or payment_success_delay at payment; search_rollout at search.
Scope may contain DE/FR, mobile/web, Stripe/Adyen (payment only). Duration must be 1.
For marketplace, support must be null; do not treat hosting geography as customer scope.
Support: scenario must be null and traffic must be 1. Use support.volume .25–3,
regression true for a real resolution failure, affected_queue specialist, standard or null for
both, and resolution_probability 0–.9. Normal probability is .9. A benign intake change
sets regression false. No other effects are available. For both companies use a concise
rubric that describes the expected observable effect and uncertainty, not assumed root causes.
Set benign true only when there is no fault. If the requested intervention cannot be modeled,
return an empty object rather than silently substituting an unrelated fault."""
