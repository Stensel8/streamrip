//! The interpreter that runs the state program.
//!
//! A port of the Go reference's `VM`: a lifted x86 subset over a flat image. It
//! is not a general emulator — only what the shipped program uses, with exactly
//! the client's widths: 1/2/4/8-byte operands, high-byte registers, 16-byte
//! moves, and the flags the program tests.
//!
//! The image is one flat buffer (`Layout::fsize` bytes) with the key material at
//! `keyb`, the arena at `arena`, the argument buffer at `buf`, the status block
//! at `status`, the TLS block at `tls` and the stack top at `stack_top`.

use crate::Error;
use crate::state::{Body, KIND_I, KIND_R, KIND_T, Layout, Op, Operand, Program};

pub const ARITH: [&str; 7] = ["add", "sub", "and", "or", "xor", "cmp", "test"];
pub const SHIFTS: [&str; 3] = ["shl", "shr", "rol"];

/// The register file, in the client's order.
pub const R_AX: usize = 0;
pub const R_DX: usize = 3;
pub const R_SI: usize = 4;
pub const R_DI: usize = 5;
pub const R_SP: usize = 7;
pub const R_XMM0: usize = 16;

pub struct Vm<'a> {
    prog: &'a Program,
    pub mem: Vec<u8>,
    pub r: [u64; 20],
    pub x: [[u64; 2]; 4],
    pub zf: bool,
    pub cf: bool,
    pub sf: bool,
    pub t: u64,
    /// The rip (module offset) of the instruction running now. Diagnostics.
    pub rip: u32,
}

fn mask_of(size: u8) -> u64 {
    if size >= 8 {
        u64::MAX
    } else {
        (1u64 << (8 * size)) - 1
    }
}

impl<'a> Vm<'a> {
    pub fn new(prog: &'a Program) -> Self {
        Vm {
            prog,
            mem: vec![0u8; prog.layout.fsize],
            r: [0; 20],
            x: [[0; 2]; 4],
            zf: false,
            cf: false,
            sf: false,
            t: 0,
            rip: 0,
        }
    }

    /// Prepares the flat image for one run: tables in, the key material at
    /// `keyb` with eight zero bytes past it, and `fs:[0]` pointing at itself.
    pub fn reset(&mut self, key24: &[u8]) {
        let l: Layout = self.prog.layout;
        for b in self.mem.iter_mut() {
            *b = 0;
        }
        for (k, at) in self.prog.img_lo.iter().enumerate() {
            let at = *at as usize;
            let d = &self.prog.img_data[k];
            self.mem[at..at + d.len()].copy_from_slice(d);
        }
        let keyb = l.keyb as usize;
        self.mem[keyb..keyb + key24.len()].copy_from_slice(key24);
        for b in self.mem[keyb + 24..keyb + 32].iter_mut() {
            *b = 0;
        }
        let tls = l.tls as usize;
        self.mem[tls..tls + 8].copy_from_slice(&l.tls.to_le_bytes());
        self.r = [0; 20];
        self.x = [[0; 2]; 4];
        self.zf = false;
        self.cf = false;
        self.sf = false;
        self.t = 0;
        self.r[R_SP] = l.stack_top - 8;
        self.r[R_DI] = l.buf;
        self.r[R_SI] = l.keyb;
        self.r[R_DX] = l.status;
    }

    fn rd(&self, addr: u64, n: u8) -> u64 {
        let mut v = 0u64;
        for i in 0..n.min(8) as usize {
            let at = addr as usize + i;
            let Some(&b) = self.mem.get(at) else {
                panic!(
                    "read outside the image: {addr:#x} (n={n}, rip=module+{:#x})",
                    self.rip
                );
            };
            v |= (b as u64) << (8 * i);
        }
        v
    }

    fn wr(&mut self, addr: u64, val: u64, n: u8) {
        for i in 0..n.min(8) as usize {
            let at = addr as usize + i;
            if at >= self.mem.len() {
                panic!(
                    "write outside the image: {addr:#x} (n={n}, rip=module+{:#x})",
                    self.rip
                );
            }
            self.mem[at] = (val >> (8 * i)) as u8;
        }
    }

