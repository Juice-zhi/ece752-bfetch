#!/bin/sh
# Diagnostic only: a fixed executable address keeps GCC 12 ASan clear of 32-bit ASLR.
exec /usr/bin/g++ "$@" -no-pie
