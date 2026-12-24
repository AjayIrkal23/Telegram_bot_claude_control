#!/bin/bash
# The PC side: acceptance 1 and 2, P4's core suite on both Pythons, the skeleton, and the deliberate breakages.
P=~/.cache/assist-work/P15
cd /home/mercy/.cache/bot-next
R="uv run --no-project --python 3.10 --with-requirements vpc/requirements.txt --with pytest==9.2.0 --with cryptography==3.4.8 pytest"
$P/calm.sh vpc/.venv/bin/python -m pytest vpc/tests/test_transfer_*.py vpc/tests/test_agent_core_transfer.py vpc/tests/test_files_*.py -q -rs > $P/py312.txt 2>&1; echo "transfer and files 3.12: $?"
$P/calm.sh $R vpc/tests/test_transfer_*.py -q -p no:cacheprovider > $P/py310.txt 2>&1; echo "transfer 3.10: $?"
$P/calm.sh vpc/.venv/bin/python -m pytest vpc/tests/test_agent_core_*.py -q -rs > $P/core312.txt 2>&1; echo "core 3.12: $?"
$P/calm.sh $R vpc/tests/test_agent_core_*.py -q -p no:cacheprovider > $P/core310.txt 2>&1; echo "core 3.10: $?"
$P/calm.sh vpc/.venv/bin/python -m pytest vpc/tests/e2e/test_skeleton.py -q -rs > $P/skeleton.txt 2>&1; echo "skeleton: $?"
$P/calm.sh python3 $P/mutate.py > $P/mutate.txt 2>&1; echo "mutate: $?"
echo "ended $(date +%H:%M:%S)"
