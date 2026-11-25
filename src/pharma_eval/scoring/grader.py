"""The blind LLM grader.

The grader sees the question, the check rule, the answer key and the final answer,
scrubbed of every arm-identifying tool name and term. It never sees the arm, the tool
trail or the transcript. A caller may add run facts, such as "RUN FACT: the run did
not query <table>.", as lines after the check rule. A run fact states an outcome, never
the SQL, so the grader stays blind to the arm. It returns JSON that matches
eval/grader/grader_schema.json.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from pharma_eval.agent.cost import Usage
from pharma_eval.agent.llm import LLMClient
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

DEFAULT_GRADER_DIR = Path("eval/grader")
VALID_SCORES = (0.0, 0.5, 1.0)
VERDICTS = {1.0: "correct", 0.5: "partial", 0.0: "incorrect"}
GRADER_SYSTEM = "You are a strict, fair grader. Reply only with the JSON object."


# AI Gateway request tags, so the grader's usage is kept apart from the runs'.
GRADER_TAGS = {"role": "grader"}


class GraderError(ValueError):
    """The grader reply was not valid JSON for the schema."""


@dataclass(frozen=True)
class Scrubber:
    """Replaces arm tool names with [tool] and layer terms with [source]."""

    tools: tuple[str, ...]
    terms: tuple[str, ...]

    @classmethod
    def load(cls, path: Path) -> Scrubber:
        """The scrub.yaml terms, plus the env's semantic catalog when it is renamed.

        scrub.yaml names the default catalog literally, so a catalog renamed only
        in the env is added here. A run with no catalog_settings is then scrubbed.
        """
        text = path.read_text(encoding="utf-8")
        names = ResourceNames.from_env()
        data = yaml.safe_load(names.render(text))
        historical = yaml.safe_load(DEFAULT_NAMES.render(text))
        renamed = (
            [names.semantic_catalog]
            if names.semantic_catalog != DEFAULT_NAMES.semantic_catalog
            else []
        )
        terms = tuple(
            dict.fromkeys(
                [*data.get("terms", []), *historical.get("terms", []), *renamed]
            )
        )
        return cls(tools=tuple(data.get("tools", [])), terms=terms)

    def for_resources(self, resources: ResourceNames) -> Scrubber:
        """Include the semantic catalog recorded with an archived answer."""
        catalog = resources.semantic_catalog
        if catalog == DEFAULT_NAMES.semantic_catalog or catalog in self.terms:
            return self
        return replace(self, terms=(*self.terms, catalog))

    def scrub(self, text: str) -> str:
        replacements = [(t, "[tool]") for t in self.tools] + [
            (t, "[source]") for t in self.terms
        ]
        for term, token in sorted(replacements, key=lambda r: len(r[0]), reverse=True):
            pattern = rf"(?<![\w]){re.escape(term)}(?![\w])"
            text = re.sub(pattern, token, text, flags=re.IGNORECASE)
        return text


@dataclass(frozen=True)
class GradeResult:
    score: float
    verdict: str
    correct_facts: list[str]
    missed_or_wrong: list[str]
    rationale: str
    usage: Usage


def clamp_score(value: float) -> float:
    """Snap any number to the nearest allowed score."""
    return min(VALID_SCORES, key=lambda s: abs(s - value))


@dataclass
class Grader:
    """One blind LLM grader built on the same client seam as the agent."""

    llm: LLMClient
    prompt_template: str
    schema: dict[str, Any]
    scrubber: Scrubber

    @classmethod
    def from_dir(cls, llm: LLMClient, grader_dir: Path = DEFAULT_GRADER_DIR) -> Grader:
        return cls(
            llm=llm,
            prompt_template=(grader_dir / "grader_prompt.md").read_text(
                encoding="utf-8"
            ),
            schema=json.loads((grader_dir / "grader_schema.json").read_text("utf-8")),
            scrubber=Scrubber.load(grader_dir / "scrub.yaml"),
        )

    def prompt(
        self,
        question: str,
        check: str,
        key: Any,
        answer: str,
        run_facts: Sequence[str] = (),
    ) -> str:
        """The filled-in prompt. Each run fact goes on its own line after the check
        rule. With no run facts the prompt is the template filled in as before.

        A bare str is refused: it is a Sequence[str] too, and would put one
        character on each line.
        """
        if isinstance(run_facts, str):
            raise TypeError("run_facts must be a sequence of facts, not one str")
        return self.prompt_template.format(
            question=question,
            check="\n".join([check, *run_facts]),
            key=json.dumps(key, ensure_ascii=False),
            answer=self.scrubber.scrub(answer),
        )

    def grade(
        self,
        question: str,
        check: str,
        key: Any,
        answer: str,
        run_facts: Sequence[str] = (),
    ) -> GradeResult:
        content = self.prompt(question, check, key, answer, run_facts)
        response = self.llm.create(
            system=GRADER_SYSTEM,
            messages=[{"role": "user", "content": content}],
            output_format={"type": "json_schema", "schema": self.schema},
            tags=GRADER_TAGS,
        )
        text = "".join(
            b.get("text", "") for b in response.content if b.get("type") == "text"
        )
        try:
            data = json.loads(text)
            score = clamp_score(float(data["score"]))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise GraderError(f"unparseable grader reply: {text[:200]!r}") from exc
        return GradeResult(
            score=score,
            verdict=VERDICTS[score],
            correct_facts=list(data.get("correct_facts", [])),
            missed_or_wrong=list(data.get("missed_or_wrong", [])),
            rationale=str(data.get("rationale", "")),
            usage=response.usage,
        )
