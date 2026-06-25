# DJI Panorama Reconstruction — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produire un JPG assemblé par dossier panorama DJI Mini 3, avec métadonnées XMP Photo Sphere pour les sphères 360°, prêt à importer dans Immich.

**Architecture:** Script Python unique `stitch_panoramas.py`. Lit les angles gimbal (pitch/yaw) depuis les XMP de chaque photo pour détecter le mode automatiquement. Utilise OpenCV Stitcher pour les panoramas plats (1 pitch distinct) et une projection numpy rectilinéaire→équirectangulaire pour les sphères (≥3 pitches distincts).

**Tech Stack:** Python 3.10+, opencv-python, Pillow, numpy

## Global Constraints

- Ne traiter que les fichiers `.JPG` (ignorer les `.DNG`)
- Dossier source : `PANORAMA/` (relatif au répertoire courant du script)
- Dossier sortie : `OUTPUT/` (créé automatiquement)
- Nommage sortie : dossier `100_YYYY` → `OUTPUT/DJI_YYYY.jpg`
- Skip si OUTPUT existe déjà, sauf flag `--force`
- FOV DJI Mini 3 : 82.1° horizontal × 66.4° vertical
- Taille canvas équirectangulaire sphère : 8000×4000 px
- Tests avec pytest sur les vrais fichiers DJI présents dans `PANORAMA/`

---

## Structure des fichiers

```
immich_panorama/
  stitch_panoramas.py     ← script unique, toute la logique
  requirements.txt        ← dépendances pip
  tests/
    test_xmp_reader.py    ← Task 2
    test_classifier.py    ← Task 2
    test_flat_stitcher.py ← Task 3
    test_sphere.py        ← Task 4
    test_metadata.py      ← Task 5
    test_main.py          ← Task 6
  OUTPUT/                 ← créé à l'exécution
```

---

## Task 1 : Scaffold — requirements.txt + squelette CLI

**Files:**
- Create: `requirements.txt`
- Create: `stitch_panoramas.py`

**Interfaces:**
- Produit: `main()`, constante `PANORAMA_DIR`, `OUTPUT_DIR`, `folder_to_output_name(folder_name) -> str`

- [ ] **Step 1 : Créer requirements.txt**

```
opencv-python
Pillow
numpy
```

- [ ] **Step 2 : Installer les dépendances**

```bash
pip install -r requirements.txt
```

Attendu : pas d'erreur, les 3 packages installés.

- [ ] **Step 3 : Créer stitch_panoramas.py avec CLI et helper de nommage**

