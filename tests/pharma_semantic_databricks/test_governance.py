"""The hand-written governance files match the shared policies."""

import re

from pharma_semantic.databricks import governance as gov
from pharma_semantic.databricks.common import slug, sql_str
from pharma_semantic.databricks.context import BuildContext


def test_governance_files_match_the_shared_policies(ctx: BuildContext) -> None:
    policy = {p.id: p for p in ctx.kb.policies}
    cs = [c for c in gov.controls(ctx) if c.kind in gov.ABAC_KINDS]
    sql = "".join(p.read_text() for p in sorted(gov.GOVERNANCE_DIR.glob("*.sql")))
    sql = sql.replace("`", "").replace(" ALTER COLUMN ", ".")
    expected = {
        r"FUNCTION ([\w.]+)\(.*\n.*\nCOMMENT (.*)": {
            (c.function, sql_str(f"{c.policy}: {policy[c.policy].text}")) for c in cs
        },
        r"FUNCTION ([\w.]+)\(\)\n.*\n.*\nRETURN (.*);": {
            (
                c.function,
                " OR ".join(
                    f"is_account_group_member({sql_str(r)})"
                    for r in policy[c.policy].permits_roles
                ),
            )
            for c in cs
            if c.kind == "row_filter"
        },
        r"ALTER TABLE ([\w.]+) SET (?:MASK|ROW FILTER) ([\w.]+)": {
            (c.target, c.function) for c in cs
        },
        rf"SET TAG ON \w+ ([\w.]+) {gov.ABAC_TAG_KEY} = (\w+)": {
            (c.target, slug(c.policy)) for c in cs
        },
        r"ON SCHEMA ([\w.]+)\nCOMMENT '(.*)'\n(COLUMN MASK|ROW FILTER) ([\w.]+)"
        rf"[^;]*has_tag_value\('{gov.ABAC_TAG_KEY}', '(\w+)'\)": {
            (
                ".".join(c.target.split(".")[:2]),
                c.policy,
                c.kind.upper().replace("_", " "),
                c.function,
                slug(c.policy),
            )
            for c in cs
        },
    }
    for pattern, want in expected.items():
        assert set(re.findall(pattern, sql)) == want, pattern
