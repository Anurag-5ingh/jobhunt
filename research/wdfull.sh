#!/bin/bash
# usage: research/wdfull.sh <name> std|alt [submit]   (one-pass Workday: research/run/wd_<name>.js -> Review -> review_check [-> Submit])
cd ~/personal; S=jobhunt-portals; [ "$2" = alt ] && S=jobhunt-portals-alt; SUB=false; [ "$3" = submit ] && SUB=true
rm -f /tmp/jh/review.txt
JH_PW="$(security find-generic-password -a "$(python3 -c "import json;print(json.load(open('data/answers.json'))['personal']['email'])")" -s $S -w)" node research/pw.js research/run/wd_full.js --goto https://www.google.com --var "__wdFull={\"wd\":\"research/run/wd_$1.js\",\"submit\":$SUB}" --max 2500
