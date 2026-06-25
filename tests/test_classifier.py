import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from stitch_panoramas import classify_panorama

def test_sphere_detection():
    mode, paths, angles = classify_panorama(os.path.join("PANORAMA", "100_0585"))
    assert mode == "sphere"
    assert len(paths) == 26
    assert len(angles) == 26
    pitches = set(round(p) for p, _ in angles)
    assert len(pitches) >= 3

def test_flat_detection():
    mode, paths, angles = classify_panorama(os.path.join("PANORAMA", "100_0658"))
    assert mode == "flat"
    assert len(paths) == 7
    pitches = set(round(p) for p, _ in angles)
    assert len(pitches) == 1

def test_skip_single_photo():
    mode, paths, angles = classify_panorama(os.path.join("PANORAMA", "100_0802"))
    assert mode == "skip"
    assert paths == []
