/* RV32I wire primitives; C ABI a0/a1 arguments, caller-saved temporaries. */
    .section .text
    .option push
    .option norvc
    .balign 4
    .global wire_load_be32
    .type wire_load_be32,@function
wire_load_be32:
    lbu t0, 0(a0)
    lbu t1, 1(a0)
    lbu t2, 2(a0)
    lbu t3, 3(a0)
    slli t0, t0, 24
    slli t1, t1, 16
    slli t2, t2, 8
    or t0, t0, t1
    or t0, t0, t2
    or a0, t0, t3
    ret
    .size wire_load_be32, .-wire_load_be32
    .balign 4
    .global wire_seq_next
    .type wire_seq_next,@function
wire_seq_next:
    addi t0, a0, 1
    beq t0, zero, .Lreject  /* reject uint32 wrap */
    xor t0, t0, a1
    sltiu a0, t0, 1
    ret
.Lreject:
    addi a0, zero, 0
    ret
    .size wire_seq_next, .-wire_seq_next
    .option pop
