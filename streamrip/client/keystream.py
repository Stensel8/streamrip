"""The direct backend's keystream: a state and its wrap d-sequence in,
blocks * 16 bytes out.

The PRF itself is the generated `streamrip.client._prf` module; the
read-only tables it works from travel with streamrip, as keystream.bin
next to this file.
"""

from __future__ import annotations

from pathlib import Path

from streamrip.client._prf import prf_call

MEM_SPAN = 0x5A8C74  # everything the PRF touches, state to tables
TABLES_AT = 0x58CC74
STATE_AT, BLOCK_AT, D_AT = 0, 0x2E8, 0x0D
TABLES_FILE = Path(__file__).with_name("keystream.bin")
# The quick helper the installer builds, next to the programs it fetches;
# without it this module is it.
HELPER = Path.home() / ".local" / "share" / "streamrip" / "keystream" / "keystream"


def keystream(state: bytes, dseq: bytes, blocks: int) -> bytes:
    """The keystream of `blocks` blocks, folding `dseq` in as it wraps."""
    if len(state) != 744:
        raise ValueError("the state is 744 bytes")
    mem = bytearray(MEM_SPAN)
    tables = TABLES_FILE.read_bytes()
    mem[TABLES_AT : TABLES_AT + len(tables)] = tables
    mem[:744] = state
    out = bytearray(blocks * 16)
    wrapped = 0
    at = 0
    for _ in range(blocks):
        if prf_call(mem):
            wrapped += 1
            if wrapped - 1 < len(dseq):
                mem[D_AT] = dseq[wrapped - 1]
        out[at : at + 16] = mem[BLOCK_AT : BLOCK_AT + 16]
        at += 16
    return bytes(out)
