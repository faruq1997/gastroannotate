from gastroannotate.core.maskio import polygon_to_mask, rect_to_mask


def test_polygon_to_mask():
    mask = polygon_to_mask([[2, 2], [8, 2], [8, 8], [2, 8]], 12, 12)
    assert mask[5, 5]
    assert not mask[0, 0]
    assert mask.sum() > 20


def test_rect_to_mask_is_clipped():
    mask = rect_to_mask([[-5, -5], [6, 6]], 10, 10)
    assert mask[0, 0]
    assert mask[5, 5]
    assert not mask[9, 9]


def test_polygon_needs_three_points():
    assert not polygon_to_mask([[1, 1], [5, 5]], 10, 10).any()
