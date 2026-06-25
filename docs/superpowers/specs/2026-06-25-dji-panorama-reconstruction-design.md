# Design — Reconstruction des panoramas DJI Mini 3

**Date :** 2026-06-25  
**Projet :** immich_panorama  
**Matériel :** DJI Mini 3 (FC7303)

---

## Contexte

Le DJI Mini 3 capture les panoramas en prenant plusieurs photos individuelles (JPG + optionnellement DNG), regroupées dans des sous-dossiers `PANORAMA/100_XXXX/`. Les fichiers HTML présents dans `HTML/` sont de simples redirections vers ces dossiers — ils ne contiennent pas d'image assemblée.

L'objectif est de produire une image JPG par panorama, prête à importer dans Immich, avec les métadonnées correctes pour l'affichage interactif 360°.

### Structure source

```
immich_panorama/
  HTML/
    DJI_0585.html        ← simple redirect, ignoré
  PANORAMA/
    100_0585/            ← 26 JPG → sphère 360°
    100_0586/            ← 9 JPG  → panorama plat
    100_0802/            ← 1 JPG + 1 DNG → photo unique, ignorée
    ...
```

### Panoramas présents (JPG uniquement)

| Dossier | JPG | Pitches | Mode détecté |
|---------|-----|---------|--------------|
| 100_0585 | 26 | 5 niveaux | sphère 360° |
| 100_0586 | 9  | 1 niveau  | panorama plat |
| 100_0644 | 26 | 5 niveaux | sphère 360° |
| 100_0645 | 9  | 1 niveau  | panorama plat |
| 100_0657 | 9  | 1 niveau  | panorama plat |
| 100_0658 | 7  | 1 niveau  | panorama plat |
| 100_0679 | 9  | 1 niveau  | panorama plat |
| 100_0680 | 7  | 1 niveau  | panorama plat |
| 100_0748 | 26 | 5 niveaux | sphère 360° |
| 100_0749 | 18 | à vérifier | détection auto |
| 100_0760 | 14 | à vérifier | détection auto |
| 100_0761 | 14 | à vérifier | détection auto |
| 100_0767 | 26 + 26 DNG | 5 niveaux | sphère 360° |
| 100_0768 | 18 | à vérifier | détection auto |
| 100_0769 | 18 | à vérifier | détection auto |
| 100_0802 | 1 + 1 DNG | — | SKIP (photo unique) |
| 100_0803 | 1 + 1 DNG | — | SKIP (photo unique) |
| 100_0825 | 26 + 26 DNG | 5 niveaux | sphère 360° |

---

## Architecture

**Un script Python unique** `stitch_panoramas.py` avec `requirements.txt`.

```
immich_panorama/
  stitch_panoramas.py
  requirements.txt
  OUTPUT/
    DJI_0585.jpg    ← sphère 360° avec XMP Photo Sphere
    DJI_0586.jpg    ← panorama plat
    ...
```

### Détection automatique du mode

Les métadonnées XMP de chaque photo DJI contiennent `GimbalPitchDegree` et `GimbalYawDegree` — les angles réels de prise de vue. Le mode est détecté dynamiquement :

```
Nb de pitches distincts (arrondi à 5°) :
  = 1 pitch  → panorama plat  → OpenCV Stitcher
  ≥ 3 pitches → sphère 360°   → projection manuelle
```

Cette approche est robuste aux changements de firmware DJI (pas de table de correspondance "nb photos → mode").

---

## Pipeline de stitching

### Panoramas plats (1 pitch distinct)

1. Charger tous les JPG triés par nom
2. `cv2.Stitcher_create(cv2.Stitcher_PANORAMA).stitch(images)`
3. Copier EXIF basique depuis la première photo (date, GPS)
4. Sauvegarder `OUTPUT/DJI_XXXX.jpg`

### Sphères 360° (≥ 3 pitches distincts)

1. Pour chaque JPG : lire `GimbalPitchDegree` et `GimbalYawDegree` depuis XMP
2. Projeter chaque image (rectilinéaire) sur un canvas équirectangulaire :
   - FOV DJI Mini 3 : 82° horizontal × 66° vertical
   - Centre de projection : pitch/yaw lus depuis XMP
   - Interpolation bilinéaire
   - Alpha blending sur les zones de chevauchement
3. Copier EXIF basique depuis la première photo
4. Écrire les métadonnées XMP Google Photo Sphere :
   - `ProjectionType = equirectangular`
   - `UsePanoramaViewer = True`
   - `FullPanoWidthPixels` / `FullPanoHeightPixels`
   - `CroppedAreaXPixels`, `CroppedAreaYPixels`, `CroppedAreaImageWidthPixels`, `CroppedAreaImageHeightPixels`
5. Sauvegarder `OUTPUT/DJI_XXXX.jpg`

### Dépendances

```
# requirements.txt
opencv-python
Pillow
numpy
```

---

## Gestion des erreurs et cas limites

| Cas | Comportement |
|-----|-------------|
| OpenCV Stitcher échoue | Log erreur, continue le batch |
| XMP absent ou angle manquant | Fallback sur OpenCV Stitcher |
| 1 seule photo JPG dans le dossier | `[SKIP] photo unique, ignorée` |
| Fichier OUTPUT déjà existant | Skip sauf si flag `--force` |
| Fichiers DNG | Ignorés, seuls les JPG sont traités |

---

## Interface CLI

```bash
# Traitement complet (tous les dossiers)
python stitch_panoramas.py

# Forcer le re-traitement même si OUTPUT existe
python stitch_panoramas.py --force

# Aperçu sans rien produire
python stitch_panoramas.py --dry-run

# Tester un seul dossier
python stitch_panoramas.py --preview 100_0585
```

### Affichage console

```
[1/16] 100_0585 → sphère 360° (26 photos)... ✓ DJI_0585.jpg
[2/16] 100_0586 → panorama plat (9 photos)... ✓ DJI_0586.jpg
[3/16] 100_0802 → SKIP (photo unique)
[4/16] 100_0644 → sphère 360° (26 photos)... ✗ ERREUR: Stitcher failed
...
```

---

## Validation

- `--dry-run` : liste les actions sans rien produire
- `--preview 100_XXXX` : traite un seul dossier pour valider avant le batch
- Validation visuelle finale dans Aperçu macOS ou import Immich
