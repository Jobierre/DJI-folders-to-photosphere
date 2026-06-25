import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from stitch_panoramas import stitch_flat, get_jpg_paths

def test_stitch_flat_7_photos():
    paths = get_jpg_paths(os.path.join("PANORAMA", "100_0658"))
    assert len(paths) == 7
    result = stitch_flat(paths)
    assert result is not None
    h, w = result.shape[:2]
    # Le panorama assemblé doit être plus large que les photos individuelles (2000px)
    assert w > 2000
    assert h > 0

def test_stitch_flat_returns_none_on_bad_input():
    result = stitch_flat(["inexistant.jpg"])
    assert result is None
