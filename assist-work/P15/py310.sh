#!/bin/bash
cd /var/tmp
exec nice -n 10 uv run --offline --no-project --python 3.10 --with-requirements /home/mercy/.cache/bot-next/vpc/requirements.txt --with pytest==9.2.0 --with cryptography==3.4.8 python "$@"
