import sys, os, re
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from stitch_panoramas import save_panorama

SOURCE_JPG = os.path.join("PANORAMA", "100_0585", "DJI_0001.JPG")
OUTPUT_SPHERE = os.path.join("OUTPUT", "_test_sphere.jpg")
OUTPUT_FLAT   = os.path.join("OUTPUT", "_test_flat.jpg")

def setup_module():
    os.makedirs("OUTPUT", exist_ok=True)

def teardown_module():
    for f in [OUTPUT_SPHERE, OUTPUT_FLAT]:
        if os.path.exists(f):
            os.remove(f)

def test_saves_file():
    img = np.ones((400, 800, 3), dtype=np.uint8) * 100
    save_panorama(img, OUTPUT_SPHERE, SOURCE_JPG, is_sphere=True)
    assert os.path.exists(OUTPUT_SPHERE)

def test_sphere_xmp_present():
    img = np.ones((400, 800, 3), dtype=np.uint8) * 100
    save_panorama(img, OUTPUT_SPHERE, SOURCE_JPG, is_sphere=True)
    with open(OUTPUT_SPHERE, "rb") as f:
        data = f.read()
    assert b"equirectangular" in data
    assert b"UsePanoramaViewer" in data
    assert b"GPano" in data

def test_flat_no_photo_sphere_xmp():
    img = np.ones((400, 800, 3), dtype=np.uint8) * 100
    save_panorama(img, OUTPUT_FLAT, SOURCE_JPG, is_sphere=False)
    with open(OUTPUT_FLAT, "rb") as f:
        data = f.read()
    assert b"equirectangular" not in data