```python
#!/usr/bin/env python3
import argparse
import os
import sys

PANORAMA_DIR = "PANORAMA"
OUTPUT_DIR = "OUTPUT"
FOV_H = 82.1
FOV_V = 66.4
EQ_WIDTH = 8000
EQ_HEIGHT = 4000


def folder_to_output_name(folder_name: str) -> str:
    # "100_0585" -> "DJI_0585.jpg"
    number = folder_name.split("_", 1)[1]
    return f"DJI_{number}.jpg"


def get_jpg_paths(folder_path: str) -> list:
    files = sorted(f for f in os.listdir(folder_path) if f.upper().endswith(".JPG"))
    return [os.path.join(folder_path, f) for f in files]


def main():
    parser = argparse.ArgumentParser(description="Assemble DJI Mini 3 panoramas")
    parser.add_argument("--dry-run", action="store_true", help="Lister les actions sans rien produire")
    parser.add_argument("--force", action="store_true", help="Écraser les fichiers OUTPUT existants")
    parser.add_argument("--preview", metavar="FOLDER", help="Traiter un seul dossier (ex: 100_0585)")
    args = parser.parse_args()

    if not os.path.isdir(PANORAMA_DIR):
        print(f"Erreur: dossier '{PANORAMA_DIR}' introuvable.", file=sys.stderr)
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    folders = sorted(d for d in os.listdir(PANORAMA_DIR)
                     if os.path.isdir(os.path.join(PANORAMA_DIR, d)))

    if args.preview:
        folders = [args.preview]

    total = len(folders)
    for i, folder_name in enumerate(folders, 1):
        folder_path = os.path.join(PANORAMA_DIR, folder_name)
        output_name = folder_to_output_name(folder_name)
        output_path = os.path.join(OUTPUT_DIR, output_name)

        prefix = f"[{i}/{total}] {folder_name}"

        if not args.force and os.path.exists(output_path):
            print(f"{prefix} → SKIP (déjà existant, utilise --force pour écraser)")
            continue

        process_folder(folder_path, output_path, folder_name, prefix, dry_run=args.dry_run)


def process_folder(folder_path, output_path, folder_name, prefix, dry_run):
    # Sera implémenté en Task 6
    print(f"{prefix} → (à implémenter)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4 : Vérifier que le CLI fonctionne**

```bash
python stitch_panoramas.py --dry-run
```

Attendu : liste les 18 dossiers avec `→ (à implémenter)`, pas de crash.

```bash
python stitch_panoramas.py --help
```

Attendu : affiche l'aide avec `--dry-run`, `--force`, `--preview`.

- [ ] **Step 5 : Commit**

```bash
git add requirements.txt stitch_panoramas.py
git commit -m "feat: scaffold CLI et structure de base"
```

---

## Task 2 : Lecteur XMP + classificateur de panorama

**Files:**
- Modify: `stitch_panoramas.py` (ajouter `read_gimbal_angles`, `classify_panorama`)
- Create: `tests/test_xmp_reader.py`
- Create: `tests/test_classifier.py`

**Interfaces:**
- Consomme: `get_jpg_paths(folder_path)`
- Produit:
  - `read_gimbal_angles(jpg_path: str) -> tuple[float, float] | None` — retourne `(pitch_deg, yaw_deg)` ou `None` si XMP absent
  - `classify_panorama(folder_path: str) -> tuple[str, list, list]` — retourne `(mode, jpg_paths, angles)` où `mode` ∈ `{'flat', 'sphere', 'skip'}`, `angles` est une liste de `(pitch, yaw)` par photo

- [ ] **Step 1 : Écrire le test pour read_gimbal_angles**

Créer `tests/test_xmp_reader.py` :

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from stitch_panoramas import read_gimbal_angles

SAMPLE_JPG = os.path.join("PANORAMA", "100_0585", "DJI_0001.JPG")

def test_reads_pitch_and_yaw():
    result = read_gimbal_angles(SAMPLE_JPG)
    assert result is not None
    pitch, yaw = result
    assert abs(pitch - (-0.16)) < 0.5   # environ -0.16°
    assert abs(yaw - 129.21) < 0.5      # environ +129.21°

def test_returns_none_on_missing_file():
    result = read_gimbal_angles("PANORAMA/inexistant.JPG")
    assert result is None
```

- [ ] **Step 2 : Lancer le test pour confirmer l'échec**

```bash
pytest tests/test_xmp_reader.py -v
```

Attendu : FAILED (ImportError ou AttributeError — fonction pas encore définie)

- [ ] **Step 3 : Implémenter read_gimbal_angles dans stitch_panoramas.py**

Ajouter après les constantes :

```python
import re


def read_gimbal_angles(jpg_path: str):
    """Lit GimbalPitchDegree et GimbalYawDegree depuis les XMP DJI embeddés."""
    try:
        with open(jpg_path, "rb") as f:
            data = f.read()
    except OSError:
        return None

    start = data.find(b"<x:xmpmeta")
    end = data.find(b"</x:xmpmeta>")
    if start == -1 or end == -1:
        return None

    xmp = data[start:end + 12].decode("utf-8", errors="replace")

    pitch_m = re.search(r"GimbalPitchDegree[^<\"]*[=\">]([+-]?\d+\.?\d*)", xmp)
    yaw_m = re.search(r"GimbalYawDegree[^<\"]*[=\">]([+-]?\d+\.?\d*)", xmp)

    if pitch_m is None or yaw_m is None:
        return None

    return float(pitch_m.group(1)), float(yaw_m.group(1))
```

- [ ] **Step 4 : Lancer le test pour confirmer qu'il passe**

```bash
pytest tests/test_xmp_reader.py -v
```

Attendu : PASSED pour les deux tests.

- [ ] **Step 5 : Écrire le test pour classify_panorama**

Créer `tests/test_classifier.py` :

```python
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
```

- [ ] **Step 6 : Lancer le test pour confirmer l'échec**

```bash
pytest tests/test_classifier.py -v
```

Attendu : FAILED (fonction pas encore définie)

