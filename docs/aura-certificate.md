# Aura certificate issue

## Overview

The B1S runner could not connect to Aura instance 1. Every connection failed with a TLS error. The Aura certificate was valid. The fault was on our side. Python's list of trusted root certificates was missing the root that signs Aura's certificate. The fix points Python at a newer root list. Certificate checks stay on.

## The error

- **Error text:** The error was `self-signed certificate in certificate chain`.
- **Where it failed:** It failed in every Aura step: count, build, check and snapshot.
- **Where it ran:** It failed inside the Claude Code sandbox and outside it, so the sandbox was not the cause.

## What we ruled out

- **Sandbox network rules:** Adding the Aura host to the sandbox and running the wrapper outside the sandbox did not fix it.
- **Cloudflare WARP:** Pausing WARP did not fix it. WARP was not re-signing the certificate.
- **A proxy or interception:** `openssl s_client` showed the real chain, so nothing between us and Aura was swapping certificates:
  - **Server certificate:** The server certificate is CN=neo4j.io. SSL.com TLS Issuing RSA CA R1 issued it.
  - **Issuer:** The issuer is SSL.com TLS Issuing RSA CA R1. SSL.com TLS RSA Root CA 2022 issued it.
  - **Root:** The root is SSL.com TLS RSA Root CA 2022. It is self-signed, as every root is.

## The cause

- **Python's trust list:** The venv runs uv's Python 3.13 with OpenSSL 3.0.15. That OpenSSL reads its trusted roots from `/private/etc/ssl/cert.pem`.
- **The missing root:** That file holds 123 roots. It does not include SSL.com TLS RSA Root CA 2022. The Homebrew CA bundles lack it too.
- **Why the error says "self-signed":** Python reached the top of the chain and found a root it did not trust. OpenSSL reports that as a self-signed certificate in the chain.
- **Where the root exists:** The macOS system keychain has it. The `certifi` package already in the b1-run venv has it too, in version 2026.11.20.

## The fix

- **What changed:** `~/b1-aura.sh` now sets `SSL_CERT_FILE` to the venv's certifi bundle:
  `$RUN/.venv/lib/python3.13/site-packages/certifi/cacert.pem`
- **Safety check:** If that file is missing, the wrapper stops with exit code 2 instead of connecting.
- **What stayed the same:** Certificate checks stay on. The URI scheme stays `neo4j+s://`. No code, dependency or system file changed.
- **How it is installed:** `~/add_aura_sandbox.py --write` writes the wrapper.
- **Result:** `b1-aura.sh count` connected and printed `nodes=0 relationships=0`.

## Rules for later runs

- **No shortcuts:** Never use `neo4j+ssc://`, and never turn off certificate checks, in scored runs.
- **Scope:** `SSL_CERT_FILE` applies to the whole process. Every HTTPS call in a run uses the certifi bundle, not only Neo4j. That covers the AI Gateway, Databricks, Genie and Fabric. Those clients already default to certifi, so this most likely changes nothing for them.
- **Record it:** The freeze file's backend line records the certifi version and the sha256 hash of the bundle. The pilot change-log entry carries the same line, so later batches use the same setting.
- **TLS failures during a run:** If any call fails on a TLS error, stop and report. Do not retry it with `--rerun-infra`.

## Driver follow-up, 2026-11-28

A later benchmark hit two TLS failures during its live deploy step. The fixes are below.

### Aura: the same missing root

- **Error:** `reset_aura.py` failed with `self-signed certificate in certificate chain` on all four routing addresses. The cause is the same as in B1. `/private/etc/ssl/cert.pem` still lacks SSL.com TLS RSA Root CA 2022.
- **Fix:** The user approved declaring `certifi` as a direct dependency. It was already in `uv.lock` at 2026.11.20 through `requests` and `httpx`. `pharma_semantic/neo4j/graph.py` `connect()` trusts the certifi bundle. The B1 wrapper is gone, so the fix lives in code and covers every arm N connection.
- **The B1 rules still hold:** Never use `neo4j+ssc://`, and keep certificate checks on. Record the certifi version and bundle hash. A TLS failure in a scored run is a stop.

### Fabric SQL: the ODBC driver cannot load OpenSSL

- **Error:** `pharma-load verify` failed when it opened Fabric SQL: `[Microsoft]SSL Provider: [OpenSSL library could not be loaded, make sure OpenSSL 1.0, 1.1, or 3.0 is installed]`.
- **Cause:** The `msodbcsql18` driver bundled in `mssql_python_odbc` 18.6.2.2 dlopens only the unversioned `/opt/homebrew/opt/openssl/lib/libssl.dylib` and `libcrypto.dylib`, then the `.1.1` names. A `DYLD_PRINT_APIS=1` trace showed this. Since 2026-10-28, `/opt/homebrew/opt/openssl` points to openssl@4, and the driver rejects OpenSSL 4. openssl@3 3.5.9 is still installed.
- **What did not work:**
  - `DYLD_FALLBACK_LIBRARY_PATH` did not change the lookup.
  - Adding `libssl.3.dylib` and `libcrypto.3.dylib` links did not help, because the driver never asks for those names.
  - `DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib` works as a command prefix. But Claude Code's `dontAsk` mode denies the prefixed command, and macOS strips `DYLD_*` variables through protected binaries such as `/bin/zsh`.
- **Fix:** The user approved a machine change. In `/opt/homebrew/Cellar/openssl@4/4.1.0/lib`, `libssl.dylib` and `libcrypto.dylib` now point to the openssl@3 files in `/opt/homebrew/opt/openssl@3/lib`. Before the change they pointed to `libssl.4.dylib` and `libcrypto.4.dylib`. Installed programs load the versioned `.4` files, so they are not affected.
- **How it was checked:** The check used a fake TDS listener on 127.0.0.1 that asks the client for encryption, so the driver loads OpenSSL with no live call. The error changed from the OpenSSL message to a TCP reset, both directly and through `/bin/zsh`.
- **Risks:**
  - A `brew upgrade`, `brew reinstall` or `brew link --overwrite` of openssl@4 restores the old links. Fabric SQL then fails again with the same OpenSSL message.
  - Building software from source against Homebrew's OpenSSL may mix OpenSSL 4 headers with OpenSSL 3 libraries.
- **Guarding against upgrades:** The user chose a check before each live Fabric step over `brew pin openssl@4`, because a pin does not cover `brew reinstall`. The check covers the reload, the deploy and each arm F run. On macOS it loads `/opt/homebrew/opt/openssl/lib/libssl.dylib`, the path the driver opens, and reads `OpenSSL_version_num()`. It refuses before any connection unless the major version is 3. `src/pharma_infra/core/openssl.py` holds the check. A quick manual check is `readlink /opt/homebrew/Cellar/openssl@4/*/lib/libssl.dylib`, which must name openssl@3.
- **Undo:** In that folder, run `ln -sfn libssl.4.dylib libssl.dylib` and `ln -sfn libcrypto.4.dylib libcrypto.dylib`.
