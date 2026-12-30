"""Large arrays worked on in lots, on several threads."""

import numpy as np

from patina.core.lots import lots


def test_lots_keep_their_order():
    a = np.arange(1000)
    assert [len(x) for x in lots(lambda q: a[q], 1000, 300)] == [300, 300, 300, 100]
    assert (np.concatenate(lots(lambda q: a[q] * 2, 1000, 7)) == a * 2).all() and lots(lambda q: q, 0, 5) == []
