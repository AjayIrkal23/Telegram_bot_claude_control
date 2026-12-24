"""What the agent really hands over as `addr` has a port, and vpc-root's comparison of networks then never fits."""
from vpc.root.auth.web import _network


def test_addr():
    print(_network("203.0.113.9"), _network("203.0.113.9:5000"), _network("[2001:db8::1]:5000"))
    assert _network("203.0.113.9:5000") is None
