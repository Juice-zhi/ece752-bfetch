#!/bin/sh
# Answers recorded on the host with real git, for a container without git.
PIN=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
case "$*" in
  "rev-parse --show-toplevel") echo /proj/.worktrees/fix ;;
  "rev-parse HEAD") echo ec54ca391fe7ef34e36df5ffeffaf74f789f8993 ;;
  "rev-parse $PIN:cbp2025") echo 41391822f5597dfa3b9b011041286e6a79637382 ;;
  "rev-parse 773a3bfdc48dd0144030ec2d8f9f683312fbe8ac:cbp2025") echo 35143b1a2a61353f29c9c0ee62d83441dc022798 ;;
  "show $PIN:"*) cat "/gitexport/$PIN/${2#*:}" ;;
  "-C "*" archive $PIN cbp2025") tar -C "/gitexport/$PIN" -cf - cbp2025 ;;
  *) echo "git shim: unsupported: $*" >&2; exit 1 ;;
esac
