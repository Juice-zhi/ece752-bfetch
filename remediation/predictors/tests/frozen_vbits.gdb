set confirm off
set pagination off
break *$publish
continue
# ELF 0x5259e stores object base in the shared pointer. Check the instruction and both pointers.
if $pc != $publish || *(unsigned int*)$pc != 0x006d894c || $r13 != $rbx+16
  echo setup mapping mismatch\n
  quit 2
end
eval "monitor v.info location %#lx", $pc
printf "word plus neighbor\n"
eval "monitor xb %#lx 8", $rbx+16
printf "forward path\n"
eval "monitor xb %#lx 8", $rbx+24+0x26c8
printf "call histories plus pointer\n"
eval "monitor xb %#lx 72", $rbx+24+0x2fd0
printf "all allocation validity\n"
eval "monitor get_vbits %#lx 25000", $rbx
printf "end bitmap\n"
if $tagged
  printf "mark the three measured ranges defined without changing data bytes\n"
  eval "monitor make_memory defined %#lx 4", $rbx+16
  eval "monitor make_memory defined %#lx 8", $rbx+24+0x26c8
  eval "monitor make_memory defined %#lx 64", $rbx+24+0x2fd0
end
monitor v.set vgdb-error 99999999
detach
