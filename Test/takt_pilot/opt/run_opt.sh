#!/bin/bash
# usage: run_opt.sh <name> <task text>  ; measures wall + python pytest gate
n=$1; shift
rm -rf $n; mkdir -p $n/.takt/workflows; cd $n
cp ../fast-flow.yaml .takt/workflows/fast-flow.yaml
printf 'observability:\n  enabled: true\n  usage_events_phase: true\n' > .takt/config.yaml
git init -q . && git -c user.email=a@b -c user.name=t commit -q --allow-empty -m init
s=$(date +%s.%N)
npx --prefix ../.. takt --pipeline --skip-git -q -w fast-flow --provider claude-headless --model haiku -t "$*" > ../$n.log 2>&1
m=$(date +%s.%N)
/d/shorts-maker/studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider > ../$n.pytest.txt 2>&1; rc=$?
e=$(date +%s.%N)
python -c "print('$n takt=%.1f pytest=%.1f rc=%d'%($m-$s,$e-$m,$rc))" | tee ../$n.time
