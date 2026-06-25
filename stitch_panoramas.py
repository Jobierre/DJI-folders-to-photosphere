#!/usr/bin/env python3
import argparse
import os
import re
import sys
import cv2
import numpy as np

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
