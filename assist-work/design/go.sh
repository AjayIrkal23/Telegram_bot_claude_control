# go.sh <n pages expected> <patterns...>
O=~/.cache/assist-work/design; n=$1; shift; cd /home/mercy/.claude/runs/20261223-virtual-pc/design2/src; node build.mjs >/dev/null || exit 1
rm -f $O/run.txt; (SHOTS=$O/shots SCRATCH=$O/m nohup node shots.mjs "$@" --measure > $O/run.txt 2>&1 &)
for i in $(seq 1 150); do [ $(grep -cE '^(ok|!!)' $O/run.txt 2>/dev/null) -ge $n ] && break; sleep 1; done; grep -vE 'overImage|^ok|vedge|^!!' $O/run.txt | cut -c1-260; grep -cE '^(ok|!!)' $O/run.txt
