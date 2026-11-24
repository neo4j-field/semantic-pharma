"""Fixed names every infra command shares.

The catalog, schema and role names are contract names from C1 in
docs/semantic-plan.md. They are fixed on purpose. The staging and smoke names
are choices made here.
"""

from __future__ import annotations

PHARMA_DEMO_CATALOG = "pharma_demo"
PHARMA_SEMANTIC_CATALOG = "pharma_semantic"
SUPPLY_FOREIGN_CATALOG = "supply_demo"
PHARMA_DEMO_SCHEMAS = ("biz", "core", "mart", "raw_3p", "ref", "sandbox")
PHARMA_SEMANTIC_SCHEMAS = ("metrics", "ref", "tools", "memory")
PHARMA_ROLES = ("FIELD_SALES", "COMP_ANALYST", "MARKET_ACCESS", "SUPPLY_PLANNER")

# The Databricks loader reads PHARMA_STAGING_VOLUME_PATH, built from these.
STAGING_SCHEMA = "staging"
STAGING_VOLUME = "parquet"

# Smoke-test objects. pharma-infra teardown smoke removes every one of them.
SMOKE_SCHEMA = "p1_smoke"
SMOKE_GENIE_TITLE = "semantic-pharma P1 smoke"
