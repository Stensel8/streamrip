"""Generated - the direct backend's keystream PRF. Do not edit: generated
code, one call per 16-byte block, into the flat memory the wrapper in
keystream.py sets up. prf_call(mem) returns True when the wrap exit was
taken, False when the block is done.
"""


def prf_call(mem):
    rax = rbx = rcx = rdx = rdi = rbp = 0
    r8 = r9 = r10 = r11 = r12 = r13 = r14 = r15 = 0
    rsi = 0x2E8
    rsp = 0x20000
    zf = 0
    _t1 = (rbp) & 0xFFFFFFFFFFFFFFFF
    rsp = (rsp - 8) & 0xFFFFFFFFFFFFFFFF
    mem[rsp : rsp + 8] = _t1.to_bytes(8, "little")
    _t2 = (r15) & 0xFFFFFFFFFFFFFFFF
    rsp = (rsp - 8) & 0xFFFFFFFFFFFFFFFF
    mem[rsp : rsp + 8] = _t2.to_bytes(8, "little")
    _t3 = (r14) & 0xFFFFFFFFFFFFFFFF
    rsp = (rsp - 8) & 0xFFFFFFFFFFFFFFFF
    mem[rsp : rsp + 8] = _t3.to_bytes(8, "little")
    _t4 = (r13) & 0xFFFFFFFFFFFFFFFF
    rsp = (rsp - 8) & 0xFFFFFFFFFFFFFFFF
    mem[rsp : rsp + 8] = _t4.to_bytes(8, "little")
    _t5 = (r12) & 0xFFFFFFFFFFFFFFFF
    rsp = (rsp - 8) & 0xFFFFFFFFFFFFFFFF
    mem[rsp : rsp + 8] = _t5.to_bytes(8, "little")
    _t6 = (rbx) & 0xFFFFFFFFFFFFFFFF
    rsp = (rsp - 8) & 0xFFFFFFFFFFFFFFFF
    mem[rsp : rsp + 8] = _t6.to_bytes(8, "little")
    _t7 = (rdi + 4) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t7 : _t7 + 4], "little")) & 0xFFFFFFFF
    rcx = (rax & 0xFF) & 0xFFFFFFFF
    r8 = 0x58CC74 & 0xFFFFFFFFFFFFFFFF
    rdx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t8 = (r8 + rdx * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    r10 = (int.from_bytes(mem[_t8 : _t8 + 4], "little")) & 0xFFFFFFFF
    _t9 = (r8 + rcx * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t9 : _t9 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = (rcx >> 14) & 0xFFFFFFFF
    rcx = (rcx & 0x3FC) & 0xFFFFFFFF
    _t10 = (rcx + r8 * 1 + 6144) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t10 : _t10 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t11 = (r8 + rax * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t11 : _t11 + 4], "little"))
    ) & 0xFFFFFFFF
    _t12 = (rdi + 0) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t12 : _t12 + 4], "little")) & 0xFFFFFFFF
    rcx = (rax & 0xFF) & 0xFFFFFFFF
    rdx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t13 = (r8 + rdx * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t13 : _t13 + 4], "little")) & 0xFFFFFFFF
    _t14 = (r8 + rcx * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t14 : _t14 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = (rcx >> 14) & 0xFFFFFFFF
    rcx = (rcx & 0x3FC) & 0xFFFFFFFF
    _t15 = (rcx + r8 * 1 + 2048) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t15 : _t15 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t16 = (r8 + rax * 4 + 3072) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t16 : _t16 + 4], "little"))
    ) & 0xFFFFFFFF
    _t17 = (rdi + 8) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t17 : _t17 + 4], "little")) & 0xFFFFFFFF
    rdx = (rcx & 0xFF) & 0xFFFFFFFF
    rax = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    _t18 = (r8 + rax * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t18 : _t18 + 4], "little")) & 0xFFFFFFFF
    _t19 = (r8 + rdx * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t19 : _t19 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    _t20 = (rdx + r8 * 1 + 10240) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t20 : _t20 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    _t21 = (r8 + rcx * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t21 : _t21 + 4], "little"))
    ) & 0xFFFFFFFF
    _t22 = (rdi + 12) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t22 : _t22 + 4], "little")) & 0xFFFFFFFF
    r9 = (rcx & 0xFF) & 0xFFFFFFFF
    rdx = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    _t23 = (r8 + rdx * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t23 : _t23 + 4], "little")) & 0xFFFFFFFF
    _t24 = (r8 + r9 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t24 : _t24 + 4], "little"))
    ) & 0xFFFFFFFF
    r9 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    r9 = (r9 >> 14) & 0xFFFFFFFF
    r9 = (r9 & 0x3FC) & 0xFFFFFFFF
    _t25 = (r9 + r8 * 1 + 14336) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t25 : _t25 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    _t26 = (r8 + rcx * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t26 : _t26 + 4], "little"))
    ) & 0xFFFFFFFF
    _t27 = (rdi + 24) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t27 : _t27 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    r8 = 0x590C74 & 0xFFFFFFFFFFFFFFFF
    r9 = (rax & 0xFF) & 0xFFFFFFFF
    _t28 = (r8 + r9 * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    r9 = (int.from_bytes(mem[_t28 : _t28 + 4], "little")) & 0xFFFFFFFF
    _t29 = (r8 + rcx * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t29 : _t29 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t30 = (r8 + rcx * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t30 : _t30 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t31 = (rax + r8 * 1 + 11264) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t31 : _t31 + 4], "little"))
    ) & 0xFFFFFFFF
    _t32 = (rdi + 20) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t32 : _t32 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    rcx = (rbx & 0xFF) & 0xFFFFFFFF
    _t33 = (r8 + rcx * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    r15 = (int.from_bytes(mem[_t33 : _t33 + 4], "little")) & 0xFFFFFFFF
    _t34 = (r8 + rax * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t34 : _t34 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t35 = (r8 + rax * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t35 : _t35 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (rbx >> 14) & 0xFFFFFFFF
    rbx = (rbx & 0x3FC) & 0xFFFFFFFF
    _t36 = (rbx + r8 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t36 : _t36 + 4], "little"))
    ) & 0xFFFFFFFF
    _t37 = (rdi + 28) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t37 : _t37 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rdx & 0xFF) & 0xFFFFFFFF
    rax = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t38 = (r8 + rax * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t38 : _t38 + 4], "little")) & 0xFFFFFFFF
    _t39 = (r8 + rcx * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t39 : _t39 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = (rcx >> 14) & 0xFFFFFFFF
    rcx = (rcx & 0x3FC) & 0xFFFFFFFF
    _t40 = (rcx + r8 * 1 + 14336) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t40 : _t40 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = (rdx >> 24) & 0xFFFFFFFF
    _t41 = (r8 + rdx * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t41 : _t41 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (r10) & 0xFFFFFFFFFFFFFFFF
    _t42 = (rdi + 16) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t42 : _t42 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    rdx = (rbx & 0xFF) & 0xFFFFFFFF
    _t43 = (r8 + rdx * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t43 : _t43 + 4], "little")) & 0xFFFFFFFF
    _t44 = (r8 + rcx * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t44 : _t44 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t45 = (r8 + rcx * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t45 : _t45 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (rbx >> 14) & 0xFFFFFFFF
    rbx = (rbx & 0x3FC) & 0xFFFFFFFF
    _t46 = (rbx + r8 * 1 + 7168) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t46 : _t46 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbx = (r9) & 0xFFFFFFFFFFFFFFFF
    _t47 = (rdi + 44) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t47 : _t47 + 4], "little"))
    ) & 0xFFFFFFFF
    _t48 = (rdi + 36) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t48 : _t48 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = 0x594C74 & 0xFFFFFFFFFFFFFFFF
    rdx = (rbx & 0xFF) & 0xFFFFFFFF
    r10 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    r13 = (rcx) & 0xFFFFFFFFFFFFFFFF
    r8 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    r9 = (rax & 0xFF) & 0xFFFFFFFF
    rbx = (rbx >> 24) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t49 = (rax + r11 * 1 + 9216) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t49 : _t49 + 4], "little")) & 0xFFFFFFFF
    _t50 = (r11 + rbx * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t50 : _t50 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (r14 & 0xFFFFFFFF) & 0xFFFFFFFF
    _t51 = (rdi + 32) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t51 : _t51 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    r14 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    _t52 = (r11 + rdx * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t52 : _t52 + 4], "little")) & 0xFFFFFFFF
    _t53 = (r11 + rax * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t53 : _t53 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = (r15 & 0xFFFFFFFF) & 0xFFFFFFFF
    _t54 = (rdi + 40) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t54 : _t54 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t55 = (r11 + rax * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t55 : _t55 + 4], "little"))
    ) & 0xFFFFFFFF
    r10 = (r10 >> 24) & 0xFFFFFFFF
    _t56 = (r11 + r10 * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t56 : _t56 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t57 = (rax + r11 * 1 + 7168) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t57 : _t57 + 4], "little"))
    ) & 0xFFFFFFFF
    _t58 = (rdi + 60) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t58 : _t58 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rdx & 0xFF) & 0xFFFFFFFF
    r10 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rdx = (r14 & 0xFF) & 0xFFFFFFFF
    _t59 = (r11 + rdx * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t59 : _t59 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (r10 & 0xFFFFFFFF) & 0xFFFFFFFF
    _t60 = (rdi + 48) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t60 : _t60 + 4], "little"))
    ) & 0xFFFFFFFF
    r12 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rdx = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t61 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    mem[_t61 : _t61 + 8] = ((rdx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rdx = (rbx & 0xFF) & 0xFFFFFFFF
    _t62 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    mem[_t62 : _t62 + 8] = ((rdx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rbx = (rbx >> 24) & 0xFFFFFFFF
    r10 = 0x598C74 & 0xFFFFFFFFFFFFFFFF
    rdx = (rcx & 0xFF) & 0xFFFFFFFF
    _t63 = (r10 + rdx * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t63 : _t63 + 4], "little")) & 0xFFFFFFFF
    _t64 = (r10 + rbx * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t64 : _t64 + 4], "little"))
    ) & 0xFFFFFFFF
    _t65 = (r11 + rax * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t65 : _t65 + 4], "little")) & 0xFFFFFFFF
    _t66 = (r11 + r13 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t66 : _t66 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (r14 & 0xFFFFFFFF) & 0xFFFFFFFF
    r13 = (r14 & 0xFFFFFFFF) & 0xFFFFFFFF
    r13 = (r13 >> 24) & 0xFFFFFFFF
    _t67 = (r11 + r13 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t67 : _t67 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t68 = (r8 + r11 * 1 + 15360) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t68 : _t68 + 4], "little"))
    ) & 0xFFFFFFFF
    _t69 = (rdi + 56) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t69 : _t69 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (r15 >> 24) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t70 = (rax + r11 * 1 + 1024) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t70 : _t70 + 4], "little")) & 0xFFFFFFFF
    _t71 = (r11 + r15 * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t71 : _t71 + 4], "little"))
    ) & 0xFFFFFFFF
    _t72 = (r11 + rbp * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t72 : _t72 + 4], "little"))
    ) & 0xFFFFFFFF
    _t73 = (r11 + r9 * 4 + 3072) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t73 : _t73 + 4], "little"))
    ) & 0xFFFFFFFF
    _t74 = (rdi + 52) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t74 : _t74 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t75 = (r10 + rbp * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t75 : _t75 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t76 = (rsp + -8) & 0xFFFFFFFFFFFFFFFF
    mem[_t76 : _t76 + 8] = ((rbp) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r9 = (rax & 0xFF) & 0xFFFFFFFF
    _t77 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    mem[_t77 : _t77 + 8] = ((r9) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rax = (rax >> 24) & 0xFFFFFFFF
    _t78 = (r10 + rax * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t78 : _t78 + 4], "little"))
    ) & 0xFFFFFFFF
    r9 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    r9 = (r9 >> 24) & 0xFFFFFFFF
    rax = (rbx & 0xFF) & 0xFFFFFFFF
    _t79 = (r10 + rax * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t79 : _t79 + 4], "little")) & 0xFFFFFFFF
    _t80 = (r10 + r9 * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t80 : _t80 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t81 = (r8 + r10 * 1 + 10240) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t81 : _t81 + 4], "little"))
    ) & 0xFFFFFFFF
    r12 = (r12 >> 14) & 0xFFFFFFFF
    r12 = (r12 & 0x3FC) & 0xFFFFFFFF
    _t82 = (r12 + r10 * 1 + 11264) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t82 : _t82 + 4], "little"))
    ) & 0xFFFFFFFF
    _t83 = (rdi + 64) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t83 : _t83 + 4], "little"))
    ) & 0xFFFFFFFF
    _t84 = (rdi + 76) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t84 : _t84 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rdx & 0xFF) & 0xFFFFFFFF
    _t85 = (rsp + -24) & 0xFFFFFFFFFFFFFFFF
    mem[_t85 : _t85 + 8] = ((r8) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r12 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    r13 = (rbp) & 0xFFFFFFFFFFFFFFFF
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    r8 = (rax & 0xFF) & 0xFFFFFFFF
    _t86 = (rsp + -16) & 0xFFFFFFFFFFFFFFFF
    mem[_t86 : _t86 + 8] = ((r8) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r8 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t87 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    mem[_t87 : _t87 + 8] = ((rbp) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rax = (rax >> 24) & 0xFFFFFFFF
    r9 = 0x59CC74 & 0xFFFFFFFFFFFFFFFF
    _t88 = (r9 + rax * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t88 : _t88 + 4], "little")) & 0xFFFFFFFF
    _t89 = (rdx + r9 * 1 + 4096) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t89 : _t89 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    r15 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r15 = (r15 >> 24) & 0xFFFFFFFF
    _t90 = (rsp + -8) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t90 : _t90 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t91 = (r10 + rdx * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t91 : _t91 + 4], "little")) & 0xFFFFFFFF
    _t92 = (r10 + r15 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t92 : _t92 + 4], "little"))
    ) & 0xFFFFFFFF
    _t93 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    r15 = (int.from_bytes(mem[_t93 : _t93 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t94 = (r10 + r15 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t94 : _t94 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 14) & 0xFFFFFFFF
    r14 = (r14 & 0x3FC) & 0xFFFFFFFF
    _t95 = (r14 + r10 * 1 + 15360) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t95 : _t95 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    _t96 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t96 : _t96 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t97 = (r10 + rbx * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t97 : _t97 + 4], "little")) & 0xFFFFFFFF
    _t98 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    r15 = (int.from_bytes(mem[_t98 : _t98 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t99 = (r10 + r15 * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t99 : _t99 + 4], "little"))
    ) & 0xFFFFFFFF
    _t100 = (r10 + rcx * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t100 : _t100 + 4], "little"))
    ) & 0xFFFFFFFF
    _t101 = (rdi + 68) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t101 : _t101 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 14) & 0xFFFFFFFF
    r14 = (r14 & 0x3FC) & 0xFFFFFFFF
    _t102 = (r14 + r10 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t102 : _t102 + 4], "little"))
    ) & 0xFFFFFFFF
    _t103 = (rdi + 72) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t103 : _t103 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    rcx = (rdx & 0xFF) & 0xFFFFFFFF
    _t104 = (r9 + rcx * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t104 : _t104 + 4], "little")) & 0xFFFFFFFF
    _t105 = (r8 + r9 * 1 + 8192) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t105 : _t105 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rbx & 0xFF) & 0xFFFFFFFF
    _t106 = (r9 + r8 * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t106 : _t106 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t107 = (r9 + r13 * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t107 : _t107 + 4], "little"))
    ) & 0xFFFFFFFF
    r12 = (r12 >> 24) & 0xFFFFFFFF
    rbp = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t108 = (r9 + rbp * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t108 : _t108 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t109 = (r9 + rbp * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t109 : _t109 + 4], "little"))
    ) & 0xFFFFFFFF
    _t110 = (r9 + r12 * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    r15 = (int.from_bytes(mem[_t110 : _t110 + 4], "little")) & 0xFFFFFFFF
    _t111 = (r8 + r9 * 1 + 0) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t111 : _t111 + 4], "little"))
    ) & 0xFFFFFFFF
    _t112 = (rsp + -16) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t112 : _t112 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t113 = (r9 + r8 * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t113 : _t113 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t114 = (r8 + r9 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t114 : _t114 + 4], "little"))
    ) & 0xFFFFFFFF
    _t115 = (rdi + 92) & 0xFFFFFFFFFFFFFFFF
    r15 = (
        (r15 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t115 : _t115 + 4], "little"))
    ) & 0xFFFFFFFF
    r12 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    _t116 = (rdi + 80) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t116 : _t116 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = (rax & 0xFF) & 0xFFFFFFFF
    _t117 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    mem[_t117 : _t117 + 8] = ((rdx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rdx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t118 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    mem[_t118 : _t118 + 8] = ((rdx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r13 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t119 = (rax + r11 * 1 + 1024) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t119 : _t119 + 4], "little")) & 0xFFFFFFFF
    rax = (r15 & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t120 = (r11 + rax * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t120 : _t120 + 4], "little"))
    ) & 0xFFFFFFFF
    _t121 = (rdi + 88) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t121 : _t121 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = (rcx & 0xFF) & 0xFFFFFFFF
    rax = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    _t122 = (r11 + rcx * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t122 : _t122 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r12 = (r12 >> 24) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    _t123 = (r9 + rcx * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t123 : _t123 + 4], "little")) & 0xFFFFFFFF
    _t124 = (r9 + r12 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t124 : _t124 + 4], "little"))
    ) & 0xFFFFFFFF
    _t125 = (rsp + -24) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t125 : _t125 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t126 = (r9 + r8 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t126 : _t126 + 4], "little"))
    ) & 0xFFFFFFFF
    _t127 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t127 : _t127 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t128 = (r9 + r8 * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t128 : _t128 + 4], "little"))
    ) & 0xFFFFFFFF
    _t129 = (rdi + 84) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t129 : _t129 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rcx & 0xFF) & 0xFFFFFFFF
    rbx = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    _t130 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    mem[_t130 : _t130 + 8] = ((rbx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r12 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = (rcx >> 14) & 0xFFFFFFFF
    rcx = (rcx & 0x3FC) & 0xFFFFFFFF
    _t131 = (rcx + r11 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t131 : _t131 + 4], "little"))
    ) & 0xFFFFFFFF
    _t132 = (r11 + r8 * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t132 : _t132 + 4], "little")) & 0xFFFFFFFF
    _t133 = (r11 + rax * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t133 : _t133 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (r15 & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t134 = (r11 + rax * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t134 : _t134 + 4], "little"))
    ) & 0xFFFFFFFF
    _t135 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t135 : _t135 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t136 = (r11 + rax * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t136 : _t136 + 4], "little"))
    ) & 0xFFFFFFFF
    _t137 = (rdi + 108) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t137 : _t137 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (r15 & 0xFFFFFFFF) & 0xFFFFFFFF
    r12 = (r12 >> 24) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t138 = (rax + r11 * 1 + 13312) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t138 : _t138 + 4], "little")) & 0xFFFFFFFF
    _t139 = (r11 + r12 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t139 : _t139 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (r13 >> 24) & 0xFFFFFFFF
    _t140 = (r11 + r13 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t140 : _t140 + 4], "little"))
    ) & 0xFFFFFFFF
    _t141 = (r11 + rbp * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t141 : _t141 + 4], "little"))
    ) & 0xFFFFFFFF
    _t142 = (rdi + 96) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t142 : _t142 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rbx & 0xFF) & 0xFFFFFFFF
    _t143 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    mem[_t143 : _t143 + 8] = ((rcx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r8 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    rbx = (rbx >> 24) & 0xFFFFFFFF
    rcx = (rax & 0xFF) & 0xFFFFFFFF
    _t144 = (r10 + rcx * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t144 : _t144 + 4], "little")) & 0xFFFFFFFF
    _t145 = (r10 + rbx * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t145 : _t145 + 4], "little"))
    ) & 0xFFFFFFFF
    _t146 = (rdi + 104) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t146 : _t146 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    r12 = (rdx & 0xFF) & 0xFFFFFFFF
    rbx = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t147 = (rsp + -24) & 0xFFFFFFFFFFFFFFFF
    mem[_t147 : _t147 + 8] = ((rbx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    _t148 = (rdx + r10 * 1 + 10240) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t148 : _t148 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (r15 & 0xFF) & 0xFFFFFFFF
    r14 = (r14 >> 14) & 0xFFFFFFFF
    r14 = (r14 & 0x3FC) & 0xFFFFFFFF
    _t149 = (r14 + r11 * 1 + 5120) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t149 : _t149 + 4], "little")) & 0xFFFFFFFF
    _t150 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    r14 = (int.from_bytes(mem[_t150 : _t150 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t151 = (r11 + r14 * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t151 : _t151 + 4], "little"))
    ) & 0xFFFFFFFF
    _t152 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    r14 = (int.from_bytes(mem[_t152 : _t152 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t153 = (r11 + r14 * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t153 : _t153 + 4], "little"))
    ) & 0xFFFFFFFF
    _t154 = (r11 + rbx * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t154 : _t154 + 4], "little"))
    ) & 0xFFFFFFFF
    _t155 = (rdi + 100) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t155 : _t155 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbx = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t156 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    mem[_t156 : _t156 + 8] = ((rbx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r15 = (rdx & 0xFF) & 0xFFFFFFFF
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    _t157 = (rdx + r10 * 1 + 11264) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t157 : _t157 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 24) & 0xFFFFFFFF
    _t158 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t158 : _t158 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t159 = (r10 + rdx * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t159 : _t159 + 4], "little")) & 0xFFFFFFFF
    _t160 = (r10 + r14 * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t160 : _t160 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t161 = (r10 + rdx * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t161 : _t161 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (r13 >> 24) & 0xFFFFFFFF
    _t162 = (r10 + r13 * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t162 : _t162 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    _t163 = (rdi + 124) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t163 : _t163 + 4], "little"))
    ) & 0xFFFFFFFF
    _t164 = (r10 + r15 * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t164 : _t164 + 4], "little")) & 0xFFFFFFFF
    _t165 = (r10 + r12 * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t165 : _t165 + 4], "little"))
    ) & 0xFFFFFFFF
    _t166 = (r10 + rbp * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t166 : _t166 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 14) & 0xFFFFFFFF
    r14 = (r14 & 0x3FC) & 0xFFFFFFFF
    _t167 = (r14 + r10 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t167 : _t167 + 4], "little"))
    ) & 0xFFFFFFFF
    _t168 = (rdi + 116) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t168 : _t168 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t169 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    mem[_t169 : _t169 + 8] = ((rbp) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r14 = (rdx & 0xFF) & 0xFFFFFFFF
    _t170 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    mem[_t170 : _t170 + 8] = ((r14) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r15 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    r13 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r14 = (rbx & 0xFF) & 0xFFFFFFFF
    _t171 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    mem[_t171 : _t171 + 8] = ((r14) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    r12 = (rbp) & 0xFFFFFFFFFFFFFFFF
    rbx = (rbx >> 24) & 0xFFFFFFFF
    _t172 = (r9 + rbx * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t172 : _t172 + 4], "little")) & 0xFFFFFFFF
    _t173 = (rdx + r9 * 1 + 0) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t173 : _t173 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t174 = (rsp + -24) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t174 : _t174 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t175 = (r10 + rdx * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t175 : _t175 + 4], "little")) & 0xFFFFFFFF
    _t176 = (r10 + rax * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t176 : _t176 + 4], "little"))
    ) & 0xFFFFFFFF
    _t177 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t177 : _t177 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t178 = (r10 + rax * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t178 : _t178 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t179 = (r8 + r10 * 1 + 15360) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t179 : _t179 + 4], "little"))
    ) & 0xFFFFFFFF
    _t180 = (rdi + 120) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t180 : _t180 + 4], "little"))
    ) & 0xFFFFFFFF
    _t181 = (rdi + 112) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t181 : _t181 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rcx & 0xFF) & 0xFFFFFFFF
    _t182 = (r9 + rax * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t182 : _t182 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    r8 = (rdx & 0xFF) & 0xFFFFFFFF
    r14 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    _t183 = (rdx + r9 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t183 : _t183 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (r13 >> 14) & 0xFFFFFFFF
    r13 = (r13 & 0x3FC) & 0xFFFFFFFF
    rax = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t184 = (r9 + rax * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t184 : _t184 + 4], "little")) & 0xFFFFFFFF
    _t185 = (r13 + r9 * 1 + 4096) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t185 : _t185 + 4], "little"))
    ) & 0xFFFFFFFF
    _t186 = (r9 + rbp * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t186 : _t186 + 4], "little"))
    ) & 0xFFFFFFFF
    _t187 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t187 : _t187 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t188 = (r9 + rdx * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t188 : _t188 + 4], "little"))
    ) & 0xFFFFFFFF
    _t189 = (rdi + 136) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t189 : _t189 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    r13 = (r13 >> 14) & 0xFFFFFFFF
    r13 = (r13 & 0x3FC) & 0xFFFFFFFF
    _t190 = (r9 + r8 * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t190 : _t190 + 4], "little")) & 0xFFFFFFFF
    _t191 = (r13 + r9 * 1 + 8192) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t191 : _t191 + 4], "little"))
    ) & 0xFFFFFFFF
    _t192 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t192 : _t192 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t193 = (r9 + r8 * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t193 : _t193 + 4], "little"))
    ) & 0xFFFFFFFF
    _t194 = (r9 + r12 * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t194 : _t194 + 4], "little"))
    ) & 0xFFFFFFFF
    _t195 = (rdi + 140) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t195 : _t195 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    r14 = (r14 >> 24) & 0xFFFFFFFF
    r15 = (r15 >> 24) & 0xFFFFFFFF
    _t196 = (r9 + r15 * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t196 : _t196 + 4], "little")) & 0xFFFFFFFF
    _t197 = (r9 + r14 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t197 : _t197 + 4], "little"))
    ) & 0xFFFFFFFF
    _t198 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t198 : _t198 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t199 = (r9 + r8 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t199 : _t199 + 4], "little"))
    ) & 0xFFFFFFFF
    _t200 = (r9 + rbp * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t200 : _t200 + 4], "little"))
    ) & 0xFFFFFFFF
    _t201 = (rdi + 128) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t201 : _t201 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rcx & 0xFF) & 0xFFFFFFFF
    r14 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    r15 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    _t202 = (rdi + 132) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t202 : _t202 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t203 = (r11 + r8 * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    r9 = (int.from_bytes(mem[_t203 : _t203 + 4], "little")) & 0xFFFFFFFF
    _t204 = (r11 + rcx * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t204 : _t204 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    r8 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t205 = (r8 + r11 * 1 + 1024) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t205 : _t205 + 4], "little")) & 0xFFFFFFFF
    _t206 = (r11 + rcx * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t206 : _t206 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (r8 & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (rax & 0xFF) & 0xFFFFFFFF
    rcx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    r12 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    r15 = (r15 >> 24) & 0xFFFFFFFF
    rax = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t207 = (rax + r11 * 1 + 13312) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t207 : _t207 + 4], "little")) & 0xFFFFFFFF
    _t208 = (r11 + r15 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t208 : _t208 + 4], "little"))
    ) & 0xFFFFFFFF
    r12 = (r12 >> 24) & 0xFFFFFFFF
    _t209 = (r11 + r12 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t209 : _t209 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (rdx & 0xFF) & 0xFFFFFFFF
    _t210 = (r11 + r15 * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t210 : _t210 + 4], "little"))
    ) & 0xFFFFFFFF
    _t211 = (rdi + 148) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t211 : _t211 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r15 = (r15 >> 24) & 0xFFFFFFFF
    _t212 = (r11 + r15 * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t212 : _t212 + 4], "little"))
    ) & 0xFFFFFFFF
    _t213 = (r11 + r8 * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t213 : _t213 + 4], "little"))
    ) & 0xFFFFFFFF
    _t214 = (rdi + 144) & 0xFFFFFFFFFFFFFFFF
    r9 = (
        (r9 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t214 : _t214 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 24) & 0xFFFFFFFF
    _t215 = (r11 + r8 * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    r13 = (
        (r13 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t215 : _t215 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 14) & 0xFFFFFFFF
    r14 = (r14 & 0x3FC) & 0xFFFFFFFF
    _t216 = (r14 + r11 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    r13 = (
        (r13 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t216 : _t216 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rbx & 0xFF) & 0xFFFFFFFF
    _t217 = (rdi + 156) & 0xFFFFFFFFFFFFFFFF
    r13 = (
        (r13 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t217 : _t217 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = (rdx >> 14) & 0xFFFFFFFF
    rdx = (rdx & 0x3FC) & 0xFFFFFFFF
    _t218 = (rdx + r11 * 1 + 5120) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t218 : _t218 + 4], "little")) & 0xFFFFFFFF
    _t219 = (r11 + rcx * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t219 : _t219 + 4], "little"))
    ) & 0xFFFFFFFF
    _t220 = (r11 + rbp * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t220 : _t220 + 4], "little"))
    ) & 0xFFFFFFFF
    _t221 = (r11 + r8 * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t221 : _t221 + 4], "little"))
    ) & 0xFFFFFFFF
    _t222 = (rdi + 152) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t222 : _t222 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (r13 & 0xFF) & 0xFFFFFFFF
    r8 = (rdx & 0xFF) & 0xFFFFFFFF
    _t223 = (r10 + r8 * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t223 : _t223 + 4], "little")) & 0xFFFFFFFF
    _t224 = (r10 + rcx * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t224 : _t224 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (r9 & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    _t225 = (r10 + rcx * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t225 : _t225 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = (r8 & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    r12 = (rcx) & 0xFFFFFFFFFFFFFFFF
    r11 = (rax & 0xFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t226 = (rax + r10 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rbp = (
        (rbp & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t226 : _t226 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r8 >> 24) & 0xFFFFFFFF
    rcx = (r13 & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    _t227 = (r10 + rax * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t227 : _t227 + 4], "little")) & 0xFFFFFFFF
    _t228 = (r10 + r8 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t228 : _t228 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    _t229 = (r10 + rax * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t229 : _t229 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (r9 & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t230 = (rax + r10 * 1 + 15360) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t230 : _t230 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r9 & 0xFFFFFFFF) & 0xFFFFFFFF
    _t231 = (rdi + 160) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t231 : _t231 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r8 >> 24) & 0xFFFFFFFF
    _t232 = (r10 + r11 * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t232 : _t232 + 4], "little")) & 0xFFFFFFFF
    _t233 = (r10 + r8 * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t233 : _t233 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (r13 & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t234 = (r8 + r10 * 1 + 10240) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t234 : _t234 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r9 & 0xFF) & 0xFFFFFFFF
    r8 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t235 = (r8 + r10 * 1 + 11264) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t235 : _t235 + 4], "little"))
    ) & 0xFFFFFFFF
    _t236 = (rdi + 168) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t236 : _t236 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rcx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t237 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    mem[_t237 : _t237 + 8] = ((rcx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rdx = (rax & 0xFF) & 0xFFFFFFFF
    _t238 = (rsp + -24) & 0xFFFFFFFFFFFFFFFF
    mem[_t238 : _t238 + 8] = ((rdx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rdx = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    _t239 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    mem[_t239 : _t239 + 8] = ((rdx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    rdx = (rbx & 0xFF) & 0xFFFFFFFF
    r9 = 0x59CC74 & 0xFFFFFFFFFFFFFFFF
    _t240 = (r9 + rdx * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t240 : _t240 + 4], "little")) & 0xFFFFFFFF
    _t241 = (rax + r9 * 1 + 8192) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t241 : _t241 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (r15 >> 24) & 0xFFFFFFFF
    _t242 = (r10 + r14 * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t242 : _t242 + 4], "little")) & 0xFFFFFFFF
    _t243 = (r10 + r15 * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t243 : _t243 + 4], "little"))
    ) & 0xFFFFFFFF
    _t244 = (r10 + r12 * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t244 : _t244 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r13 & 0xFFFFFFFF) & 0xFFFFFFFF
    r14 = (r14 >> 24) & 0xFFFFFFFF
    _t245 = (r10 + r14 * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t245 : _t245 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rbp & 0xFFFFFFFF) & 0xFFFFFFFF
    _t246 = (rdi + 172) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t246 : _t246 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t247 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    mem[_t247 : _t247 + 8] = ((rbp) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r13 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r15 = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbx = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    _t248 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    mem[_t248 : _t248 + 8] = ((rbx) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    r10 = (rcx & 0xFF) & 0xFFFFFFFF
    rbx = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    _t249 = (rdi + 164) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t249 : _t249 + 4], "little"))
    ) & 0xFFFFFFFF
    r13 = (r13 >> 24) & 0xFFFFFFFF
    rbx = (rbx >> 24) & 0xFFFFFFFF
    r8 = (rax & 0xFF) & 0xFFFFFFFF
    r14 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    rbp = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    r12 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    _t250 = (r9 + rbx * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t250 : _t250 + 4], "little")) & 0xFFFFFFFF
    _t251 = (r9 + r13 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t251 : _t251 + 4], "little"))
    ) & 0xFFFFFFFF
    _t252 = (r9 + r8 * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t252 : _t252 + 4], "little"))
    ) & 0xFFFFFFFF
    _t253 = (rsp + -56) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t253 : _t253 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t254 = (r9 + rcx * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t254 : _t254 + 4], "little"))
    ) & 0xFFFFFFFF
    _t255 = (rdi + 184) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t255 : _t255 + 4], "little"))
    ) & 0xFFFFFFFF
    _t256 = (r9 + r10 * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t256 : _t256 + 4], "little"))
    ) & 0xFFFFFFFF
    _t257 = (r9 + rbp * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t257 : _t257 + 4], "little"))
    ) & 0xFFFFFFFF
    _t258 = (rdi + 180) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t258 : _t258 + 4], "little"))
    ) & 0xFFFFFFFF
    r10 = 0x5A0C74 & 0xFFFFFFFFFFFFFFFF
    rax = ((rdx >> 8) & 0xFF) & 0xFFFFFFFF
    rcx = (rbx & 0xFF) & 0xFFFFFFFF
    _t259 = (r10 + rcx * 4 + 9216) & 0xFFFFFFFFFFFFFFFF
    r13 = (int.from_bytes(mem[_t259 : _t259 + 4], "little")) & 0xFFFFFFFF
    _t260 = (r10 + rax * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    r13 = (
        (r13 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t260 : _t260 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (r15 >> 14) & 0xFFFFFFFF
    r15 = (r15 & 0x3FC) & 0xFFFFFFFF
    r12 = (r12 >> 24) & 0xFFFFFFFF
    _t261 = (r9 + r12 * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t261 : _t261 + 4], "little")) & 0xFFFFFFFF
    _t262 = (r15 + r9 * 1 + 0) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t262 : _t262 + 4], "little"))
    ) & 0xFFFFFFFF
    _t263 = (rsp + -24) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t263 : _t263 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t264 = (r9 + rcx * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t264 : _t264 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = (r11 >> 14) & 0xFFFFFFFF
    r11 = (r11 & 0x3FC) & 0xFFFFFFFF
    _t265 = (r11 + r9 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t265 : _t265 + 4], "little"))
    ) & 0xFFFFFFFF
    _t266 = (rdi + 188) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t266 : _t266 + 4], "little"))
    ) & 0xFFFFFFFF
    r15 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    r12 = (rax & 0xFF) & 0xFFFFFFFF
    rbp = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t267 = (r10 + rax * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    r13 = (
        (r13 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t267 : _t267 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 14) & 0xFFFFFFFF
    r14 = (r14 & 0x3FC) & 0xFFFFFFFF
    _t268 = (rsp + -32) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t268 : _t268 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t269 = (r9 + rax * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rcx = (int.from_bytes(mem[_t269 : _t269 + 4], "little")) & 0xFFFFFFFF
    _t270 = (r14 + r9 * 1 + 4096) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t270 : _t270 + 4], "little"))
    ) & 0xFFFFFFFF
    _t271 = (rsp + -40) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t271 : _t271 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t272 = (r9 + rax * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t272 : _t272 + 4], "little"))
    ) & 0xFFFFFFFF
    _t273 = (rsp + -48) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t273 : _t273 + 8], "little")) & 0xFFFFFFFFFFFFFFFF
    _t274 = (r9 + rax * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t274 : _t274 + 4], "little"))
    ) & 0xFFFFFFFF
    _t275 = (rdi + 176) & 0xFFFFFFFFFFFFFFFF
    rcx = (
        (rcx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t275 : _t275 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t276 = (rax + r10 * 1 + 1024) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t276 : _t276 + 4], "little")) & 0xFFFFFFFF
    _t277 = (r10 + rbp * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t277 : _t277 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 24) & 0xFFFFFFFF
    _t278 = (r10 + r8 * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t278 : _t278 + 4], "little"))
    ) & 0xFFFFFFFF
    r8 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r8 = (r8 >> 14) & 0xFFFFFFFF
    r8 = (r8 & 0x3FC) & 0xFFFFFFFF
    _t279 = (r8 + r10 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t279 : _t279 + 4], "little"))
    ) & 0xFFFFFFFF
    _t280 = (rdi + 204) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t280 : _t280 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    r11 = (r11 >> 24) & 0xFFFFFFFF
    r9 = 0x5A4C74 & 0xFFFFFFFFFFFFFFFF
    r8 = (rax & 0xFF) & 0xFFFFFFFF
    _t281 = (r9 + r8 * 4 + 1024) & 0xFFFFFFFFFFFFFFFF
    r8 = (int.from_bytes(mem[_t281 : _t281 + 4], "little")) & 0xFFFFFFFF
    _t282 = (r9 + r11 * 4 + 0) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t282 : _t282 + 4], "little"))
    ) & 0xFFFFFFFF
    rbp = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t283 = (r9 + rbp * 4 + 2048) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t283 : _t283 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t284 = (rax + r9 * 1 + 3072) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t284 : _t284 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = (rdx & 0xFF) & 0xFFFFFFFF
    rax = (rdx & 0xFFFFFFFF) & 0xFFFFFFFF
    rdx = ((rcx >> 8) & 0xFF) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t285 = (rax + r10 * 1 + 5120) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t285 : _t285 + 4], "little")) & 0xFFFFFFFF
    _t286 = (r10 + rdx * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t286 : _t286 + 4], "little"))
    ) & 0xFFFFFFFF
    rdx = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t287 = (r10 + rdx * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t287 : _t287 + 4], "little"))
    ) & 0xFFFFFFFF
    _t288 = (r10 + r12 * 4 + 7168) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t288 : _t288 + 4], "little"))
    ) & 0xFFFFFFFF
    _t289 = (rdi + 196) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t289 : _t289 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rax & 0xFFFFFFFF) & 0xFFFFFFFF
    r14 = (r14 >> 24) & 0xFFFFFFFF
    rdx = (rax & 0xFF) & 0xFFFFFFFF
    _t290 = (r9 + rdx * 4 + 5120) & 0xFFFFFFFFFFFFFFFF
    rdx = (int.from_bytes(mem[_t290 : _t290 + 4], "little")) & 0xFFFFFFFF
    _t291 = (r9 + r14 * 4 + 4096) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t291 : _t291 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    rbx = ((rax >> 8) & 0xFF) & 0xFFFFFFFF
    _t292 = (r9 + rbx * 4 + 6144) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t292 : _t292 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rax >> 14) & 0xFFFFFFFF
    rax = (rax & 0x3FC) & 0xFFFFFFFF
    _t293 = (rax + r9 * 1 + 7168) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t293 : _t293 + 4], "little"))
    ) & 0xFFFFFFFF
    r14 = (r14 >> 24) & 0xFFFFFFFF
    r15 = (r15 >> 14) & 0xFFFFFFFF
    r15 = (r15 & 0x3FC) & 0xFFFFFFFF
    _t294 = (r15 + r10 * 1 + 13312) & 0xFFFFFFFFFFFFFFFF
    rbx = (int.from_bytes(mem[_t294 : _t294 + 4], "little")) & 0xFFFFFFFF
    _t295 = (r10 + r14 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t295 : _t295 + 4], "little"))
    ) & 0xFFFFFFFF
    rax = (rcx & 0xFFFFFFFF) & 0xFFFFFFFF
    rax = (rax >> 24) & 0xFFFFFFFF
    _t296 = (r10 + rax * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t296 : _t296 + 4], "little"))
    ) & 0xFFFFFFFF
    _t297 = (r10 + r11 * 4 + 15360) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t297 : _t297 + 4], "little"))
    ) & 0xFFFFFFFF
    _t298 = (rdi + 200) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t298 : _t298 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r11 = (r11 >> 24) & 0xFFFFFFFF
    rax = (rbx & 0xFF) & 0xFFFFFFFF
    _t299 = (r9 + rax * 4 + 13312) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t299 : _t299 + 4], "little")) & 0xFFFFFFFF
    _t300 = (r9 + r11 * 4 + 12288) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t300 : _t300 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rcx & 0xFF) & 0xFFFFFFFF
    rbp = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    _t301 = (r9 + rbp * 4 + 14336) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t301 : _t301 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (rbx >> 14) & 0xFFFFFFFF
    rbx = (rbx & 0x3FC) & 0xFFFFFFFF
    _t302 = (rbx + r9 * 1 + 15360) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t302 : _t302 + 4], "little"))
    ) & 0xFFFFFFFF
    rbx = (r13 & 0xFFFFFFFF) & 0xFFFFFFFF
    _t303 = (r10 + rcx * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t303 : _t303 + 4], "little"))
    ) & 0xFFFFFFFF
    _t304 = (rdi + 192) & 0xFFFFFFFFFFFFFFFF
    rbx = (
        (rbx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t304 : _t304 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = ((rbx >> 8) & 0xFF) & 0xFFFFFFFF
    r10 = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    r10 = (r10 >> 14) & 0xFFFFFFFF
    r10 = (r10 & 0x3FC) & 0xFFFFFFFF
    _t305 = (r10 + r9 * 1 + 9216) & 0xFFFFFFFFFFFFFFFF
    r10 = (int.from_bytes(mem[_t305 : _t305 + 4], "little")) & 0xFFFFFFFF
    _t306 = (r9 + rcx * 4 + 8192) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t306 : _t306 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rbx & 0xFFFFFFFF) & 0xFFFFFFFF
    _t307 = (rdi + 208) & 0xFFFFFFFFFFFFFFFF
    r8 = (
        (r8 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t307 : _t307 + 4], "little"))
    ) & 0xFFFFFFFF
    r11 = (rbx & 0xFF) & 0xFFFFFFFF
    _t308 = (rdi + 212) & 0xFFFFFFFFFFFFFFFF
    rdx = (
        (rdx & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t308 : _t308 + 4], "little"))
    ) & 0xFFFFFFFF
    rcx = (rcx >> 24) & 0xFFFFFFFF
    _t309 = (r9 + rcx * 4 + 10240) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t309 : _t309 + 4], "little"))
    ) & 0xFFFFFFFF
    _t310 = (r9 + r11 * 4 + 11264) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t310 : _t310 + 4], "little"))
    ) & 0xFFFFFFFF
    _t311 = (rdi + 216) & 0xFFFFFFFFFFFFFFFF
    r10 = (
        (r10 & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t311 : _t311 + 4], "little"))
    ) & 0xFFFFFFFF
    _t312 = (rdi + 220) & 0xFFFFFFFFFFFFFFFF
    rax = (
        (rax & 0xFFFFFFFF) ^ (int.from_bytes(mem[_t312 : _t312 + 4], "little"))
    ) & 0xFFFFFFFF
    _t313 = (rsi + 0) & 0xFFFFFFFFFFFFFFFF
    mem[_t313 : _t313 + 4] = ((r8 & 0xFFFFFFFF) & 0xFFFFFFFF).to_bytes(4, "little")
    _t314 = (rsi + 4) & 0xFFFFFFFFFFFFFFFF
    mem[_t314 : _t314 + 4] = ((rdx & 0xFFFFFFFF) & 0xFFFFFFFF).to_bytes(4, "little")
    _t315 = (rsi + 8) & 0xFFFFFFFFFFFFFFFF
    mem[_t315 : _t315 + 4] = ((r10 & 0xFFFFFFFF) & 0xFFFFFFFF).to_bytes(4, "little")
    _t316 = (rsi + 12) & 0xFFFFFFFFFFFFFFFF
    mem[_t316 : _t316 + 4] = ((rax & 0xFFFFFFFF) & 0xFFFFFFFF).to_bytes(4, "little")
    _t317 = (rdi + 736) & 0xFFFFFFFFFFFFFFFF
    rax = (int.from_bytes(mem[_t317 : _t317 + 4], "little")) & 0xFFFFFFFF
    rcx = (rax + -1) & 0xFFFFFFFFFFFFFFFF
    _t318 = (rdi + 736) & 0xFFFFFFFFFFFFFFFF
    mem[_t318 : _t318 + 2] = ((rcx & 0xFFFF) & 0xFFFF).to_bytes(2, "little")
    _t319 = (rdi + 15) & 0xFFFFFFFFFFFFFFFF
    rcx = (mem[_t319]) & 0xFFFFFFFF
    _t320 = (rdi + rcx * 1 + 224) & 0xFFFFFFFFFFFFFFFF
    rcx = (mem[_t320]) & 0xFFFFFFFF
    _t321 = (rdi + 15) & 0xFFFFFFFFFFFFFFFF
    mem[_t321] = (rcx & 0xFF) & 0xFF
    zf = (rax & 0xFF) & (rax & 0xFF) == 0
    if zf:
        _t322 = (rdi + 14) & 0xFFFFFFFFFFFFFFFF
        rcx = (mem[_t322]) & 0xFFFFFFFF
        _t323 = (rdi + rcx * 1 + 480) & 0xFFFFFFFFFFFFFFFF
        rcx = (mem[_t323]) & 0xFFFFFFFF
        _t324 = (rdi + 14) & 0xFFFFFFFFFFFFFFFF
        mem[_t324] = (rcx & 0xFF) & 0xFF
        zf = (rax & 0xFFFF) & (rax & 0xFFFF) == 0
        if zf:
            return True
    rbx = int.from_bytes(mem[rsp : rsp + 8], "little")
    rsp = (rsp + 8) & 0xFFFFFFFFFFFFFFFF
    r12 = int.from_bytes(mem[rsp : rsp + 8], "little")
    rsp = (rsp + 8) & 0xFFFFFFFFFFFFFFFF
    r13 = int.from_bytes(mem[rsp : rsp + 8], "little")
    rsp = (rsp + 8) & 0xFFFFFFFFFFFFFFFF
    r14 = int.from_bytes(mem[rsp : rsp + 8], "little")
    rsp = (rsp + 8) & 0xFFFFFFFFFFFFFFFF
    r15 = int.from_bytes(mem[rsp : rsp + 8], "little")
    rsp = (rsp + 8) & 0xFFFFFFFFFFFFFFFF
    rbp = int.from_bytes(mem[rsp : rsp + 8], "little")
    rsp = (rsp + 8) & 0xFFFFFFFFFFFFFFFF
    return False