    fn rd16(&self, addr: u64) -> (u64, u64) {
        (self.rd(addr, 8), self.rd(addr + 8, 8))
    }

    fn wr16(&mut self, addr: u64, lo: u64, hi: u64) {
        self.wr(addr, lo, 8);
        self.wr(addr + 8, hi, 8);
    }

    fn mov16(&mut self, dst: &Operand, src: &Operand) {
        let (lo, hi) = if src.kind == KIND_R {
            let v = self.x[src.reg as usize - R_XMM0];
            (v[0], v[1])
        } else {
            let e = self.ea(src);
            self.rd16(e)
        };
        if dst.kind == KIND_R {
            self.x[dst.reg as usize - R_XMM0] = [lo, hi];
        } else {
            let e = self.ea(dst);
            self.wr16(e, lo, hi);
        }
    }

    fn ea(&self, op: &Operand) -> u64 {
        if op.seg != 0 {
            return self.prog.layout.tls.wrapping_add(op.disp as u64);
        }
        let mut v = op.disp as u64;
        if op.base >= 0 {
            v = v.wrapping_add(self.r[op.base as usize]);
        }
        if op.index >= 0 {
            v = v.wrapping_add(self.r[op.index as usize].wrapping_mul(op.scale as u64));
        }
        v
    }

    fn val(&self, op: &Operand) -> u64 {
        match op.kind {
            KIND_R => {
                let v = self.r[op.reg as usize];
                match op.size {
                    8 | 16 => v,
                    4 => v & 0xffff_ffff,
                    1 => {
                        if op.hi {
                            (v >> 8) & 0xff
                        } else {
                            v & 0xff
                        }
                    }
                    _ => v & 0xffff,
                }
            }
            KIND_I => op.imm,
            KIND_T => self.t,
            k if k == crate::state::KIND_EA => self.ea(op),
            _ => self.rd(self.ea(op), op.size),
        }
    }

    fn set(&mut self, op: &Operand, val: u64) {
        if op.kind != KIND_R {
            let e = self.ea(op);
            self.wr(e, val, op.size);
            return;
        }
        let r = op.reg as usize;
        match op.size {
            16 | 8 => self.r[r] = val,
            4 => self.r[r] = val & 0xffff_ffff,
            2 => self.r[r] = (self.r[r] & 0xFFFF_FFFF_FFFF_0000) | (val & 0xffff),
            1 => {
                if op.hi {
                    self.r[r] = (self.r[r] & 0xFFFF_FFFF_FFFF_00FF) | ((val & 0xff) << 8);
                } else {
                    self.r[r] = (self.r[r] & 0xFFFF_FFFF_FFFF_FF00) | (val & 0xff);
                }
            }
            _ => {}
        }
    }

    fn cond(&self, c: u8) -> bool {
        match c {
            0 => self.zf,
            1 => !self.zf,
            2 => self.cf,
            3 => !self.cf,
            4 => self.sf,
            5 => !self.sf,
            6 => !self.cf && !self.zf,
            _ => self.cf || self.zf,
        }
    }

    fn stub(&mut self, which: u8) {
        let l = self.prog.layout;
        match which {
            0 => {
                let n = self.r[R_DX];
                if n != 0 {
                    let (dst, src) = (self.r[R_DI] as usize, self.r[R_SI] as usize);
                    let n = n as usize;
                    if dst + n > self.mem.len() || src + n > self.mem.len() {
                        panic!("memcpy outside the flat buffer");
                    }
                    // This is the fourth write path, besides wr, the memset op
                    // and the arena zeroing; the prologue and the epilogue move the
                    // context in and out of the arena with it.
                    self.mem.copy_within(src..src + n, dst);
                }
                self.r[R_AX] = self.r[R_DI];
            }
            1 => {
                let n = self.r[R_DX];
                if n != 0 {
                    let dst = self.r[R_DI] as usize;
                    let n = n as usize;
                    if dst + n > self.mem.len() {
                        panic!("memset outside the flat buffer");
                    }
                    let b = self.r[R_SI] as u8;
                    self.mem[dst..dst + n].fill(b);
                }
                self.r[R_AX] = self.r[R_DI];
            }
            2 => {
                let a = l.arena as usize;
                let n = 0x10800usize.min(self.mem.len() - a);
                self.mem[a..a + n].fill(0);
                self.r[R_AX] = l.arena;
            }
            _ => self.r[R_AX] = 0,
        }
    }