- [ ] **Step 7 : Implémenter classify_panorama dans stitch_panoramas.py**

Ajouter après `read_gimbal_angles` :

```python
def classify_panorama(folder_path: str):
    """
    Retourne (mode, jpg_paths, angles).
    mode = 'skip' si 1 seule photo JPG.
    mode = 'flat' si tous les pitches sont dans ±5° d'un même niveau.
    mode = 'sphere' si ≥3 niveaux de pitch distincts (arrondi à 5°).
    """
    jpg_paths = get_jpg_paths(folder_path)

    if len(jpg_paths) <= 1:
        return "skip", [], []

    angles = []
    for path in jpg_paths:
        result = read_gimbal_angles(path)
        if result is None:
            # Fallback : si XMP manquant, on ne peut pas classifier → flat par défaut
            return "flat", jpg_paths, []
        angles.append(result)

    pitch_buckets = set(round(p / 5) * 5 for p, _ in angles)

    if len(pitch_buckets) >= 3:
        return "sphere", jpg_paths, angles
    else:
        return "flat", jpg_paths, angles
```

- [ ] **Step 8 : Lancer les tests pour confirmer qu'ils passent**

```bash
pytest tests/test_xmp_reader.py tests/test_classifier.py -v
```

Attendu : PASSED pour les 5 tests.

- [ ] **Step 9 : Commit**

```bash
git add stitch_panoramas.py tests/test_xmp_reader.py tests/test_classifier.py
git commit -m "feat: lecteur XMP angles gimbal et classification flat/sphere"
```

---

## Task 3 : Stitcher panorama plat (OpenCV)

**Files:**
- Modify: `stitch_panoramas.py` (ajouter `stitch_flat`)
- Create: `tests/test_flat_stitcher.py`

**Interfaces:**
- Consomme: `jpg_paths: list[str]` (au moins 2)
- Produit: `stitch_flat(jpg_paths: list[str]) -> np.ndarray | None` — image assemblée en RGB, ou `None` si OpenCV échoue

- [ ] **Step 1 : Écrire le test**

Créer `tests/test_flat_stitcher.py` :

```python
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
```

- [ ] **Step 2 : Lancer le test pour confirmer l'échec**

```bash
pytest tests/test_flat_stitcher.py -v
```

Attendu : FAILED

- [ ] **Step 3 : Implémenter stitch_flat dans stitch_panoramas.py**

Ajouter après `classify_panorama` :

```python
import cv2
import numpy as np


def stitch_flat(jpg_paths: list) -> "np.ndarray | None":
    """Assemble des photos en panorama plat via OpenCV Stitcher."""
    images = []
    for path in jpg_paths:
        img = cv2.imread(path)
        if img is None:
            return None
        images.append(img)

    if len(images) < 2:
        return None

    stitcher = cv2.Stitcher_create(cv2.Stitcher_PANORAMA)
    status, pano = stitcher.stitch(images)

    if status != cv2.Stitcher_OK:
        return None

    # Convertir BGR → RGB pour cohérence avec le reste du pipeline
    return cv2.cvtColor(pano, cv2.COLOR_BGR2RGB)
```

- [ ] **Step 4 : Lancer les tests**

```bash
pytest tests/test_flat_stitcher.py -v
```

Attendu : PASSED. (Ce test peut prendre 10-30 secondes — OpenCV fait du feature matching)

- [ ] **Step 5 : Commit**

```bash
git add stitch_panoramas.py tests/test_flat_stitcher.py
git commit -m "feat: stitching panorama plat via OpenCV"
```

---

## Task 4 : Stitcher sphère 360° (projection numpy)

**Files:**
- Modify: `stitch_panoramas.py` (ajouter `project_to_equirec`, `stitch_sphere`)
- Create: `tests/test_sphere.py`

**Interfaces:**
- Consomme: `items: list[tuple[str, float, float]]` — liste de `(jpg_path, pitch_deg, yaw_deg)`
- Produit:
  - `project_to_equirec(img_arr, pitch_deg, yaw_deg, fov_h, fov_v, eq_w, eq_h) -> tuple[np.ndarray, np.ndarray]` — retourne `(rgb_weighted, weight_mask)` de forme `(eq_h, eq_w, 3)` et `(eq_h, eq_w)`
  - `stitch_sphere(items, eq_w, eq_h) -> np.ndarray` — image équirectangulaire RGB finale

