//! The client's own block function, transcribed from its machine code.
//!
//! This is the one file in the crate that is not written the way a person
//! would write it, and that is deliberate: it started as a lift of the client's
//! instruction stream (through the Go reference's `block_gen.go`), so the
//! variables are the client's registers and a line is an instruction. Those
//! names stay, because they let a reader put this next to a disassembly and
//! follow along. The scaffolding around them -- a saved-register dance on a
//! fake stack, and 324 one-shot temporaries -- is gone.
//!
//! What it does, in words: one call finishes one 16-byte block over the flat
//! image `keystream` sets up (state at 0, the finished block at `BLOCK_AT`,
//! seven banks of four 1 KiB tables at `TABLES_AT`). A state word is split into
//! four bytes, each byte indexes one table of the current bank, and the four
//! lookups are XORed with a key word to make the next state word; fifty-two
//! such word operations, then the block is written and a few bytes exchanged.
//! Returns true when the call took the wrap exit.
//!
//! The arithmetic wraps like the client's, so overflow checks are off crate
//! wide. `the_step_still_does_what_it_did` pins the arithmetic with a
//! fingerprint taken before the scaffolding was removed.

use crate::keystream::TABLES_AT;

/// One 32-bit table word, widened: the shape every lookup in the block
/// function needs, and the reason those lines read the same.
#[inline]
fn table(image: &[u8], at: u64) -> u64 {
    (get32(image, at) as u64) & 0xffffffff
}

#[inline]
fn get32(image: &[u8], at: u64) -> u32 {
    let a = at as usize;
    u32::from_le_bytes([image[a], image[a + 1], image[a + 2], image[a + 3]])
}

#[inline]
fn get64(image: &[u8], at: u64) -> u64 {
    let a = at as usize;
    let mut w = [0u8; 8];
    w.copy_from_slice(&image[a..a + 8]);
    u64::from_le_bytes(w)
}

#[inline]
fn put16(image: &mut [u8], at: u64, v: u16) {
    let a = at as usize;
    image[a..a + 2].copy_from_slice(&v.to_le_bytes());
}

#[inline]
fn put32(image: &mut [u8], at: u64, v: u32) {
    let a = at as usize;
    image[a..a + 4].copy_from_slice(&v.to_le_bytes());
}

#[inline]
fn put64(image: &mut [u8], at: u64, v: u64) {
    let a = at as usize;
    image[a..a + 8].copy_from_slice(&v.to_le_bytes());
}

/// Go's shift semantics: a shift of 64 or more yields zero, it does not wrap.
#[inline]
fn shr(v: u64, n: u64) -> u64 {
    if n >= 64 || v == 0 { 0 } else { v >> n }
}

