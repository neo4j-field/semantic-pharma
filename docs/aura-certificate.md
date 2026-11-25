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

- **No shortcuts:** Never use `neo4j+ssc://`, and never turn off certificate checks, in scored runs. This is sem1's rule.
- **Scope:** `SSL_CERT_FILE` applies to the whole process. Every HTTPS call in a run uses the certifi bundle, not only Neo4j. That covers the AI Gateway, Databricks, Genie and Fabric. Those clients already default to certifi, so this most likely changes nothing for them.
- **Record it:** The freeze file's backend line records the certifi version and the sha256 hash of the bundle. The pilot change-log entry carries the same line, so later batches use the same setting.
- **TLS failures during a run:** If any call fails on a TLS error, stop and report. Do not retry it with `--rerun-infra`.