- [ ] **Step 1 : Écrire les tests**

Créer `tests/test_sphere.py` :

```python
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
```

- [ ] **Step 2 : Lancer les tests pour confirmer l'échec**

```bash
pytest tests/test_sphere.py -v
```

Attendu : FAILED

- [ ] **Step 3 : Implémenter project_to_equirec dans stitch_panoramas.py**

```python
def project_to_equirec(img_arr: np.ndarray,
                        pitch_deg: float, yaw_deg: float,
                        fov_h: float, fov_v: float,
                        eq_w: int, eq_h: int):
    """
    Projette une image rectilinéaire sur un canvas équirectangulaire.
    
    Système de coordonnées monde : X=Est, Y=Nord, Z=Haut.
    Yaw DJI : cap compas (0°=Nord, 90°=Est, -90°=Ouest).
    Pitch DJI : 0°=horizontal, -90°=nadir, +90°=zénith.
    
    Retourne (rgb_weighted, weight_mask).
    """
    H_img, W_img = img_arr.shape[:2]
    f_x = (W_img / 2) / np.tan(np.radians(fov_h / 2))
    f_y = (H_img / 2) / np.tan(np.radians(fov_v / 2))

    yaw_rad = np.radians(yaw_deg)
    pitch_rad = np.radians(pitch_deg)

    # Grille équirectangulaire → angles sphériques monde
    xs = np.arange(eq_w)
    ys = np.arange(eq_h)
    XX, YY = np.meshgrid(xs, ys)

    lon = (XX / eq_w) * 2 * np.pi - np.pi          # -π à +π
    lat = np.pi / 2 - (YY / eq_h) * np.pi          # +π/2 à -π/2

    # Vecteur monde unitaire (X=Est, Y=Nord, Z=Haut)
    Xw = np.cos(lat) * np.sin(lon)
    Yw = np.cos(lat) * np.cos(lon)
    Zw = np.sin(lat)

    # Axe de visée de la caméra dans le repère monde
    Fz = np.array([
        np.cos(pitch_rad) * np.sin(yaw_rad),
        np.cos(pitch_rad) * np.cos(yaw_rad),
        np.sin(pitch_rad)
    ])

    # Axe droite caméra (Fz × Z_monde, normalisé)
    world_up = np.array([0.0, 0.0, 1.0])
    Fx = np.cross(Fz, world_up)
    norm = np.linalg.norm(Fx)
    if norm < 1e-6:
        # Caméra pointing exactement vers le zénith ou nadir : axe arbitraire
        Fx = np.array([1.0, 0.0, 0.0])
    else:
        Fx = Fx / norm

    # Axe bas caméra (Fz × Fx → Y caméra pointe vers le bas en convention image)
    Fy = np.cross(Fz, Fx)

    # Projection monde → repère caméra
    Xc = Xw * Fx[0] + Yw * Fx[1] + Zw * Fx[2]   # droite
    Yc = Xw * Fy[0] + Yw * Fy[1] + Zw * Fy[2]   # bas
    Zc = Xw * Fz[0] + Yw * Fz[1] + Zw * Fz[2]   # avant

    valid = Zc > 1e-6

    x_img = np.where(valid, f_x * Xc / Zc + W_img / 2, -1.0)
    y_img = np.where(valid, f_y * Yc / Zc + H_img / 2, -1.0)

    in_bounds = (valid
                 & (x_img >= 0) & (x_img < W_img - 1)
                 & (y_img >= 0) & (y_img < H_img - 1))

    # Interpolation bilinéaire
    x0 = np.clip(np.floor(x_img).astype(np.int32), 0, W_img - 1)
    x1 = np.clip(x0 + 1, 0, W_img - 1)
    y0 = np.clip(np.floor(y_img).astype(np.int32), 0, H_img - 1)
    y1 = np.clip(y0 + 1, 0, H_img - 1)

    wx = (x_img - np.floor(x_img))[..., np.newaxis]
    wy = (y_img - np.floor(y_img))[..., np.newaxis]

    ib = in_bounds
    c00 = img_arr[y0[ib], x0[ib]].astype(np.float32)
    c10 = img_arr[y0[ib], x1[ib]].astype(np.float32)
    c01 = img_arr[y1[ib], x0[ib]].astype(np.float32)
    c11 = img_arr[y1[ib], x1[ib]].astype(np.float32)

    interp = (c00 * (1 - wx[ib]) * (1 - wy[ib])
              + c10 * wx[ib] * (1 - wy[ib])
              + c01 * (1 - wx[ib]) * wy[ib]
              + c11 * wx[ib] * wy[ib])

    # Poids : cosinus depuis le centre (fusion douce sur les chevauchements)
    cx_norm = (x_img[ib] - W_img / 2) / (W_img / 2)
    cy_norm = (y_img[ib] - H_img / 2) / (H_img / 2)
    weight = (np.cos(cx_norm * np.pi / 2) * np.cos(cy_norm * np.pi / 2))
    weight = np.maximum(weight, 0)

    rgb_out = np.zeros((eq_h, eq_w, 3), dtype=np.float32)
    mask_out = np.zeros((eq_h, eq_w), dtype=np.float32)

    rgb_out[ib] = interp * weight[..., np.newaxis]
    mask_out[ib] = weight

    return rgb_out, mask_out
```

