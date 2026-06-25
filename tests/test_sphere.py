import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from stitch_panoramas import project_to_equirec, stitch_sphere, get_jpg_paths, read_gimbal_angles

EQ_W, EQ_H = 800, 400  # Petite taille pour les tests (rapide)

def test_project_fills_center_pixel():
    """Un image centrée (pitch=0, yaw=0) doit remplir le centre du canvas."""
    img = np.ones((1500, 2000, 3), dtype=np.uint8) * 128
    rgb, mask = project_to_equirec(img, pitch_deg=0, yaw_deg=0,
                                    fov_h=82.1, fov_v=66.4,
                                    eq_w=EQ_W, eq_h=EQ_H)
    # Le centre de l'équirectangulaire (lon=0, lat=0) doit être couvert
    cx, cy = EQ_W // 2, EQ_H // 2
    assert mask[cy, cx] > 0
    assert rgb.shape == (EQ_H, EQ_W, 3)
    assert mask.shape == (EQ_H, EQ_W)

def test_project_nadir_fills_bottom():
    """Une image nadir (pitch=-90) doit remplir le bas du canvas (lat=-90°)."""
    img = np.ones((1500, 2000, 3), dtype=np.uint8) * 200
    rgb, mask = project_to_equirec(img, pitch_deg=-90, yaw_deg=0,
                                    fov_h=82.1, fov_v=66.4,
                                    eq_w=EQ_W, eq_h=EQ_H)
    # Le bas du canvas (y proche de EQ_H) doit être couvert
    assert mask[EQ_H - 5, EQ_W // 2] > 0

def test_stitch_sphere_output_shape():
    """L'assemblage de 26 photos sphère doit produire un canvas 2:1."""
    folder = os.path.join("PANORAMA", "100_0585")
    paths = get_jpg_paths(folder)
    items = []
    for p in paths:
        angles = read_gimbal_angles(p)
        if angles:
            items.append((p, angles[0], angles[1]))
    result = stitch_sphere(items, eq_w=EQ_W, eq_h=EQ_H)
    assert result.shape == (EQ_H, EQ_W, 3)
    # Le canvas ne doit pas être entièrement noir
    assert result.max() > 0
