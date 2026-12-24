#!/bin/bash
cd /home/mercy/.cache/bot-next
exec nice -n 10 uv run --offline --no-project --python 3.10 --with-requirements vpc/requirements.txt --with pytest==9.2.0 --with cryptography==3.4.8 pytest -q -p no:cacheprovider "$@"
