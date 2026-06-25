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
