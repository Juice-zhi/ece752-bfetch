# x86-64 frozen v5 only. frozen_debug.sh verifies the ELF hash first.
set pagination off
set confirm off
set startup-with-shell off
set disable-randomization off
# The debugger may use private libraries. Use the ordinary host runtime for this inferior.
unset environment LD_LIBRARY_PATH
tbreak *_ZN14CBP2025_RUNLTS5setupEv+21
run
set $base = (long)&_ZN14CBP2025_RUNLTS5setupEv - 0x51d40
set $allocation = (unsigned char*)$rax
awatch -l *($allocation+17)
commands
  silent
  printf "WATCH post_pc=%#lx allocation17=%u allocation16_word=%d branch_pc=%#lx object_delta=%ld\n", $pc-$base, *($allocation+17), *(int*)($allocation+16), $r13, (unsigned char*)$rbx-$allocation
  disable 2
  continue
end
# Observe returns of the architectural predictor's internal scoring call.
break *($base+0x528f4)
commands
  silent
  printf "PRED key=%lu pc=%#lx dir=%d sum=%d path=%#lx stack0=%#lx seed=%#lx\n", $r12, $rbp, $al, *(int*)($rbx+0x3078), *(unsigned long*)($rbx+8+0x26c8), *(unsigned long*)($rbx+8+0x2fd0), *(unsigned long*)($base+0x6f160)
  continue
end
# Signed compare at resolve, before the conditional jump.
break *($base+0x50647)
commands
  silent
  printf "TRAIN key=%lu pc=%#lx first=%d twice_neighbor=%d gt=%d\n", $rbp, $r13, (int)$r11d, (int)$r14d, (int)$r11d>(int)$r14d
  continue
end
continue
