#!/bin/bash
# Run a script inside a kept-open research/pw.js session (pw.js ... --keep). Usage: research/pwcmd.sh <script.js> [max_chars]
# 'research/pwcmd.sh exit' closes the session. Prints the first max_chars (default 1500) of the result.
rm -f /tmp/jh/pw.done; echo "$1" > /tmp/jh/pw.cmd
[ "$1" = exit ] && exit 0
for i in $(seq 1 600); do [ -f /tmp/jh/pw.done ] && break; sleep 1; done
head -c "${2:-1500}" "/tmp/jh/$(basename "$1" .js).out"; echo
