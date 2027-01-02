"""`Places` (contracts 29, lines 4 and 7): `fits` says what `take` would do, and cuts nothing."""
from vpc.agent.places import Places


class Silent:
    silent, cuts = True, 0

    def cut(self):
        self.cuts += 1


def test_fits_says_what_take_would_do_and_cuts_nothing():
    places, ws = Places(2), Silent()
    places.take("a", 3).ws = ws
    places.take("b", 3)                                                 # still on its way: it cannot be cut
    places.take("b", 3)
    nobody = lambda house: False
    assert not places.fits("b", 4) and places.take("b", 4) is None       # its house has its two
    assert places.fits("c", 4, nobody)                                   # a place is free
    assert not places.fits("c", 3, nobody) and places.take("c", 3, nobody) is None and not ws.cuts
    assert places.fits("c", 3) and not ws.cuts                          # one could make room
    assert places.take("c", 3) and ws.cuts == 1
    assert not places.fits("d", 3)                                      # no silent one is left