    /// Runs one body.
    pub fn run(&mut self, body: &Body) -> crate::Result<()> {
        let ops = &body.ops;
        let mut stack: Vec<[i64; 2]> = Vec::new();
        let n = ops.len() as i64;
        let mut pc: i64 = 0;
        while pc < n {
            let op: &Op = &ops[pc as usize];
            self.rip = body.marks.get(pc as usize).copied().unwrap_or(0);
            pc += 1;
            match op.tag {
                crate::state::K_MOV => {
                    if op.a.size == 16 || op.b.size == 16 {
                        let (a, b) = (op.a, op.b);
                        self.mov16(&a, &b);
                    } else {
                        let b = self.val(&op.b);
                        self.set(&op.a, b);
                    }
                }
                crate::state::K_AR => {
                    let sym = ARITH.get(op.sym as usize).copied().unwrap_or("xor");
                    let a = self.val(&op.a);
                    let b = self.val(&op.b);
                    let mask = mask_of(op.size);
                    let t = match sym {
                        "add" => a.wrapping_add(b) & mask,
                        "sub" | "cmp" => a.wrapping_sub(b) & mask,
                        "and" | "test" => a & b,
                        "or" => a | b,
                        _ => a ^ b,
                    };
                    if sym != "cmp" && sym != "test" {
                        self.set(&op.a, t);
                    }
                    if op.flags & 1 != 0 {
                        self.zf = t == 0;
                    }
                    if op.flags & 4 != 0 {
                        self.sf = (t >> (8 * op.size as u64 - 1)) & 1 != 0;
                    }
                    if op.flags & 2 != 0 {
                        self.cf = match sym {
                            "and" | "or" | "xor" | "test" => false,
                            "sub" | "cmp" => a < b,
                            _ => a > mask.wrapping_sub(b),
                        };
                    }
                }
                crate::state::K_SH => {
                    let sym = SHIFTS.get(op.sym as usize).copied().unwrap_or("shl");
                    let a = self.val(&op.a);
                    let c = self.val(&op.b);
                    let bits = op.size as u64;
                    let mut mask = mask_of((bits / 8) as u8);
                    if bits == 64 {
                        mask = u64::MAX;
                    }
                    let m = bits - 1;
                    let t = match sym {
                        "shl" => (a << (c & m)) & mask,
                        "shr" => (a & mask) >> (c & m),
                        _ => {
                            let s = c & m;
                            let x = a & mask;
                            if bits == 64 {
                                (x << s) | (x >> ((64 - s) & 63))
                            } else {
                                ((x << s) | (x >> ((bits - s) & m))) & mask
                            }
                        }
                    };
                    self.set(&op.a, t);
                    if sym == "rol" {
                        if op.flags & 2 != 0 {
                            self.cf = t & 1 != 0;
                        }
                    } else {
                        if op.flags & 1 != 0 {
                            self.zf = t == 0;
                        }
                        if op.flags & 4 != 0 {
                            self.sf = (t >> (bits - 1)) & 1 != 0;
                        }
                        if op.flags & 2 != 0 {
                            let sh = if sym == "shl" {
                                bits.wrapping_sub(c)
                            } else {
                                c.wrapping_sub(1)
                            };
                            self.cf = if sh >= 64 { false } else { (a >> sh) & 1 != 0 };
                        }
                    }
                }
                crate::state::K_IM => {
                    let mask = mask_of(op.size);
                    let b = self.val(&op.b);
                    let c = self.val(&op.c);
                    self.set(&op.a, b.wrapping_mul(c) & mask);
                }
                crate::state::K_MO => {
                    let raw = self.val(&op.b);
                    let v = match op.kind {
                        0 => {
                            if op.size == 8 {
                                raw
                            } else {
                                raw & ((1u64 << (8 * op.size)) - 1)
                            }
                        }
                        1 => {
                            let b = 1u64 << (8 * op.size as u64 - 1);
                            (raw ^ b).wrapping_sub(b)
                        }
                        _ => (raw ^ 0x8000_0000).wrapping_sub(0x8000_0000),
                    };
                    self.set(&op.a, v);
                }
                crate::state::K_CM => {
                    if self.cond(op.cond) {
                        let b = self.val(&op.b);
                        self.set(&op.a, b);
                    }
                }
                crate::state::K_SC => {
                    let v = if self.cond(op.cond) { 1 } else { 0 };
                    self.set(&op.a, v);
                }
                crate::state::K_NT => {
                    let size = op.a.size;
                    let v = self.val(&op.a);
                    self.set(&op.a, (!v) & mask_of(size));
                }
                crate::state::K_PU => {
                    let v = self.val(&op.a);
                    self.r[R_SP] = self.r[R_SP].wrapping_sub(8);
                    let sp = self.r[R_SP];
                    self.wr(sp, v, 8);
                }
                crate::state::K_PO => {
                    let sp = self.r[R_SP];
                    let v = self.rd(sp, 8);
                    self.r[R_SP] = self.r[R_SP].wrapping_add(8);
                    self.set(&op.a, v);
                }
                crate::state::K_CA => {
                    self.r[R_SP] = self.r[R_SP].wrapping_sub(8);
                    let sp = self.r[R_SP];
                    self.wr(sp, op.imm, 8);
                }
                crate::state::K_RT => {
                    self.r[R_SP] = self.r[R_SP].wrapping_add(8);
                }
                crate::state::K_RS => {
                    let sign = op.sign as i64 as u64;
                    self.r[R_SP] = self.r[R_SP].wrapping_add(sign.wrapping_mul(op.amount));
                }
                crate::state::K_ST => self.stub(op.stub),
                crate::state::K_LP => {
                    if op.count > 1 {
                        stack.push([op.target as i64, (op.count - 1) as i64]);
                    } else if op.count == 0 {
                        pc = op.target as i64 + 1;
                    }
                }
                crate::state::K_EL => {
                    let Some(top) = stack.last_mut() else {
                        return Err(Error::new("loop stack underflow"));
                    };
                    if top[1] > 0 {
                        top[1] -= 1;
                        pc = op.target as i64;
                    } else {
                        stack.pop();
                    }
                }
                crate::state::K_END => return Ok(()),
                crate::state::K_SQ => {}
                _ => return Err(Error::new(format!("unknown op tag {}", op.tag))),
            }
        }
        if !stack.is_empty() {
            return Err(Error::new("loop stack not empty at body end"));
        }
        Ok(())
    }

    /// Runs the whole derivation for one key24 and returns the 744-byte state.
    pub fn vmrun(&mut self) -> crate::Result<Vec<u8>> {
        let p = self.prog;
        if p.bodies.is_empty() || p.records.is_empty() {
            return Err(Error::new("the state program is not loaded"));
        }
        self.run(&p.bodies[0])?; // prologue + INIT
        let last = p.records.len() - 1;
        for (i, rec) in p.records.iter().enumerate() {
            // A record's own body, by its (lane, subop); the first entry wins.
            let Some(body) = p
                .records
                .iter()
                .find(|r| r.lane == rec.lane && r.subop == rec.subop)
                .map(|r| r.body)
            else {
                return Err(Error::new("a record has no body"));
            };
            self.run(&p.bodies[body as usize])?;
            if i != last {
                self.run(&p.bodies[p.dispatch as usize])?;
            }
        }
        self.run(&p.bodies[p.epilogue as usize])?;
        let buf = p.layout.buf as usize;
        Ok(self.mem[buf..buf + 0x2e8].to_vec())
    }
}
