; How can we add 2 64 bit numbers to get another 64 bit number? We have to use flags to our advantage
; Code section

mov ba, a
mov xa, 0
mov bb, b
mov xb, 0
mov sp, 0x100
mov ra, [ba+xa+]
mov rb, [bb+xb+]
add ra, rb
push ra
mov ra, [ba+xa+]
mov rb, [bb+xb+]
adc ra, rb
push ra
mov ra, [ba+xa+]
mov rb, [bb+xb+]
adc ra, rb
push ra
mov ra, [ba+xa+]
mov rb, [bb+xb+]
adc ra, rb
push ra

mov ba, c
pop [ba+xa-]
pop [ba+xa-]
pop [ba+xa-]
pop [ba+xa-]

hlt
; Data section
0x100:
a: ; little endian vs big endian? ff4411651235f13d + 8236773212562256
0xf13d 
0x1235
0x1165
0xff44
b:
0x2256
0x1256
0x7732
0x8236
c:
0x0
0x0
0x0
0x0
