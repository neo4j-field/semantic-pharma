# Testing Fabric loads

Two small data sets can test Fabric loads before the generator's full data set exists.

## 1. Five-row smoke file

This one is ready now. `uv run pharma-infra fabric smoke-load` loads one table, `MATERIAL_NDC_XREF`, into the Lakehouse. It uses `data/fabric/dbo/MATERIAL_NDC_XREF.parquet` (85 rows) when the generator has written it. If not, it writes the 5-row file itself with `infra/smoke/make_smoke_parquet.py`.

The test checks that the table lands in `dbo`. `fab table load` does not support schema-enabled Lakehouses (fabric-cli issue #279), so the default method uploads with the OneLake DFS API and loads with the Load Schema Table (beta) API. `--method fab` runs `fab cp` and `fab table load`, to confirm the documented failure.

- **Settings:** The command needs `FABRIC_WORKSPACE_NAME`, `FABRIC_WORKSPACE_ID` and `FABRIC_LAKEHOUSE_ID`, and `az login` for the token. `--method fab` needs only `FABRIC_WORKSPACE_NAME`.
- **Cost:** The capacity must be active. The test uses a little capacity time.
- **Safety:** The command asks before it runs. `--dry-run` shows the commands without running them.

```bash
uv run pharma-infra fabric smoke-load --dry-run
uv run pharma-infra fabric smoke-load              # default: OneLake DFS + Load Schema Table API
uv run pharma-infra fabric smoke-load --method fab # fab cp + fab table load, expected to fail
```

This tests the upload and load commands. It does not test the `pharma-load` Python code.

## 2. The loader's test data set

This one needs one small script. The `pharma-load` tests build a small data set in the real manifest format. It has 6 tables: 3 Databricks tables and 3 Fabric tables. The Fabric tables are `MATERIAL_NDC_XREF`, `DC_INV` and `BOM` in `SUPPLY_DEMO.dbo`.

Today the data set exists only inside the tests, in `write_fixture` at `tests/pharma_load/conftest.py:248`. A short script could write it to a folder. Then you would run:

```bash
pharma-load fabric --manifest <dir>/data/manifest.json
pharma-load verify --manifest <dir>/data/manifest.json
```

This checks the whole real path: the manifest, the upload, the load, the row-count check and the run log.

The catch is that this is a small subset. It covers 3 of the 14 real `SUPPLY_DEMO` tables, and its columns and rows are test data, not the generator's.
