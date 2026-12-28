"""The model brains (Claude and Groq), checked without calling any API."""

import json
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from parley.agents.contracts import TurnContext
from parley.agents.negotiator import DraftOut, ModelNegotiator, negotiator_prompt
from parley.agents.referee import ModelJudge
from parley.agents.scout import ModelScout
from parley.domain.scenarios import SCENARIOS
from parley.domain.types import Draft, Market
from parley.llm.claude import claude_brains, claude_model
from parley.llm.groq import GroqScout, groq_model
from parley.settings import Settings, make_brains


def context(**changes: Any) -> TurnContext:
    base: dict[str, Any] = {
        "speaker": "you",
        "side": "buy",
        "item": "Used laptop",
        "currency": "$",
        "listing": 60000,
        "sweetener": "cash today",
        "standing": 60000,
        "low": 46000,
        "high": 48000,
        "can_accept": False,
        "round_no": 1,
        "history": ({"speaker": "them", "action": "listing", "price": 60000, "text": "Asking $600."},),
        "market": Market(low=47000, high=52000, typical=50000, count=6),
    }
    return TurnContext(**base | changes)


class Canned:
    """Stands in for ChatAnthropic: hands back one parsed answer (or none, like a refusal)."""

    def __init__(self, parsed: Any):
        self.parsed = parsed

    def with_structured_output(self, schema: Any, **_: Any) -> Any:
        return RunnableLambda(lambda _messages: {"parsed": self.parsed, "raw": None, "parsing_error": None})


def test_the_request_forces_no_tool_and_sets_effort_and_fallbacks():
    model = claude_model("claude-opus-5-6", "low", api_key="not-a-real-key")
    chain: Any = model.with_structured_output(DraftOut, method="json_schema", include_raw=True)
    bound = chain.steps[0].steps__["raw"]  # the model call inside the include_raw wrapper
    payload = model._get_request_payload(negotiator_prompt(context()), **bound.kwargs)
    assert "tool_choice" not in payload
    assert payload["output_config"]["effort"] == "low"
    assert payload["output_config"]["format"]["type"] == "json_schema"
    assert payload["fallbacks"] == "default"


def test_the_other_side_is_never_told_your_research():
    text = " ".join(str(m.content) for m in negotiator_prompt(context(speaker="them", market=None)))
    assert "$500" not in text and "$470" not in text and "$520" not in text


def test_an_answer_becomes_a_draft_in_cents():
    brain = ModelNegotiator(Canned(DraftOut(action="offer", price=470, message="$470?")))
    assert brain.draft(context()) == Draft("offer", 47000, "$470?")


def test_a_refusal_or_bad_output_gives_no_draft():
    assert ModelNegotiator(Canned(None)).draft(context()) is None


def test_the_judge_blocks_when_it_cannot_judge():
    assert ModelJudge(Canned(None)).check(context(), Draft("offer", 46000, "$460?")) is not None


class ToolFake(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **_: Any) -> "ToolFake":
        return self


def test_the_scout_uses_the_search_tool_and_stays_inside_the_data():
    search = AIMessage(content="", tool_calls=[{"name": "search_listings", "args": {}, "id": "1"}])
    answer = AIMessage(content=json.dumps({"low": 300, "high": 520, "typical": 505}))
    market = ModelScout(ToolFake(messages=iter([search, answer]))).research(SCENARIOS["laptop"])
    assert market == Market(low=47000, high=52000, typical=50500, count=6)


def test_claude_brains_are_built_from_one_model():
    brains = claude_brains(claude_model("claude-opus-5-6", "low", api_key="not-a-real-key"))
    assert isinstance(brains.negotiator, ModelNegotiator) and isinstance(brains.judge, ModelJudge)


def test_groq_is_asked_for_a_strict_answer_with_no_more_than_high_effort():
    model = groq_model("openai/gpt-oss-120b", "max", api_key="not-a-real-key")
    chain: Any = model.with_structured_output(DraftOut, method="json_schema", include_raw=True, strict=True)
    bound = chain.steps[0].steps__["raw"]
    assert bound.kwargs["response_format"]["json_schema"]["strict"] is True
    assert model.reasoning_effort == "high"  # GPT-OSS has no "max"


class GroqFake(ToolFake):
    def with_structured_output(self, schema: Any, **options: Any) -> Any:
        assert options == {"method": "json_schema", "strict": True}  # strict mode cannot write sums
        return RunnableLambda(lambda _prompt: schema(low=300, high=520, typical=505))


def test_the_groq_scout_searches_first_then_reports_in_strict_json():
    search = AIMessage(content="", tool_calls=[{"name": "search_listings", "args": {}, "id": "1"}])
    said = AIMessage(content="They go for $300 to $520, typically $505.")
    market = GroqScout(GroqFake(messages=iter([search, said]))).research(SCENARIOS["laptop"])
    assert market == Market(low=47000, high=52000, typical=50500, count=6)


def test_groq_settings_build_model_brains_and_name_the_recording(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    settings = Settings(brains="groq")
    assert isinstance(make_brains(settings).judge, ModelJudge)
    assert settings.recorded_with == "gpt-oss-120b on Groq"
    assert Settings(brains="claude").recorded_with == "claude-opus-5-6"
    assert Settings().recorded_with == "scripted"


def test_a_message_you_send_says_whom_it_speaks_for():
    system, human = negotiator_prompt(context(ghost=True))
    assert "the buyer sends to the seller" in str(system.content)
    assert "opening message" in str(human.content)


class Heard(Canned):
    """A judge model that keeps what it was asked."""

    def with_structured_output(self, schema: Any, **_: Any) -> Any:
        def answer(messages: Any) -> dict[str, Any]:
            self.asked = str(messages[-1].content)
            return {"parsed": self.parsed, "raw": None, "parsing_error": None}

        return RunnableLambda(answer)


def test_the_referee_is_told_which_side_it_checks():
    judge = Heard(None)
    ModelJudge(judge).check(context(), Draft("offer", 46000, "$460?"))
    assert "You are the buyer." in judge.asked
