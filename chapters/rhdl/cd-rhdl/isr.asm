; The idea is as follows, you get from 0-10 interrupts. 0 is reserved, 1-10 are actually possible interrupts.
; Assuming the interrupt index i actually moves the program execution to PC = i. i = 0 is reserved because program shall start at PC = 0, and it should try the main routine.
; Assuming once interrupt happened, both pc and flags are pushed to stack by the control unit automatically. Another assumption is that flags are set to 0. This is useful since without this condition, we would not be able to unconditionally jump to a value in only 1 word, and we need 1 word length jumps since otherwise for example the instruction executed when interrupt i = 1 would overlap with i = 2 (since PC <= i)

STACK_START equ 0 ; first push will underflow stack pointer to the biggest value

jnz _start
jnz _isr_int1
jnz _isr_int2
jnz _isr_int3
jnz _isr_int4
jnz _isr_int5
jnz _isr_int6
jnz _isr_int7
jnz _isr_int8
jnz _isr_int9
jnz _isr_int10

UNINIT_INTERRUPT: iret ; this is always at 0xB


_isr_int1: jmp [IVT1]
_isr_int2: jmp [IVT2]
_isr_int3: jmp [IVT3]
_isr_int4: jmp [IVT4]
_isr_int5: jmp [IVT5]
_isr_int6: jmp [IVT6]
_isr_int7: jmp [IVT7]
_isr_int8: jmp [IVT8]
_isr_int9: jmp [IVT9]
_isr_int10:jmp [IVT10]
; Established earlier, UNINIT_INTERRUPT = 0xB
IVT1: 0xB
IVT2: 0xB
IVT3: 0xB
IVT4: 0xB
IVT5: 0xB
IVT6: 0xB
IVT7: 0xB
IVT8: 0xB
IVT9: 0xB
IVT10:0xB
; 0x2A is the minimum required boilerplate for CD with the type of interrupts described in this file. You also have to add 3 words for every declared non-empty interrupt routine at startup, excluding the routine itself. Why complicate yourself when you can hardcode these locations inside the assembly code? since maybe you would want to change at runtime the way to handle interrupts, though not recommended
_start:
mov sp, STACK_START  ; initialize stack
; Initialize interrupt routines
mov [IVT3], HANDLE_INT3
; All of this indirection just to eventually call main
mov ra, main
call ra


HANDLE_INT3:
; do stuff
push ra
mov ra, 5
out 20
pop ra
iret


main:
hlt