pub fn block_step(image: &mut [u8]) -> bool {
    let mut rax: u64;
    let mut rbx: u64;
    let mut rcx: u64;
    let mut rdx: u64;
    let rdi: u64 = 0;
    let mut rbp: u64;
    let mut r8: u64;
    let mut r9: u64;
    let mut r10: u64;
    let mut r11: u64;
    let mut r12: u64;
    let mut r13: u64;
    let mut r14: u64;
    let mut r15: u64;
    let rsi = 0x2E8_u64;
    let rsp = 0x20000_u64;
    let mut zf: bool;
    rax = table(image, rdi + 4);
    rcx = rax & 0xff;
    r8 = TABLES_AT as u64;
    rdx = (shr(rax, 8)) & 0xff;
    r10 = table(image, (r8 + (rdx * 4)) + 5120);
    r10 ^= table(image, (r8 + (rcx * 4)) + 4096);
    rcx = (shr(rax, 14)) & 0x3fc;
    r10 ^= table(image, (rcx + r8) + 6144);
    rax = shr(rax, 24);
    r10 ^= table(image, (r8 + (rax * 4)) + 7168);
    rax = table(image, rdi);
    rcx = rax & 0xff;
    rdx = (shr(rax, 8)) & 0xff;
    rbx = table(image, (r8 + (rdx * 4)) + 1024);
    rbx ^= table(image, r8 + (rcx * 4));
    rcx = (shr(rax, 14)) & 0x3fc;
    rbx ^= table(image, (rcx + r8) + 2048);
    rax = shr(rax, 24);
    rbx ^= table(image, (r8 + (rax * 4)) + 3072);
    rcx = table(image, rdi + 8);
    rdx = rcx & 0xff;
    rax = (shr(rcx, 8)) & 0xff;
    rax = table(image, (r8 + (rax * 4)) + 9216);
    rax ^= table(image, (r8 + (rdx * 4)) + 8192);
    rdx = (shr(rcx, 14)) & 0x3fc;
    rax ^= table(image, (rdx + r8) + 10240);
    rcx = shr(rcx, 24);
    rax ^= table(image, (r8 + (rcx * 4)) + 11264);
    rcx = table(image, rdi + 12);
    r9 = rcx & 0xff;
    rdx = (shr(rcx, 8)) & 0xff;
    rdx = table(image, (r8 + (rdx * 4)) + 13312);
    rdx ^= table(image, (r8 + (r9 * 4)) + 12288);
    r9 = (shr(rcx, 14)) & 0x3fc;
    rdx ^= table(image, (r9 + r8) + 14336);
    rcx = shr(rcx, 24);
    rdx ^= table(image, (r8 + (rcx * 4)) + 15360);
    rax ^= table(image, rdi + 24);
    rcx = (rax & 0xffffffff) & 0xffffffff;
    rcx = shr(rcx, 24);
    r8 = (TABLES_AT + 0x4000) as u64;
    r9 = rax & 0xff;
    r9 = table(image, (r8 + (r9 * 4)) + 9216);
    r9 ^= table(image, (r8 + (rcx * 4)) + 8192);
    rcx = (shr(rax, 8)) & 0xff;
    r9 ^= table(image, (r8 + (rcx * 4)) + 10240);
    rax = (shr(rax, 14)) & 0x3fc;
    r9 ^= table(image, (rax + r8) + 11264);
    rbx ^= table(image, rdi + 20);
    rax = (rbx & 0xffffffff) & 0xffffffff;
    rax = shr(rax, 24);
    rcx = rbx & 0xff;
    r15 = table(image, (r8 + (rcx * 4)) + 1024);
    r15 ^= table(image, r8 + (rax * 4));
    rax = (shr(rbx, 8)) & 0xff;
    r15 ^= table(image, (r8 + (rax * 4)) + 2048);
    rbx = (shr(rbx, 14)) & 0x3fc;
    r15 ^= table(image, (rbx + r8) + 3072);
    rdx ^= table(image, rdi + 28);
    rcx = rdx & 0xff;
    rax = (shr(rdx, 8)) & 0xff;
    rax = table(image, (r8 + (rax * 4)) + 13312);
    rax ^= table(image, (r8 + (rcx * 4)) + 12288);
    rcx = (shr(rdx, 14)) & 0x3fc;
    rax ^= table(image, (rcx + r8) + 14336);
    rdx = shr(rdx, 24);
    rax ^= table(image, (r8 + (rdx * 4)) + 15360);
    rbx = r10;
    rbx ^= table(image, rdi + 16);
    rcx = (rbx & 0xffffffff) & 0xffffffff;
    rcx = shr(rcx, 24);
    rdx = rbx & 0xff;
    rdx = table(image, (r8 + (rdx * 4)) + 5120);
    rdx ^= table(image, (r8 + (rcx * 4)) + 4096);
    rcx = (shr(rbx, 8)) & 0xff;
    rdx ^= table(image, (r8 + (rcx * 4)) + 6144);
    rbx = (shr(rbx, 14)) & 0x3fc;
    rdx ^= table(image, (rbx + r8) + 7168);
    r14 = (rdx & 0xffffffff) & 0xffffffff;
    rbx = r9;
    rbx ^= table(image, rdi + 44);
    rax ^= table(image, rdi + 36);
    r11 = (TABLES_AT + 0x8000) as u64;
    rdx = rbx & 0xff;
    r10 = (rax & 0xffffffff) & 0xffffffff;
    rcx = (shr(rax, 8)) & 0xff;
    r13 = rcx;
    r8 = (rbx & 0xffffffff) & 0xffffffff;
    rbp = (shr(rbx, 8)) & 0xff;
    r9 = rax & 0xff;
    rbx = shr(rbx, 24);
    rax = (shr(rax, 14)) & 0x3fc;
    rcx = table(image, (rax + r11) + 9216);
    rcx ^= table(image, (r11 + (rbx * 4)) + 8192);
    rbx = (r14 & 0xffffffff) & 0xffffffff;
    rbx ^= table(image, rdi + 32);
    rax = (shr(rbx, 8)) & 0xff;
    r14 = (rbx & 0xffffffff) & 0xffffffff;
    rbx = table(image, (r11 + (rdx * 4)) + 5120);
    rbx ^= table(image, (r11 + (rax * 4)) + 4096);
    rdx = (r15 & 0xffffffff) & 0xffffffff;
    rdx ^= table(image, rdi + 40);
    rax = (shr(rdx, 8)) & 0xff;
    rcx ^= table(image, (r11 + (rax * 4)) + 10240);
    r10 = shr(r10, 24);
    rbx ^= table(image, (r11 + (r10 * 4)) + 6144);
    rax = (shr(rdx, 14)) & 0x3fc;
    rbx ^= table(image, (rax + r11) + 7168);
    rbx ^= table(image, rdi + 60);
    rax = rdx & 0xff;
    r10 = (rdx & 0xffffffff) & 0xffffffff;
    rdx = r14 & 0xff;
    rcx ^= table(image, (r11 + (rdx * 4)) + 11264);
    r15 = (r10 & 0xffffffff) & 0xffffffff;
    rcx ^= table(image, rdi + 48);
    r12 = (rbx & 0xffffffff) & 0xffffffff;
    rdx = (shr(rbx, 8)) & 0xff;
    put64(image, rsp - 32, rdx);
    rdx = rbx & 0xff;
    put64(image, rsp - 40, rdx);
    rbx = shr(rbx, 24);
    r10 = (TABLES_AT + 0xc000) as u64;
    rdx = rcx & 0xff;
    rdx = table(image, (r10 + (rdx * 4)) + 5120);
    rdx ^= table(image, (r10 + (rbx * 4)) + 4096);
    rbx = table(image, (r11 + (rax * 4)) + 13312);
    rbx ^= table(image, (r11 + (r13 * 4)) + 12288);
    rax = (r14 & 0xffffffff) & 0xffffffff;
    r13 = (r14 & 0xffffffff) & 0xffffffff;
    r13 = shr(r13, 24);
    rbx ^= table(image, (r11 + (r13 * 4)) + 14336);
    r8 = (shr(r8, 14)) & 0x3fc;
    rbx ^= table(image, (r8 + r11) + 15360);
    rbx ^= table(image, rdi + 56);
    r15 = shr(r15, 24);
    rax = (shr(rax, 14)) & 0x3fc;
    rax = table(image, (rax + r11) + 1024);
    rax ^= table(image, r11 + (r15 * 4));
    rax ^= table(image, (r11 + (rbp * 4)) + 2048);
    rax ^= table(image, (r11 + (r9 * 4)) + 3072);
    rax ^= table(image, rdi + 52);
    r8 = (rax & 0xffffffff) & 0xffffffff;
    rbp = (shr(rbx, 8)) & 0xff;
    rdx ^= table(image, (r10 + (rbp * 4)) + 6144);
    rbp = (shr(rax, 8)) & 0xff;
    put64(image, rsp - 8, rbp);
    r9 = rax & 0xff;
    put64(image, rsp - 56, r9);
    rax = shr(rax, 24);
    rdx ^= table(image, (r10 + (rax * 4)) + 7168);
    r9 = (rcx & 0xffffffff) & 0xffffffff;
    r9 = shr(r9, 24);
    rax = rbx & 0xff;
    rax = table(image, (r10 + (rax * 4)) + 9216);
    rax ^= table(image, (r10 + (r9 * 4)) + 8192);
    r8 = (shr(r8, 14)) & 0x3fc;
    rax ^= table(image, (r8 + r10) + 10240);
    r12 = (shr(r12, 14)) & 0x3fc;
    rax ^= table(image, (r12 + r10) + 11264);
    rax ^= table(image, rdi + 64);
    rdx ^= table(image, rdi + 76);
    r8 = rdx & 0xff;
    put64(image, rsp - 24, r8);
    r12 = (rdx & 0xffffffff) & 0xffffffff;
    rbp = (shr(rdx, 8)) & 0xff;
    r13 = rbp;
    rdx = (shr(rdx, 14)) & 0x3fc;
    r8 = rax & 0xff;
    put64(image, rsp - 16, r8);
    r8 = (rax & 0xffffffff) & 0xffffffff;
    rbp = (shr(rax, 8)) & 0xff;
    put64(image, rsp - 48, rbp);
    rax = shr(rax, 24);
    r9 = (TABLES_AT + 0x10000) as u64;
    rax = table(image, (r9 + (rax * 4)) + 5120);
    rax ^= table(image, (rdx + r9) + 4096);
    r14 = (rcx & 0xffffffff) & 0xffffffff;
    rcx = (shr(rcx, 8)) & 0xff;
    r15 = (rbx & 0xffffffff) & 0xffffffff;
    r15 = shr(r15, 24);
    rdx = get64(image, rsp - 8);
    rdx = table(image, (r10 + (rdx * 4)) + 13312);
    rdx ^= table(image, (r10 + (r15 * 4)) + 12288);
    r15 = get64(image, rsp - 32);
    rdx ^= table(image, (r10 + (r15 * 4)) + 14336);
    r14 = (shr(r14, 14)) & 0x3fc;
    rdx ^= table(image, (r14 + r10) + 15360);
    r14 = (rbx & 0xffffffff) & 0xffffffff;
    rbx = get64(image, rsp - 40);
    rbx = table(image, (r10 + (rbx * 4)) + 1024);
    r15 = get64(image, rsp - 56);
    rbx ^= table(image, r10 + (r15 * 4));
    rbx ^= table(image, (r10 + (rcx * 4)) + 2048);
    rdx ^= table(image, rdi + 68);
    r14 = (shr(r14, 14)) & 0x3fc;
    rbx ^= table(image, (r14 + r10) + 3072);
    rbx ^= table(image, rdi + 72);
    r8 = (shr(r8, 14)) & 0x3fc;
    rcx = rdx & 0xff;
    rcx = table(image, (r9 + (rcx * 4)) + 9216);
    rcx ^= table(image, (r8 + r9) + 8192);
    r8 = rbx & 0xff;
    rcx ^= table(image, (r9 + (r8 * 4)) + 10240);
    r8 = (shr(rbx, 14)) & 0x3fc;
    rcx ^= table(image, (r9 + (r13 * 4)) + 11264);
    r12 = shr(r12, 24);
    rbp = (shr(rdx, 8)) & 0xff;
    rax ^= table(image, (r9 + (rbp * 4)) + 6144);
    rbp = (shr(rbx, 8)) & 0xff;
    rax ^= table(image, (r9 + (rbp * 4)) + 7168);
    r15 = table(image, (r9 + (r12 * 4)) + 1024);
    r15 ^= table(image, r8 + r9);
    r8 = get64(image, rsp - 16);
    r15 ^= table(image, (r9 + (r8 * 4)) + 2048);
    r8 = (shr(rdx, 14)) & 0x3fc;
    r15 ^= table(image, (r8 + r9) + 3072);
    r15 ^= table(image, rdi + 92);
    r12 = (rdx & 0xffffffff) & 0xffffffff;
    rax ^= table(image, rdi + 80);
    rdx = rax & 0xff;
    put64(image, rsp - 56, rdx);
    rdx = (shr(rax, 8)) & 0xff;
    put64(image, rsp - 32, rdx);
    r13 = (rax & 0xffffffff) & 0xffffffff;
    rax = (shr(rax, 14)) & 0x3fc;
    rdx = table(image, (rax + r11) + 1024);
    rax = (r15 & 0xffffffff) & 0xffffffff;
    rax = (shr(rax, 8)) & 0xff;
    rdx ^= table(image, r11 + (rax * 4));
    rcx ^= table(image, rdi + 88);
    r14 = (rcx & 0xffffffff) & 0xffffffff;
    rbp = rcx & 0xff;
    rax = (shr(rcx, 8)) & 0xff;
    rcx = shr(rcx, 24);
    rdx ^= table(image, (r11 + (rcx * 4)) + 2048);
    rcx = (rbx & 0xffffffff) & 0xffffffff;
    r12 = shr(r12, 24);
    rcx = shr(rcx, 24);
    rcx = table(image, (r9 + (rcx * 4)) + 13312);
    rcx ^= table(image, (r9 + (r12 * 4)) + 12288);
    r8 = get64(image, rsp - 24);
    rcx ^= table(image, (r9 + (r8 * 4)) + 14336);
    r8 = get64(image, rsp - 48);
    rcx ^= table(image, (r9 + (r8 * 4)) + 15360);
    rcx ^= table(image, rdi + 84);
    r8 = rcx & 0xff;
    rbx = (shr(rcx, 8)) & 0xff;
    put64(image, rsp - 40, rbx);
    r12 = (rcx & 0xffffffff) & 0xffffffff;
    rcx = (shr(rcx, 14)) & 0x3fc;
    rdx ^= table(image, (rcx + r11) + 3072);
    rbx = table(image, (r11 + (r8 * 4)) + 9216);
    rbx ^= table(image, (r11 + (rax * 4)) + 8192);
    rax = (r15 & 0xffffffff) & 0xffffffff;
    rax = shr(rax, 24);
    rbx ^= table(image, (r11 + (rax * 4)) + 10240);
    rax = get64(image, rsp - 56);
    rbx ^= table(image, (r11 + (rax * 4)) + 11264);
    rbx ^= table(image, rdi + 108);
    rax = (r15 & 0xffffffff) & 0xffffffff;
    r12 = shr(r12, 24);
    rax = (shr(rax, 14)) & 0x3fc;
    rax = table(image, (rax + r11) + 13312);
    rax ^= table(image, (r11 + (r12 * 4)) + 12288);
    r13 = shr(r13, 24);
    rax ^= table(image, (r11 + (r13 * 4)) + 14336);
    rax ^= table(image, (r11 + (rbp * 4)) + 15360);
    rax ^= table(image, rdi + 96);
    rcx = rbx & 0xff;
    put64(image, rsp - 48, rcx);
    r8 = (rbx & 0xffffffff) & 0xffffffff;
    rbp = (shr(rbx, 8)) & 0xff;
    rbx = shr(rbx, 24);
    rcx = rax & 0xff;
    rcx = table(image, (r10 + (rcx * 4)) + 9216);
    rcx ^= table(image, (r10 + (rbx * 4)) + 8192);
    rdx ^= table(image, rdi + 104);
    r13 = (rdx & 0xffffffff) & 0xffffffff;
    r12 = rdx & 0xff;
    rbx = (shr(rdx, 8)) & 0xff;
    put64(image, rsp - 24, rbx);
    rdx = (shr(rdx, 14)) & 0x3fc;
    rcx ^= table(image, (rdx + r10) + 10240);
    rbx = r15 & 0xff;
    r14 = (shr(r14, 14)) & 0x3fc;
    rdx = table(image, (r14 + r11) + 5120);
    r14 = get64(image, rsp - 32);
    rdx ^= table(image, (r11 + (r14 * 4)) + 4096);
    r14 = get64(image, rsp - 40);
    rdx ^= table(image, (r11 + (r14 * 4)) + 6144);
    rdx ^= table(image, (r11 + (rbx * 4)) + 7168);
    rdx ^= table(image, rdi + 100);
    r14 = (rdx & 0xffffffff) & 0xffffffff;
    rbx = (shr(rdx, 8)) & 0xff;
    put64(image, rsp - 32, rbx);
    r15 = rdx & 0xff;
    rdx = (shr(rdx, 14)) & 0x3fc;
    rcx ^= table(image, (rdx + r10) + 11264);
    r14 = shr(r14, 24);
    rdx = get64(image, rsp - 48);
    rbx = table(image, (r10 + (rdx * 4)) + 5120);
    rbx ^= table(image, (r10 + (r14 * 4)) + 4096);
    rdx = (shr(rax, 8)) & 0xff;
    rbx ^= table(image, (r10 + (rdx * 4)) + 6144);
    r13 = shr(r13, 24);
    rbx ^= table(image, (r10 + (r13 * 4)) + 7168);
    r14 = (rax & 0xffffffff) & 0xffffffff;
    rbx ^= table(image, rdi + 124);
    rdx = table(image, (r10 + (r15 * 4)) + 1024);
    rdx ^= table(image, r10 + (r12 * 4));
    rdx ^= table(image, (r10 + (rbp * 4)) + 2048);
    r14 = (shr(r14, 14)) & 0x3fc;
    rdx ^= table(image, (r14 + r10) + 3072);
    rdx ^= table(image, rdi + 116);
    rbp = (shr(rdx, 8)) & 0xff;
    put64(image, rsp - 40, rbp);
    r14 = rdx & 0xff;
    put64(image, rsp - 48, r14);
    r15 = (rdx & 0xffffffff) & 0xffffffff;
    rdx = (shr(rdx, 14)) & 0x3fc;
    r13 = (rbx & 0xffffffff) & 0xffffffff;
    r14 = rbx & 0xff;
    put64(image, rsp - 56, r14);
    rbp = (shr(rbx, 8)) & 0xff;
    r12 = rbp;
    rbx = shr(rbx, 24);
    rbx = table(image, (r9 + (rbx * 4)) + 1024);
    rbx ^= table(image, rdx + r9);
    rax = shr(rax, 24);
    rdx = get64(image, rsp - 24);
    rdx = table(image, (r10 + (rdx * 4)) + 13312);
    rdx ^= table(image, (r10 + (rax * 4)) + 12288);
    rax = get64(image, rsp - 32);
    rdx ^= table(image, (r10 + (rax * 4)) + 14336);
    r8 = (shr(r8, 14)) & 0x3fc;
    rdx ^= table(image, (r8 + r10) + 15360);
    rdx ^= table(image, rdi + 120);
    rcx ^= table(image, rdi + 112);
    rax = rcx & 0xff;
    rbx ^= table(image, (r9 + (rax * 4)) + 2048);
    rbp = (shr(rdx, 8)) & 0xff;
    r8 = rdx & 0xff;
    r14 = (rdx & 0xffffffff) & 0xffffffff;
    rdx = (shr(rdx, 14)) & 0x3fc;
    rbx ^= table(image, (rdx + r9) + 3072);
    r13 = (shr(r13, 14)) & 0x3fc;
    rax = (rcx & 0xffffffff) & 0xffffffff;
    rax = shr(rax, 24);
    rax = table(image, (r9 + (rax * 4)) + 5120);
    rax ^= table(image, (r13 + r9) + 4096);
    rax ^= table(image, (r9 + (rbp * 4)) + 6144);
    rdx = get64(image, rsp - 40);
    rax ^= table(image, (r9 + (rdx * 4)) + 7168);
    rax ^= table(image, rdi + 136);
    r13 = (shr(rcx, 14)) & 0x3fc;
    rdx = table(image, (r9 + (r8 * 4)) + 9216);
    rdx ^= table(image, (r13 + r9) + 8192);
    r8 = get64(image, rsp - 48);
    rdx ^= table(image, (r9 + (r8 * 4)) + 10240);
    rdx ^= table(image, (r9 + (r12 * 4)) + 11264);
    rdx ^= table(image, rdi + 140);
    rbp = (shr(rcx, 8)) & 0xff;
    r14 = shr(r14, 24);
    r15 = shr(r15, 24);
    rcx = table(image, (r9 + (r15 * 4)) + 13312);
    rcx ^= table(image, (r9 + (r14 * 4)) + 12288);
    r8 = get64(image, rsp - 56);
    rcx ^= table(image, (r9 + (r8 * 4)) + 14336);
    rcx ^= table(image, (r9 + (rbp * 4)) + 15360);
    rcx ^= table(image, rdi + 128);
    r8 = rcx & 0xff;
    r14 = (rcx & 0xffffffff) & 0xffffffff;
    rbp = (shr(rcx, 8)) & 0xff;
    r15 = (rcx & 0xffffffff) & 0xffffffff;
    rbx ^= table(image, rdi + 132);
    rcx = (shr(rdx, 8)) & 0xff;
    r9 = table(image, (r11 + (r8 * 4)) + 9216);
    r9 ^= table(image, (r11 + (rcx * 4)) + 8192);
    rcx = (shr(rbx, 8)) & 0xff;
    r8 = (shr(rax, 14)) & 0x3fc;
    r8 = table(image, (r8 + r11) + 1024);
    r8 ^= table(image, r11 + (rcx * 4));
    r13 = (r8 & 0xffffffff) & 0xffffffff;
    r8 = rax & 0xff;
    rcx = (shr(rax, 8)) & 0xff;
    r12 = (rax & 0xffffffff) & 0xffffffff;
    r15 = shr(r15, 24);
    rax = (shr(rbx, 14)) & 0x3fc;
    rax = table(image, (rax + r11) + 13312);
    rax ^= table(image, (r11 + (r15 * 4)) + 12288);
    r12 = shr(r12, 24);
    rax ^= table(image, (r11 + (r12 * 4)) + 14336);
    r15 = rdx & 0xff;
    rax ^= table(image, (r11 + (r15 * 4)) + 15360);
    rax ^= table(image, rdi + 148);
    r15 = (rbx & 0xffffffff) & 0xffffffff;
    r15 = shr(r15, 24);
    r9 ^= table(image, (r11 + (r15 * 4)) + 10240);
    r9 ^= table(image, (r11 + (r8 * 4)) + 11264);
    r9 ^= table(image, rdi + 144);
    r8 = (rdx & 0xffffffff) & 0xffffffff;
    r8 = shr(r8, 24);
    r13 ^= table(image, (r11 + (r8 * 4)) + 2048);
    r14 = (shr(r14, 14)) & 0x3fc;
    r13 ^= table(image, (r14 + r11) + 3072);
    r8 = rbx & 0xff;
    r13 ^= table(image, rdi + 156);
    rdx = (shr(rdx, 14)) & 0x3fc;
    rdx = table(image, (rdx + r11) + 5120);
    rdx ^= table(image, (r11 + (rcx * 4)) + 4096);
    rdx ^= table(image, (r11 + (rbp * 4)) + 6144);
    rdx ^= table(image, (r11 + (r8 * 4)) + 7168);
    rdx ^= table(image, rdi + 152);
    rcx = r13 & 0xff;
    r8 = rdx & 0xff;
    r8 = table(image, (r10 + (r8 * 4)) + 1024);
    r8 ^= table(image, r10 + (rcx * 4));
    rcx = (r9 & 0xffffffff) & 0xffffffff;
    rcx = (shr(rcx, 8)) & 0xff;
    r8 ^= table(image, (r10 + (rcx * 4)) + 2048);
    rbp = (r8 & 0xffffffff) & 0xffffffff;
    r8 = (rax & 0xffffffff) & 0xffffffff;
    rcx = (shr(rax, 8)) & 0xff;
    r12 = rcx;
    r11 = rax & 0xff;
    rax = (shr(rax, 14)) & 0x3fc;
    rbp ^= table(image, (rax + r10) + 3072);
    r8 = shr(r8, 24);
    rcx = (r13 & 0xffffffff) & 0xffffffff;
    rax = (shr(rcx, 8)) & 0xff;
    rbx = table(image, (r10 + (rax * 4)) + 13312);
    rbx ^= table(image, (r10 + (r8 * 4)) + 12288);
    rax = (shr(rdx, 8)) & 0xff;
    rbx ^= table(image, (r10 + (rax * 4)) + 14336);
    rax = (shr(r9, 14)) & 0x3fc;
    rbx ^= table(image, (rax + r10) + 15360);
    r8 = (r9 & 0xffffffff) & 0xffffffff;
    rbx ^= table(image, rdi + 160);
    r8 = shr(r8, 24);
    rax = table(image, (r10 + (r11 * 4)) + 9216);
    rax ^= table(image, (r10 + (r8 * 4)) + 8192);
    r8 = (shr(r13, 14)) & 0x3fc;
    rax ^= table(image, (r8 + r10) + 10240);
    r14 = r9 & 0xff;
    r8 = (shr(rdx, 14)) & 0x3fc;
    rax ^= table(image, (r8 + r10) + 11264);
    rax ^= table(image, rdi + 168);
    r15 = (rdx & 0xffffffff) & 0xffffffff;
    rcx = (shr(rax, 8)) & 0xff;
    put64(image, rsp - 56, rcx);
    rdx = rax & 0xff;
    put64(image, rsp - 24, rdx);
    rdx = (rax & 0xffffffff) & 0xffffffff;
    put64(image, rsp - 32, rdx);
    rax = (shr(rax, 14)) & 0x3fc;
    rdx = rbx & 0xff;
    r9 = (TABLES_AT + 0x10000) as u64;
    rdx = table(image, (r9 + (rdx * 4)) + 9216);
    rdx ^= table(image, (rax + r9) + 8192);
    r15 = shr(r15, 24);
    rax = table(image, (r10 + (r14 * 4)) + 5120);
    rax ^= table(image, (r10 + (r15 * 4)) + 4096);
    rax ^= table(image, (r10 + (r12 * 4)) + 6144);
    r14 = (r13 & 0xffffffff) & 0xffffffff;
    r14 = shr(r14, 24);
    rax ^= table(image, (r10 + (r14 * 4)) + 7168);
    rcx = (rbp & 0xffffffff) & 0xffffffff;
    rcx ^= table(image, rdi + 172);
    r11 = (rbx & 0xffffffff) & 0xffffffff;
    rbp = (shr(rbx, 8)) & 0xff;
    put64(image, rsp - 40, rbp);
    r13 = (rbx & 0xffffffff) & 0xffffffff;
    r15 = (rcx & 0xffffffff) & 0xffffffff;
    rbx = (shr(rcx, 8)) & 0xff;
    put64(image, rsp - 48, rbx);
    r10 = rcx & 0xff;
    rbx = (rcx & 0xffffffff) & 0xffffffff;
    rax ^= table(image, rdi + 164);
    r13 = shr(r13, 24);
    rbx = shr(rbx, 24);
    r8 = rax & 0xff;
    r14 = (rax & 0xffffffff) & 0xffffffff;
    rbp = (shr(rax, 8)) & 0xff;
    r12 = (rax & 0xffffffff) & 0xffffffff;
    rbx = table(image, (r9 + (rbx * 4)) + 13312);
    rbx ^= table(image, (r9 + (r13 * 4)) + 12288);
    rbx ^= table(image, (r9 + (r8 * 4)) + 14336);
    rcx = get64(image, rsp - 56);
    rbx ^= table(image, (r9 + (rcx * 4)) + 15360);
    rbx ^= table(image, rdi + 184);
    rdx ^= table(image, (r9 + (r10 * 4)) + 10240);
    rdx ^= table(image, (r9 + (rbp * 4)) + 11264);
    rdx ^= table(image, rdi + 180);
    r10 = (TABLES_AT + 0x14000) as u64;
    rax = (shr(rdx, 8)) & 0xff;
    rcx = rbx & 0xff;
    r13 = table(image, (r10 + (rcx * 4)) + 9216);
    r13 ^= table(image, (r10 + (rax * 4)) + 8192);
    r15 = (shr(r15, 14)) & 0x3fc;
    r12 = shr(r12, 24);
    rax = table(image, (r9 + (r12 * 4)) + 1024);
    rax ^= table(image, r15 + r9);
    rcx = get64(image, rsp - 24);
    rax ^= table(image, (r9 + (rcx * 4)) + 2048);
    r11 = (shr(r11, 14)) & 0x3fc;
    rax ^= table(image, (r11 + r9) + 3072);
    rax ^= table(image, rdi + 188);
    r15 = (rax & 0xffffffff) & 0xffffffff;
    r12 = rax & 0xff;
    rbp = (shr(rax, 8)) & 0xff;
    rax = shr(rax, 24);
    r13 ^= table(image, (r10 + (rax * 4)) + 10240);
    r14 = (shr(r14, 14)) & 0x3fc;
    rax = get64(image, rsp - 32);
    rax = shr(rax, 24);
    rcx = table(image, (r9 + (rax * 4)) + 5120);
    rcx ^= table(image, (r14 + r9) + 4096);
    rax = get64(image, rsp - 40);
    rcx ^= table(image, (r9 + (rax * 4)) + 6144);
    rax = get64(image, rsp - 48);
    rcx ^= table(image, (r9 + (rax * 4)) + 7168);
    rcx ^= table(image, rdi + 176);
    rax = (shr(rcx, 14)) & 0x3fc;
    rax = table(image, (rax + r10) + 1024);
    rax ^= table(image, r10 + (rbp * 4));
    r8 = (rdx & 0xffffffff) & 0xffffffff;
    r8 = shr(r8, 24);
    rax ^= table(image, (r10 + (r8 * 4)) + 2048);
    r8 = (shr(rbx, 14)) & 0x3fc;
    rax ^= table(image, (r8 + r10) + 3072);
    rax ^= table(image, rdi + 204);
    r11 = (rax & 0xffffffff) & 0xffffffff;
    r11 = shr(r11, 24);
    r9 = (TABLES_AT + 0x18000) as u64;
    r8 = rax & 0xff;
    r8 = table(image, (r9 + (r8 * 4)) + 1024);
    r8 ^= table(image, r9 + (r11 * 4));
    rbp = (shr(rax, 8)) & 0xff;
    r8 ^= table(image, (r9 + (rbp * 4)) + 2048);
    rax = (shr(rax, 14)) & 0x3fc;
    r8 ^= table(image, (rax + r9) + 3072);
    r11 = rdx & 0xff;
    rax = (rdx & 0xffffffff) & 0xffffffff;
    rdx = (shr(rcx, 8)) & 0xff;
    rax = (shr(rax, 14)) & 0x3fc;
    rax = table(image, (rax + r10) + 5120);
    rax ^= table(image, (r10 + (rdx * 4)) + 4096);
    rdx = (shr(rbx, 8)) & 0xff;
    rax ^= table(image, (r10 + (rdx * 4)) + 6144);
    rax ^= table(image, (r10 + (r12 * 4)) + 7168);
    rax ^= table(image, rdi + 196);
    r14 = (rax & 0xffffffff) & 0xffffffff;
    r14 = shr(r14, 24);
    rdx = rax & 0xff;
    rdx = table(image, (r9 + (rdx * 4)) + 5120);
    rdx ^= table(image, (r9 + (r14 * 4)) + 4096);
    r14 = (rbx & 0xffffffff) & 0xffffffff;
    rbx = (shr(rax, 8)) & 0xff;
    rdx ^= table(image, (r9 + (rbx * 4)) + 6144);
    rax = (shr(rax, 14)) & 0x3fc;
    rdx ^= table(image, (rax + r9) + 7168);
    r14 = shr(r14, 24);
    r15 = (shr(r15, 14)) & 0x3fc;
    rbx = table(image, (r15 + r10) + 13312);
    rbx ^= table(image, (r10 + (r14 * 4)) + 12288);
    rax = (rcx & 0xffffffff) & 0xffffffff;
    rax = shr(rax, 24);
    rbx ^= table(image, (r10 + (rax * 4)) + 14336);
    rbx ^= table(image, (r10 + (r11 * 4)) + 15360);
    rbx ^= table(image, rdi + 200);
    r11 = (rbx & 0xffffffff) & 0xffffffff;
    r11 = shr(r11, 24);
    rax = rbx & 0xff;
    rax = table(image, (r9 + (rax * 4)) + 13312);
    rax ^= table(image, (r9 + (r11 * 4)) + 12288);
    rcx &= 0xff;
    rbp = (shr(rbx, 8)) & 0xff;
    rax ^= table(image, (r9 + (rbp * 4)) + 14336);
    rbx = (shr(rbx, 14)) & 0x3fc;
    rax ^= table(image, (rbx + r9) + 15360);
    rbx = (r13 & 0xffffffff) & 0xffffffff;
    rbx ^= table(image, (r10 + (rcx * 4)) + 11264);
    rbx ^= table(image, rdi + 192);
    rcx = (shr(rbx, 8)) & 0xff;
    r10 = (shr(rbx, 14)) & 0x3fc;
    r10 = table(image, (r10 + r9) + 9216);
    r10 ^= table(image, (r9 + (rcx * 4)) + 8192);
    rcx = (rbx & 0xffffffff) & 0xffffffff;
    r8 ^= table(image, rdi + 208);
    r11 = rbx & 0xff;
    rdx ^= table(image, rdi + 212);
    rcx = shr(rcx, 24);
    r10 ^= table(image, (r9 + (rcx * 4)) + 10240);
    r10 ^= table(image, (r9 + (r11 * 4)) + 11264);
    r10 ^= table(image, rdi + 216);
    rax ^= table(image, rdi + 220);
    put32(image, rsi, (r8 & 0xffffffff) as u32);
    put32(image, rsi + 4, (rdx & 0xffffffff) as u32);
    put32(image, rsi + 8, (r10 & 0xffffffff) as u32);
    put32(image, rsi + 12, (rax & 0xffffffff) as u32);
    rax = table(image, rdi + 736);
    rcx = rax - 1;
    put16(image, rdi + 736, (rcx & 0xffff) as u16);
    rcx = image[(rdi + 15) as usize] as u64;
    rcx = image[((rdi + rcx) + 224) as usize] as u64;
    image[(rdi + 15) as usize] = (rcx & 0xff) as u8;
    zf = (rax & 0xff) == 0;
    if zf {
        rcx = image[(rdi + 14) as usize] as u64;
        rcx = image[((rdi + rcx) + 480) as usize] as u64;
        image[(rdi + 14) as usize] = (rcx & 0xff) as u8;
        zf = (rax & 0xffff) == 0;
        if zf {
            return true;
        }
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::keystream::{BLOCK_AT, MEM_SPAN};

    /// State and block, stepped: the fingerprint was taken from the
    /// transcription before it was cleaned up, so it pins the arithmetic
    /// rather than the shape of the code around it.
    fn digest() -> String {
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        for seed in 0u8..8 {
            let mut image = vec![0u8; MEM_SPAN];
            for (i, b) in image.iter_mut().enumerate() {
                *b = (i as u8)
                    .wrapping_mul(31)
                    .wrapping_add(seed.wrapping_mul(97))
                    ^ (i >> 8) as u8;
            }
            for _ in 0..16 {
                block_step(&mut image);
                for b in &image[..BLOCK_AT + 16] {
                    h ^= *b as u64;
                    h = h.wrapping_mul(0x100_0000_01b3);
                }
            }
        }
        format!("{h:016x}")
    }

    /// The step still does exactly what it did when it was transcribed.
    #[test]
    fn the_step_still_does_what_it_did() {
        assert_eq!(digest(), "f4d0062b8c4e5a0b");
    }
}