- [ ] **Step 4 : Implémenter stitch_sphere dans stitch_panoramas.py**

```python
def stitch_sphere(items: list, eq_w: int = EQ_WIDTH, eq_h: int = EQ_HEIGHT) -> np.ndarray:
    """
    Assemble une liste de (jpg_path, pitch_deg, yaw_deg) en image équirectangulaire.
    items : list de tuples (path: str, pitch: float, yaw: float)
    """
    rgb_acc = np.zeros((eq_h, eq_w, 3), dtype=np.float32)
    weight_acc = np.zeros((eq_h, eq_w), dtype=np.float32)

    for path, pitch_deg, yaw_deg in items:
        img = np.array(__import__("PIL.Image", fromlist=["Image"]).Image.open(path).convert("RGB"))
        rgb_w, mask = project_to_equirec(img, pitch_deg, yaw_deg,
                                          FOV_H, FOV_V, eq_w, eq_h)
        rgb_acc += rgb_w
        weight_acc += mask

    # Division sécurisée (éviter division par zéro)
    w = np.maximum(weight_acc, 1e-6)[..., np.newaxis]
    result = np.clip(rgb_acc / w, 0, 255).astype(np.uint8)
    return result
```

Remplacer l'import dans `stitch_sphere` par un import propre en tête de fichier. Ajouter en haut de `stitch_panoramas.py` :

```python
from PIL import Image
```

Et réécrire la ligne img dans stitch_sphere :

```python
        img = np.array(Image.open(path).convert("RGB"))
```

- [ ] **Step 5 : Lancer les tests**

```bash
pytest tests/test_sphere.py -v
```

Attendu : PASSED pour les 3 tests. (test_stitch_sphere_output_shape peut prendre 1-2 minutes)

- [ ] **Step 6 : Commit**

```bash
git add stitch_panoramas.py tests/test_sphere.py
git commit -m "feat: projection equirectangulaire numpy pour spheres 360"
```

---

## Task 5 : Sauvegarde avec métadonnées (EXIF + XMP Photo Sphere)

**Files:**
- Modify: `stitch_panoramas.py` (ajouter `save_panorama`)
- Create: `tests/test_metadata.py`

**Interfaces:**
- Consomme: `img_arr: np.ndarray` (RGB), `output_path: str`, `source_jpg: str`, `is_sphere: bool`
- Produit: `save_panorama(img_arr, output_path, source_jpg, is_sphere)` — écrit le fichier JPG avec EXIF de base et XMP Photo Sphere si sphère

- [ ] **Step 1 : Écrire les tests**

Créer `tests/test_metadata.py` :

```python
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
```

- [ ] **Step 2 : Lancer les tests pour confirmer l'échec**

```bash
pytest tests/test_metadata.py -v
```

Attendu : FAILED

- [ ] **Step 3 : Implémenter save_panorama dans stitch_panoramas.py**

Ajouter les imports en tête :

```python
import struct
import io
```

Puis la fonction :

