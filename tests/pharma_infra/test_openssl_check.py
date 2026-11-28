"""``require_openssl3`` passes off macOS and on OpenSSL 3, and refuses otherwise."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass, field

import pytest

from pharma_infra.core import openssl
from pharma_infra.core.context import InfraError


@dataclass
class FakeVersionNum:
    num: int
    restype: object = None

    def __call__(self) -> int:
        assert self.restype is ctypes.c_ulong, "restype must be set to c_ulong"
        return self.num


@dataclass
class FakeLoader:
    num: int | None
    paths: list[str] = field(default_factory=list)

    def __call__(self, path: str) -> object:
        self.paths.append(path)
        if self.num is None:
            raise OSError("image not found")
        return type("Lib", (), {"OpenSSL_version_num": FakeVersionNum(self.num)})()


@pytest.mark.parametrize(
    ("platform", "num", "refusal"),
    [
        ("linux", 0x40000000, None),
        ("darwin", 0x30500010, None),
        ("darwin", 0x40000000, "found OpenSSL 4"),
        ("darwin", None, "image not found"),
    ],
    ids=["not-macos", "version-3", "version-4", "load-fails"],
)
def test_require_openssl3(
    monkeypatch: pytest.MonkeyPatch, platform: str, num: int | None, refusal: str | None
) -> None:
    loader = FakeLoader(num)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(ctypes, "CDLL", loader)
    if refusal is None:
        openssl.require_openssl3()
        expected = [] if platform != "darwin" else [openssl.LIBSSL]
        assert loader.paths == expected, loader.paths
        return
    with pytest.raises(InfraError) as caught:
        openssl.require_openssl3()
    message = str(caught.value)
    for part in (refusal, "openssl@3", "libcrypto.dylib", "B2 follow-up"):
        assert part in message, message
    assert "docs/aura-certificate.md" in message, message
