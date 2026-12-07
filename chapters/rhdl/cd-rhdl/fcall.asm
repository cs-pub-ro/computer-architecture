; This is the example of the first type of calling convention
; All parameters on stack
; Return in RA the result
; Originally intended code (size_t = uint16_t due to didactic computer byte sizes)
; size_t sieve_of_erathostenes(size_t x) {
;   size_t v[100];
;   size_t i;
;   size_t prime;
;   size_t count = 2;
;   size_t prime_count = 0;
;   for(i = 0; i < x; i++)  // for0
;    	v[i] = 0;
;   while(count < x) { // while0
;	for(prime = 2; v[prime] != 0; prime++);  // for1
;	prime_count++;
;   	for(i = prime; i < x; i = i + prime) {  // for2
;		if(!v[i]) { if0
;   			v[i] = prime;
;			count++;
;		}
;	}
;   }
; }

_start:
	MOV SP, 0x0 ; MOV SP, 0 but with only 1 instruction word; 0 means stack starts at end of memory due to initial underflow of predecrement
	MOV RA, 50 ; Use RA as a temporary register that is overwritable since the value is going to be overwritten by function call anyway
	PUSH RA
	MOV RA, sieve_of_erathostenes
	CALL RA
	INC SP ; POP but without destination
	HLT

sieve_of_erathostenes_stack_size EQU 104  ; 100(v) + 1(i) + 1(prime) + 1(count) + 1(prime_count) 
sieve_of_erathostenes_X EQU  2 ; Current stack is |BA|RET_ADDR|X| where SP war at BA before further pushes
sieve_of_erathostenes_v EQU  -103  ; Stack after base is |BA|XA|BB|XB|V * 100| where base is pointing at BA
sieve_of_erathostenes_i EQU  -104
sieve_of_erathostenes_prime EQU -105
sieve_of_erathostenes_count EQU -106
sieve_of_erathostenes_prime_count EQU -107
sieve_of_erathostenes:
; Start of stack frame setup
	PUSH BA
	MOV BA, SP  ; stack frame base
	PUSH XA
	PUSH BB
	PUSH XB
	SUB SP, sieve_of_erathostenes_stack_size
; End of stack frame setup

	MOV BB, BA
	ADD BB, sieve_of_erathostenes_v ; BB is now v
	MOV [BA + sieve_of_erathostenes_count], 2
	MOV [BA + sieve_of_erathostenes_prime_count], 0


sieve_of_erathostenes_for0_start:
	MOV XB, 0
sieve_of_erathostenes_for0_loop:
	CMP XB, [BA + sieve_of_erathostenes_x]
	JGE sieve_of_erathostenes_for0_end

	MOV [BB + XB+], 0

	MOV RA, sieve_of_erathostenes_for0_loop
	JMP RA

sieve_of_erathostenes_for0_end:
	

sieve_of_erathostenes_while0_loop:
	MOV RA, [BA + sieve_of_erathostenes_count]
	CMP RA, [BA + sieve_of_erathostenes_x]
	JGE sieve_of_erathostenes_while0_end

sieve_of_erathostenes_for1_start:
	MOV XA, 2
sieve_of_erathostenes_for1_loop:
	CMP [BB + XA], 0
	JE sieve_of_erathostenes_for1_end

	INC XA
	MOV RA, sieve_of_erathostenes_for1_loop
	JMP RA
sieve_of_erathostenes_for1_end:

	INC [BA + sieve_of_erathostenes_prime_count]

sieve_of_erathostenes_for2_start:
	MOV XB, XA

sieve_of_erathostenes_for2_loop:
	CMP XB, [BA + sieve_of_erathostenes_x]
	JGE sieve_of_erathostenes_for2_end
	
	CMP [BB + XB], 0
	JNE sieve_of_erathostenes_if0_end
sieve_of_erathostenes_if0_then:
	MOV [BB + XB], XA
	INC [BA + sieve_of_erathostenes_count]
sieve_of_erathostenes_if0_else:
sieve_of_erathostenes_if0_end:

	ADD XB, XA
	MOV RA, sieve_of_erathostenes_for2_loop
	JMP RA
sieve_of_erathostenes_for2_end:

	MOV RA, sieve_of_erathostenes_while0_loop
	JMP RA
sieve_of_erathostenes_while0_end:

	MOV RA, [BA + sieve_of_erathostenes_prime_count] ; return value
; Start of stack frame cleanup
	ADD SP, sieve_of_erathostenes_stack_size
	POP BB
	POP XB
	POP XA
	POP BA
; End of stack frame cleanup

	RET ; end of function

