; Sort 10 elements of an array that is stored at address 100
; Let's try out this algorithm:
; for(i = 0; i < n - 2; i++)
; for(j = 0; j < n - 1; j++)
; swap(v[i],v[j]);

mov ra, 0     ; i
mov ba, 0x100 ; v

mov sp, 0x100 ; Stack does not interfere with our values

outer_for:
cmp ra, 8
jge program_end
mov xa, 0     ; j
mov rb, [ba+xa]
inner_for:
cmp xa, 9
jge end_inner_for
; By this point rb contains the biggest element up till this point
mov rc, [ba+xa+1]
cmp rb, rc
jge if1_greater
mov [ba+xa+], rb
mov rb, rc ; store in rb the bigger value
mov rc, end_if1 ; only works with non-imm values
jmp rc
if1_greater:
mov [ba+xa+], rc
; rb already contains the bigger value
end_if1:
mov rc, inner_for
jmp rc

end_inner_for:
mov [ba+xa], rb
inc ra
mov rc, outer_for
jmp rc



program_end:
hlt

; Data region
0x100:
0x44
0x11
0x55
0x33
0x77
0x00
0x22
0x66
0x99
0x88
