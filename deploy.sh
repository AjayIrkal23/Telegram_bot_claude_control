#!/usr/bin/env bash
# Nothing is deployed from this folder any more: the bot of a PC that is set up runs from /opt/vpc and is changed by the package.
# It says what to do instead and touches nothing. VPC_SETUP is for the test.
if [ -e "${VPC_SETUP:-/etc/vpc/setup.json}" ]; then
  echo "The bot of this PC runs from /opt/vpc: this folder changes nothing there, and nothing was touched."
  echo "To bring a change: on each PC, sudo apt install ./docketrun-assist_<build>_amd64.deb (back to the version before: sudo vpc setup --back)."
else
  echo "The bot is no longer copied to another PC over ssh, and nothing was touched."
  echo "On each PC: set up Docketrun Assist with its package (install.sh). A bot that still runs from this folder: sudo systemctl restart claude-rc-bot."
fi
exit 1
