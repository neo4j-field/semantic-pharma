"""Resource defaults and the authored deployment templates."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pharma_settings import EnvFileError, read_env_file
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

REPO = Path(__file__).resolve().parents[2]


def test_sample_environment_preserves_resource_defaults() -> None:
    assert ResourceNames.from_env(read_env_file(REPO / ".env.sample")) == DEFAULT_NAMES


@pytest.mark.parametrize(
    "settings",
    [
        {"PHARMA_DBX_DATA_CATALOG": "different.catalog"},
        {"PHARMA_DBX_DATA_CATALOG": DEFAULT_NAMES.semantic_catalog},
        {"PHARMA_DBX_FIELD_SALES_GROUP": "COMP_ANALYST"},
    ],
)
def test_invalid_resource_names_are_rejected(settings: dict[str, str]) -> None:
    with pytest.raises(EnvFileError):
        ResourceNames.from_env(settings)


def test_authored_deployment_inputs_use_resource_settings() -> None:
    # Generated artifacts, snapshot fixtures and package entry points have fixed names.
    inputs = [
        *(REPO / "infra/databricks/sql").glob("*.sql"),
        *(REPO / "semantic/shared/knowledge").glob("*.yaml"),
        *(REPO / "eval/config").glob("*.yaml"),
        REPO / "eval/grader/scrub.yaml",
    ]
    literals = "|".join(map(re.escape, DEFAULT_NAMES.catalog_settings().values()))
    catalog = re.compile(rf"(?<![\w:])(?:{literals})(?!\w)", re.IGNORECASE)
    violations = [
        f"{path.relative_to(REPO)}:{number}"
        for path in sorted(inputs)
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if catalog.search(line)
    ]
    assert not violations, "\n".join(violations)


def test_tools_translate_catalogs_between_deployment_and_frozen_names() -> None:
    names = ResourceNames.from_env(
        {
            "PHARMA_DBX_DATA_CATALOG": "benchmark_data",
            "PHARMA_DBX_SEMANTIC_CATALOG": "benchmark_layer",
            "FABRIC_LAKEHOUSE_NAME": "BENCHMARK_SUPPLY",
        }
    )
    logical_table = f"{DEFAULT_NAMES.data_catalog}.core.product"
    physical_table = f"{names.data_catalog}.core.product"
    assert names.logical(physical_table) == logical_table
    assert names.physical_value({logical_table: [logical_table, None]}) == {
        physical_table: [physical_table, None]
    }
