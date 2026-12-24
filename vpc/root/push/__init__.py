"""Notifications on a phone or computer whose app is closed (contracts 19). vpc-root encrypts them for the browser,
signs them with a key of this PC and posts them to the push service of the browser's maker: no account, no library.

crypto.py  encryption and signature        address.py  the four services that may be called, and no other
message.py what the browser gets           sender.py   one request
subs.py    who wants what (devices.json)   pusher.py   core.push: whom to tell, when again, when not"""