```python
def _build_photo_sphere_xmp(width: int, height: int) -> bytes:
    xmp = (
        '<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" '
        'xmlns:GPano="http://ns.google.com/photos/1.0/panorama/">'
        '<GPano:UsePanoramaViewer>True</GPano:UsePanoramaViewer>'
        '<GPano:ProjectionType>equirectangular</GPano:ProjectionType>'
        f'<GPano:FullPanoWidthPixels>{width}</GPano:FullPanoWidthPixels>'
        f'<GPano:FullPanoHeightPixels>{height}</GPano:FullPanoHeightPixels>'
        f'<GPano:CroppedAreaImageWidthPixels>{width}</GPano:CroppedAreaImageWidthPixels>'
        f'<GPano:CroppedAreaImageHeightPixels>{height}</GPano:CroppedAreaImageHeightPixels>'
        '<GPano:CroppedAreaLeftPixels>0</GPano:CroppedAreaLeftPixels>'
        '<GPano:CroppedAreaTopPixels>0</GPano:CroppedAreaTopPixels>'
        '</rdf:Description>'
        '</rdf:RDF>'
        '</x:xmpmeta>'
        '<?xpacket end="w"?>'
    ).encode("utf-8")
    return xmp


def _inject_xmp_into_jpeg(jpeg_bytes: bytes, xmp_data: bytes) -> bytes:
    """Insère un segment APP1 XMP après le marqueur SOI (0xFFD8) du JPEG."""
    namespace = b"http://ns.adobe.com/xap/1.0/\x00"
    payload = namespace + xmp_data
    # Longueur APP1 = 2 octets longueur (inclus) + payload
    length = len(payload) + 2
    app1 = b"\xff\xe1" + struct.pack(">H", length) + payload
    # Insérer après SOI (2 premiers octets)
    return jpeg_bytes[:2] + app1 + jpeg_bytes[2:]


def save_panorama(img_arr: np.ndarray, output_path: str,
                  source_jpg: str, is_sphere: bool):
    """
    Sauvegarde img_arr (RGB numpy) en JPEG.
    Copie date + GPS depuis source_jpg.
    Si is_sphere=True, injecte XMP Google Photo Sphere.
    """
    from PIL import Image as PILImage
    import piexif

    pil_img = PILImage.fromarray(img_arr, "RGB")
    W, H = pil_img.size

    # Copier EXIF de base depuis la source (date, GPS, make/model)
    try:
        src = PILImage.open(source_jpg)
        exif_bytes = src.info.get("exif", b"")
        if exif_bytes:
            exif_dict = piexif.load(exif_bytes)
            # Garder seulement 0th (make/model/date) et GPS
            clean = {
                "0th": {k: v for k, v in exif_dict.get("0th", {}).items()
                        if k in (271, 272, 306)},  # Make, Model, DateTime
                "Exif": {k: v for k, v in exif_dict.get("Exif", {}).items()
                         if k in (36867, 36868)},  # DateTimeOriginal, DateTimeDigitized
                "GPS": exif_dict.get("GPS", {}),
                "1st": {},
                "thumbnail": None,
            }
            exif_bytes = piexif.dump(clean)
        else:
            exif_bytes = b""
    except Exception:
        exif_bytes = b""

    # Sauvegarder en mémoire
    buf = io.BytesIO()
    save_kwargs = {"format": "JPEG", "quality": 92}
    if exif_bytes:
        save_kwargs["exif"] = exif_bytes
    pil_img.save(buf, **save_kwargs)
    jpeg_bytes = buf.getvalue()

    # Injecter XMP Photo Sphere si sphère
    if is_sphere:
        xmp_data = _build_photo_sphere_xmp(W, H)
        jpeg_bytes = _inject_xmp_into_jpeg(jpeg_bytes, xmp_data)

    with open(output_path, "wb") as f:
        f.write(jpeg_bytes)
```

Ajouter `piexif` à `requirements.txt` :

```
opencv-python
Pillow
numpy
piexif
```

Installer : `pip install piexif`

- [ ] **Step 4 : Lancer les tests**

```bash
pytest tests/test_metadata.py -v
```

Attendu : PASSED pour les 3 tests.

- [ ] **Step 5 : Commit**

```bash
git add stitch_panoramas.py requirements.txt tests/test_metadata.py
git commit -m "feat: sauvegarde JPEG avec EXIF et XMP Photo Sphere"
```

---

## Task 6 : Boucle batch principale

