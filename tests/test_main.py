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
