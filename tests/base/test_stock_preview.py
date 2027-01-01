from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from liblathe.base.boundbox import BoundBox
from liblathe.base.point import Point
from liblathe.base.segment import Segment
from liblathe.base.stockpreview import StockPreview

SQUARE_TOOL = [Point(0, 0), Point(1, 0), Point(1, 1), Point(0, 1)]


def stock(x_max, z_max, x_min=0, z_min=0):
    return StockPreview(BoundBox(Point(x_min, z_min), Point(x_max, z_max)))


def move(x0, z0, x1, z1):
    return Segment(Point(x0, z0), Point(x1, z1))


def test_preview_snapshots_and_export():
    original = stock(10, 10)
    after = original.copy()
    after.remove_feeds([Point(0, 0), Point(2, 0), Point(2, 2), Point(0, 2)], [move(3, 3, 3, 3)])
    assert original.area == 100
    assert after.area == 96
    edges = after.edges()
    assert sum((x0 * z1 - x1 * z0) / 2 for x0, z0, x1, z1 in edges) == 96
    polygons = after.polygons()
    assert sum(sum(x0 * z1 - x1 * z0
                   for (x0, z0), (x1, z1) in zip(p, p[1:] + p[:1])) / 2
               for p in polygons) == 96
    assert all(not all((b[0] - a[0]) * (4 - a[1]) -
                      (b[1] - a[1]) * (4 - a[0]) > 0
                      for a, b in zip(p, p[1:] + p[:1])) for p in polygons)
    polygons.clear()
    assert after.area == 96


def test_preview_failed_removal_is_transactional():
    state = stock(10, 10)
    with pytest.raises(ValueError):
        state.remove_feeds([Point(0, 0), Point(2, 0), Point(2, 2), Point(0, 2)],
                           [move(3, 3, 3, 3), move(0, 0, float("nan"), 0)])
    with pytest.raises(ValueError):
        state.remove_feeds(SQUARE_TOOL, [move(3, 3, 3, 3), Segment(Point(5, 5), Point(5, 8), 0.5)])
    assert state.area == 100


def test_preview_does_not_fill_nonconvex_input():
    with pytest.raises(ValueError):
        StockPreview([Point(0, 0), Point(4, 0), Point(1, 1), Point(0, 4)])


def test_clearance_ignores_only_material_the_tool_already_touches():
    # within the gap of the start position, so only the tool's own sweep can catch it
    ridge = stock(1.04, 0.7, 1.01, 0.3)
    assert not ridge.is_clear(SQUARE_TOOL, move(0, 0, 2, 0), 0.05)
    wall = stock(0, 3, -1, -2)
    assert wall.is_clear(SQUARE_TOOL, move(0, 0, 2, 0), 0.05)


def test_axis_aligned_clipping_preserves_exact_boundaries():
    state = stock(40, 40)
    for index, (x, z) in enumerate(((2, 8), (2, 2), (5, 8)), start=1):
        state.remove_feeds(SQUARE_TOOL, [move(x, z, x, z)])
        assert state.area == 1600 - index
        assert state.uncertain_retentions == 0
        assert all(x == int(x) and z == int(z)
                   for polygon in state.polygons() for x, z in polygon)


def test_shared_preview_threaded_removals_and_readers():
    state = stock(40, 40)
    barrier = Barrier(4)

    def remove(row):
        barrier.wait()
        for column in range(10):
            x, z = 2 + 3 * column, 2 + 3 * row
            state.remove_feeds(SQUARE_TOOL, [move(x, z, x, z)])

    def read():
        barrier.wait()
        for _ in range(30):
            snapshot = state.copy()
            edges = snapshot.edges()
            assert sum((x0 * z1 - x1 * z0) / 2
                       for x0, z0, x1, z1 in edges) == pytest.approx(snapshot.area)
            assert snapshot.polygons()
            assert snapshot.uncertain_retentions == 0
            assert 1570 <= state.area <= 1600
            assert state.polygons()
            assert state.edges()
            assert state.uncertain_retentions == 0

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(remove, row) for row in range(3)]
        futures.append(executor.submit(read))
        for future in futures:
            future.result(timeout=30)
    assert state.area == 1570
