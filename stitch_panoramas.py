#!/usr/bin/env python3
import argparse
import os
import re
import sys
import struct
import io
import cv2
import numpy as np
from PIL import Image

PANORAMA_DIR = "PANORAMA"
OUTPUT_DIR = "OUTPUT"
FOV_H = 82.1
FOV_V = 66.4
EQ_WIDTH = 8000
EQ_HEIGHT = 4000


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


def stitch_sphere(items: list, eq_w: int = EQ_WIDTH, eq_h: int = EQ_HEIGHT) -> "np.ndarray | None":
    """
    Assemble une sphère DJI via OpenCV Stitcher (feature matching, pas de ghosting).
    Fallback vers projection numpy si OpenCV échoue.
    items : list de tuples (path: str, pitch: float, yaw: float)
    """
    jpg_paths = [path for path, _, _ in items]
    pitches = [p for _, p, _ in items]

    images = [cv2.imread(p) for p in jpg_paths]
    images = [img for img in images if img is not None]

    if len(images) >= 2:
        stitcher = cv2.Stitcher_create(cv2.Stitcher_PANORAMA)
        status, pano = stitcher.stitch(images)
        if status == cv2.Stitcher_OK:
            result = cv2.cvtColor(pano, cv2.COLOR_BGR2RGB)
            # Placer dans canvas eq_w × eq_h selon la couverture verticale réelle
            top_px = max(0, int((90.0 - max(pitches)) / 180.0 * eq_h))
            target_h = eq_h - top_px
            resized = cv2.resize(result, (eq_w, target_h), interpolation=cv2.INTER_LANCZOS4)
            canvas = np.zeros((eq_h, eq_w, 3), dtype=np.uint8)
            canvas[top_px:top_px + resized.shape[0], :] = resized
            return canvas

    # Fallback : projection numpy (pas de feature matching, possible ghosting)
    return _stitch_sphere_numpy(items, eq_w, eq_h)


def _stitch_sphere_numpy(items: list, eq_w: int = EQ_WIDTH, eq_h: int = EQ_HEIGHT) -> np.ndarray:
    """Projection numpy équirectangulaire sans feature matching (fallback)."""
    rgb_acc = np.zeros((eq_h, eq_w, 3), dtype=np.float32)
    weight_acc = np.zeros((eq_h, eq_w), dtype=np.float32)

    for path, pitch_deg, yaw_deg in items:
        img = np.array(Image.open(path).convert("RGB"))
        rgb_w, mask = project_to_equirec(img, pitch_deg, yaw_deg,
                                          FOV_H, FOV_V, eq_w, eq_h)
        rgb_acc += rgb_w
        weight_acc += mask

    w = np.maximum(weight_acc, 1e-6)[..., np.newaxis]
    result = np.clip(rgb_acc / w, 0, 255).astype(np.uint8)
    return result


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


if __name__ == "__main__":
    main()
