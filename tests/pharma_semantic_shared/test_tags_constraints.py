"""P2's tags and constraints from the shared knowledge, contract revision 3.1."""

from __future__ import annotations

import pytest

from pharma_semantic.shared.knowledge import KnowledgeBase
from pharma_semantic.shared.tags_constraints import (
    CERTIFICATION_TAG,
    ColumnTag,
    ForeignKey,
    Tag,
    TagsAndConstraints,
    tags_and_constraints,
)

CERTIFIED = Tag(CERTIFICATION_TAG, "certified")
NOTHING = TagsAndConstraints((), (), (), ())


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        pytest.param(
            "pharma_demo.raw_3p.pathpt_lvl",
            TagsAndConstraints(
                (
                    Tag("pharma_policy_pol_dua_01", "deny"),
                    Tag("pharma_policy_pol_phi_02", "mask"),
                ),
                (ColumnTag("pat_key", "pharma_policy_pol_phi_02", "mask"),),
                (),
                (),
            ),
            id="policy-tags",
        ),
        pytest.param(
            "pharma_demo.core.prescriber",
            TagsAndConstraints(
                (CERTIFIED,),
                (),
                ("prscrbr_me",),
                (
                    ForeignKey("account_id", "pharma_demo.core.account"),
                    ForeignKey("terr_id", "pharma_demo.core.territory"),
                ),
            ),
            id="certified-with-join-path-keys",
        ),
        pytest.param(
            "pharma_demo.core.account",
            TagsAndConstraints((CERTIFIED,), (), ("account_id",), ()),
            id="key-only-from-a-join-path",
        ),
        pytest.param(
            "pharma_demo.raw_3p.rxt_wkly",
            TagsAndConstraints(
                (CERTIFIED,),
                (),
                (),
                (
                    ForeignKey("plan_id", "pharma_demo.core.payer_spine"),
                    ForeignKey("prod_ndc11", "pharma_demo.core.product"),
                    ForeignKey("prscrbr_me", "pharma_demo.core.prescriber"),
                ),
            ),
            id="relationship-keys",
        ),
        pytest.param(
            "pharma_demo.sandbox.pull_for_jen",
            TagsAndConstraints(
                (
                    Tag("pharma_policy_pol_gov_04", "deny"),
                    Tag(CERTIFICATION_TAG, "deprecated"),
                ),
                (),
                (),
                (),
            ),
            id="deprecated",
        ),
        pytest.param(
            "paid_rate", TagsAndConstraints((CERTIFIED,), (), (), ()), id="metric"
        ),
        pytest.param("paid_rate_rep_v1", NOTHING, id="unratified-metric"),
    ],
)
def test_tags_and_constraints_of_one_object(
    kb: KnowledgeBase, name: str, expected: TagsAndConstraints
) -> None:
    assert tags_and_constraints(kb, name) == expected


def test_a_metric_is_known_by_its_knowledge_name(kb: KnowledgeBase) -> None:
    assert "paid_rate_rep_v1" in kb.metrics()
    assert tags_and_constraints(kb, "paid_rate").tag(CERTIFICATION_TAG) == "certified"
    assert tags_and_constraints(kb, "paid_rate").tag("missing") is None
