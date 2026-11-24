"""``pharma-knowledge``: validate knowledge, derive contracts, import reference data."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from pharma_semantic.shared.cli_common import (
    DEFAULT_DATA,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    load_settings,
)
from pharma_semantic.shared.contracts import write_tables_contract
from pharma_semantic.shared.knowledge import (
    DEFAULT_KNOWLEDGE_DIR,
    KnowledgeError,
    load_knowledge,
)
from pharma_semantic.shared.manifest import ManifestError, load_manifest
from pharma_semantic.shared.reference import ReferenceImportError, import_reference
from pharma_semantic.shared.validate import validate


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pharma-knowledge", description=__doc__)
    parser.add_argument(
        "--knowledge",
        type=Path,
        default=DEFAULT_KNOWLEDGE_DIR,
        help="knowledge directory (default: %(default)s)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("validate", help="check every name against the C1 manifest")
    check.add_argument("--manifest", type=Path, required=True)
    check.add_argument("--quiet", action="store_true", help="hide warnings")

    contracts = sub.add_parser("contracts", help="derive contracts/tables.json")
    contracts.add_argument("--manifest", type=Path, required=True)
    contracts.add_argument("--out", type=Path, default=Path("contracts"))

    ref = sub.add_parser("import-reference", help="import reference data from data/")
    ref.add_argument("--data", type=Path, default=DEFAULT_DATA)
    return parser


def _validate(args: argparse.Namespace) -> int:
    kb = load_knowledge(args.knowledge)
    report = validate(kb, load_manifest(args.manifest))
    for msg in report.errors:
        print(f"ERROR {msg}")
    if not args.quiet:
        for msg in report.warnings:
            print(f"WARN  {msg}")
    print(
        f"{report.refs_checked} references checked, "
        f"{len(report.errors)} errors, {len(report.warnings)} warnings"
    )
    return EXIT_OK if report.ok else EXIT_FAILED


def _contracts(args: argparse.Namespace) -> int:
    kb = load_knowledge(args.knowledge)
    manifest = load_manifest(args.manifest)
    report = validate(kb, manifest)
    if not report.ok:
        for msg in report.errors:
            print(f"ERROR {msg}")
        print("validation failed; contracts not written")
        return EXIT_FAILED
    path = write_tables_contract(manifest, kb, args.out)
    print(f"wrote {path} ({len(manifest.tables)} tables)")
    return EXIT_OK


def _import_reference(args: argparse.Namespace) -> int:
    kb = load_knowledge(args.knowledge)
    try:
        written = import_reference(kb, args.data)
    except ReferenceImportError as exc:
        for msg in exc.errors:
            print(f"ERROR {msg}")
        print("import failed; nothing written")
        return EXIT_FAILED
    for f in written:
        print(f"wrote {f.path} ({f.rows} rows)")
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    load_settings("pharma-knowledge")
    args = _parser().parse_args(argv)
    handlers = {
        "validate": _validate,
        "contracts": _contracts,
        "import-reference": _import_reference,
    }
    try:
        return handlers[args.command](args)
    except (KnowledgeError, ManifestError, FileNotFoundError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
