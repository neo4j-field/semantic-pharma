"""``PHARMA_NEO4J_INSTANCE``: which of the two Neo4j instances a command uses.

- ``scored``: instance 1, the NEO4J_* names. Scored runs use it.
- ``dev``: instance 2, the TWO_NEO4J_* names. Development work uses it.
- Unset or empty: no instance is selected, and the NEO4J_* names are read.

The value must be exactly ``scored`` or ``dev``. Case is not folded and spaces
are not trimmed. The reader reads only the mapping it is given and never loads
the settings file.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from enum import StrEnum

INSTANCE_VAR = "PHARMA_NEO4J_INSTANCE"


class Neo4jInstance(StrEnum):
    SCORED = "scored"
    DEV = "dev"


class Neo4jInstanceError(ValueError):
    """``PHARMA_NEO4J_INSTANCE`` holds a value other than the valid ones."""


_BAD_VALUE = (
    f"{INSTANCE_VAR} must be "
    + " or ".join(f"'{i.value}'" for i in Neo4jInstance)
    + ", or unset"
)


def neo4j_instance(env: Mapping[str, str] = os.environ) -> Neo4jInstance | None:
    """The selected instance, or None when the selector is unset or empty.

    Any other value raises Neo4jInstanceError. The message never shows the value.
    """
    value = env.get(INSTANCE_VAR, "")
    if not value:
        return None
    try:
        return Neo4jInstance(value)
    except ValueError:
        raise Neo4jInstanceError(_BAD_VALUE) from None
