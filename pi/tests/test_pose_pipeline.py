"""End to end through PoseInput: frames -> MediaPipe -> gestures.

Needs the pose model (install.sh) and a photo of a person in
HORNBILL_TEST_IMAGE; skipped otherwise.
"""
import os
import time

import pytest

IMAGE = os.environ.get("HORNBILL_TEST_IMAGE")


@pytest.mark.skipif(not IMAGE, reason="set HORNBILL_TEST_IMAGE to a photo of a person")
def test_pose_thread_finds_a_person():
    cv2 = pytest.importorskip("cv2")
    pytest.importorskip("mediapipe")
    from hornbill.pose import MODEL_PATH, PoseInput

    if not os.path.exists(MODEL_PATH):
        pytest.skip("pose model not downloaded")
    frame = cv2.resize(cv2.imread(IMAGE), (320, 240))

    class Repeat:
        def __init__(self, n):
            self.n = n

        def read(self):
            self.n -= 1
            time.sleep(1 / 30)
            return (self.n >= 0), frame

    pose = PoseInput(source=Repeat(60))
    pose.start()
    pose._thread.join(timeout=60)
    assert pose.error is None, pose.error
    assert pose.landmarks is not None and len(pose.landmarks) == 33
    assert pose.status in ("tracking", "tpose", "dive", "partial")
    print("pose fps", pose.fps, "status", pose.status)
