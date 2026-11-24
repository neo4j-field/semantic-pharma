"""The fab CLI loader and the OneLake API fallback, against fakes."""

from __future__ import annotations

import sys

import pytest

from pharma_load import fabric_loader
from pharma_load.fabric_loader import (
    FABRIC_SCOPE,
    STORAGE_SCOPE,
    SubprocessRunner,
)
from pharma_load.manifest import load_manifest
from pharma_load.report import LoadError


def test_fab_commands(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    report = platforms.fab_loader().load(manifest)
    assert report.method == "fab-cli"
    assert report.tables == [
        "SUPPLY_DEMO.dbo.MATERIAL_NDC_XREF",
        "SUPPLY_DEMO.dbo.DC_INV",
        "SUPPLY_DEMO.dbo.BOM",
    ]
    assert report.warnings == []
    xref = manifest.tables[3]
    remote = (
        "semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse/"
        "Files/staging/fabric/dbo/MATERIAL_NDC_XREF.parquet"
    )
    assert platforms.fab.calls[:2] == [
        ["fab", "cp", str(xref.path), remote, "-f"],
        [
            "fab",
            "table",
            "load",
            "semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse/Tables/dbo/MATERIAL_NDC_XREF",
            "--file",
            remote,
            "--mode",
            "overwrite",
            "--format",
            "format=parquet",
        ],
    ]
    assert len(platforms.fab.calls) == 6


def test_fab_failure_names_the_table(platforms) -> None:  # type: ignore[no-untyped-def]
    platforms.fab.fail_on = "load"
    manifest = load_manifest(platforms.manifest_path)
    with pytest.raises(
        LoadError, match=r"MATERIAL_NDC_XREF: fab table load failed .*NotFound"
    ):
        platforms.fab_loader().load(manifest)


def test_fabric_comments_become_warnings(  # type: ignore[no-untyped-def]
    make_platforms, fixture_tables
) -> None:
    fixture_tables[4].comment = "Daily inventory snapshot by DC."
    platforms = make_platforms(fixture_tables)
    report = platforms.fab_loader().load(load_manifest(platforms.manifest_path))
    assert report.warnings == [
        "SUPPLY_DEMO.dbo.DC_INV: the Lakehouse cannot store comments, "
        "so the manifest comments were not applied"
    ]


def test_api_upload_and_load(  # type: ignore[no-untyped-def]
    platforms, monkeypatch
) -> None:
    monkeypatch.setattr(fabric_loader, "UPLOAD_CHUNK_BYTES", 512)
    manifest = load_manifest(platforms.manifest_path)
    report = platforms.api_loader().load(manifest)
    assert report.method == "onelake-api"
    assert len(report.tables) == 3
    staged = platforms.http.onelake / "Files/staging/fabric/dbo/BOM.parquet"
    assert staged.read_bytes() == manifest.tables[5].path.read_bytes()
    first = [r for r in platforms.http.requests if "MATERIAL_NDC_XREF" in r[1]]
    assert first[0] == (
        "PUT",
        "https://onelake.dfs.fabric.microsoft.com/11111111-1111-1111-1111-111111111111/"
        "22222222-2222-2222-2222-222222222222/Files/staging/fabric/dbo/"
        "MATERIAL_NDC_XREF.parquet?resource=file",
    )
    appends = [r for r in first if "action=append" in r[1]]
    assert len(appends) > 1
    assert "action=flush" in first[len(appends) + 1][1]
    assert first[-1] == (
        "POST",
        "https://api.fabric.microsoft.com/v1/workspaces/11111111-1111-1111-1111-111111111111/"
        "lakehouses/22222222-2222-2222-2222-222222222222/schemas/dbo/tables/"
        "MATERIAL_NDC_XREF/load?beta=True",
    )
    refresh = [r for r in platforms.http.requests if "sqlEndpoints" in r[1]]
    assert refresh == [
        (
            "POST",
            "https://api.fabric.microsoft.com/v1/workspaces/11111111-1111-1111-1111-111111111111/"
            "sqlEndpoints/sql-1/refreshMetadata",
        )
    ]
    assert platforms.http.requests[-1][1].endswith("/result")
    # Three table loads, then the metadata refresh.
    assert platforms.sleeps == [2.0, 5.0] * 4
    assert set(platforms.tokens.scopes) == {STORAGE_SCOPE, FABRIC_SCOPE}


def test_api_refresh_names_tables_that_did_not_sync(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    platforms.http.refresh_failures = ["BOM"]
    with pytest.raises(LoadError, match="metadata failed for BOM"):
        platforms.api_loader().load(manifest)


def test_api_load_failure(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    platforms.http.fail_loads = True
    with pytest.raises(
        LoadError, match=r"Load Table SUPPLY_DEMO\.dbo\.MATERIAL_NDC_XREF failed"
    ):
        platforms.api_loader().load(manifest)


def test_api_load_times_out(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    platforms.http.running_polls = 1000
    now = [0.0]
    loader = fabric_loader.OneLakeApiLoader(
        platforms.http,
        platforms.tokens,
        "11111111-1111-1111-1111-111111111111",
        "22222222-2222-2222-2222-222222222222",
        poll_timeout_s=10,
        sleep=lambda s: now.__setitem__(0, now[0] + s),
        clock=lambda: now[0],
    )
    with pytest.raises(LoadError, match="timed out"):
        loader.load(manifest)


def test_api_http_error(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    loader = fabric_loader.OneLakeApiLoader(
        platforms.http, platforms.tokens, "11111111-1111-1111-1111-111111111111", "bad"
    )
    with pytest.raises(
        LoadError, match=r"OneLake create .* HTTP 404: .*ArtifactNotFound"
    ):
        loader.load(manifest)


def test_subprocess_runner() -> None:
    runner = SubprocessRunner(timeout_s=30)
    result = runner.run([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert result.returncode == 3
    with pytest.raises(LoadError, match="cannot run"):
        runner.run(["pharma-load-no-such-command"])
