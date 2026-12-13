#!/bin/sh
# Answers the regression suite's git queries in a container without git. The tree hashes were recorded
# on the host with real git, and /gitexport holds an export of the pinned revision. run.sh sets ROOT.
PIN=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
case "$*" in
  "rev-parse --show-toplevel") echo "$ROOT" ;;
  "rev-parse HEAD") echo "${HEAD_REVISION:-unknown}" ;;
  "status --porcelain=v1") ;;   # only archived by check_retry_cli.py --raw, never checked
  "rev-parse $PIN:cbp2025") echo 41391822f5597dfa3b9b011041286e6a79637382 ;;
  "rev-parse 773a3bfdc48dd0144030ec2d8f9f683312fbe8ac:cbp2025") echo 35143b1a2a61353f29c9c0ee62d83441dc022798 ;;
  "show $PIN:"*) cat "/gitexport/$PIN/${2#*:}" ;;
  "-C "*" archive $PIN cbp2025") tar -C "/gitexport/$PIN" -cf - cbp2025 ;;
  *) echo "git shim: unsupported: $*" >&2; exit 1 ;;
esac