**Files:**
- Modify: `stitch_panoramas.py` (implémenter `process_folder`, finaliser `main`)
- Create: `tests/test_main.py`

**Interfaces:**
- Consomme: toutes les fonctions des tasks précédentes
- Produit: comportement complet du CLI

- [ ] **Step 1 : Écrire les tests**

Créer `tests/test_main.py` :

```python
import sys, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

def run_script(*args):
    result = subprocess.run(
        [sys.executable, "stitch_panoramas.py"] + list(args),
        capture_output=True, text=True
    )
    return result

def test_dry_run_lists_folders():
    r = run_script("--dry-run")
    assert r.returncode == 0
    # Doit mentionner les dossiers valides (pas les singles)
    assert "100_0585" in r.stdout
    assert "100_0658" in r.stdout

def test_dry_run_skips_singles():
    r = run_script("--dry-run")
    # Les singles doivent apparaître comme SKIP
    assert "100_0802" in r.stdout
    assert "SKIP" in r.stdout

def test_preview_single_folder():
    r = run_script("--preview", "100_0658")
    assert r.returncode == 0
    # Doit produire le fichier de sortie
    assert os.path.exists(os.path.join("OUTPUT", "DJI_0658.jpg"))
```

- [ ] **Step 2 : Lancer les tests pour confirmer l'échec**

```bash
pytest tests/test_main.py::test_dry_run_lists_folders tests/test_main.py::test_dry_run_skips_singles -v
```

Attendu : FAILED (--dry-run ne liste rien d'utile)

- [ ] **Step 3 : Implémenter process_folder dans stitch_panoramas.py**

Remplacer le stub `process_folder` par :

```python
def process_folder(folder_path, output_path, folder_name, prefix, dry_run):
    mode, jpg_paths, angles = classify_panorama(folder_path)

    if mode == "skip":
        print(f"{prefix} → SKIP (photo unique)")
        return

    if dry_run:
        print(f"{prefix} → {mode} ({len(jpg_paths)} photos) → {output_path} [DRY-RUN]")
        return

    print(f"{prefix} → {mode} ({len(jpg_paths)} photos)...", end=" ", flush=True)

    try:
        if mode == "flat":
            result = stitch_flat(jpg_paths)
            is_sphere = False
        else:  # sphere
            items = list(zip(jpg_paths, [p for p, _ in angles], [y for _, y in angles]))
            result = stitch_sphere(items)
            is_sphere = True

        if result is None:
            print(f"✗ ERREUR: assemblage échoué")
            return

        save_panorama(result, output_path, jpg_paths[0], is_sphere=is_sphere)
        print(f"✓ {os.path.basename(output_path)}")

    except Exception as e:
        print(f"✗ ERREUR: {e}")
```

- [ ] **Step 4 : Lancer les tests dry-run**

```bash
pytest tests/test_main.py::test_dry_run_lists_folders tests/test_main.py::test_dry_run_skips_singles -v
```

Attendu : PASSED.

- [ ] **Step 5 : Lancer le test preview (peut prendre ~30 secondes)**

```bash
pytest tests/test_main.py::test_preview_single_folder -v
```

Attendu : PASSED, et `OUTPUT/DJI_0658.jpg` créé.

- [ ] **Step 6 : Vérifier visuellement**

```bash
open OUTPUT/DJI_0658.jpg
```

Attendu : panorama horizontal assemblé s'ouvre dans Aperçu.

- [ ] **Step 7 : Test manuel du pipeline complet (toutes les sphères)**

```bash
python stitch_panoramas.py --preview 100_0585
open OUTPUT/DJI_0585.jpg
```

Attendu : sphère 360° équirectangulaire (ratio ~2:1) s'ouvre. Vérifier dans Aperçu que l'image est cohérente.

- [ ] **Step 8 : Lancer le batch complet**

```bash
python stitch_panoramas.py
```

Attendu : tous les dossiers traités, 16 fichiers produits dans `OUTPUT/` (les 2 singles skippés).

- [ ] **Step 9 : Lancer tous les tests**

```bash
pytest tests/ -v
```

Attendu : tous les tests PASSED.

- [ ] **Step 10 : Commit final**

```bash
git add stitch_panoramas.py tests/test_main.py
git commit -m "feat: boucle batch complete avec dry-run, force, preview"
```
