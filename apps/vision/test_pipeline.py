import os
import unittest
os.environ.setdefault("FAENA_S3_BUCKET", "bucket-de-prueba")
from pipeline import BUCKET, REGION, plan


def event(key="raw/empresa-001/obra-001/images/WhatsApp Image.jpeg"):
    return {"source": "aws.s3", "detail-type": "Object Created", "region": REGION,
            "detail": {"bucket": {"name": BUCKET},
                       "object": {"key": key, "size": 82000, "sequencer": "01"}}}


class TestPlan(unittest.TestCase):
    def test_duplicate(self):
        self.assertEqual(plan(event()), plan(event()))
        self.assertEqual(plan(event())["status"], "PENDING_APPROVAL")

    def test_overwrite(self):
        e = event()
        e["detail"]["object"]["sequencer"] = "02"
        self.assertNotEqual(plan(e)["job_id"], plan(event())["job_id"])

    def test_skip(self):
        for path in ("analysis/a.jpg", "raw /empresa-001/obra-001/images/a.jpg",
                     "raw/empresa-001/obra-001/images/", "raw/empresa-001/obra-001/images/a.exe"):
            self.assertIsNone(plan(event(path)))

    def test_region(self):
        e = event()
        e["region"] = "us-east-1"
        self.assertIsNone(plan(e))

    def test_video(self):
        self.assertEqual(plan(event("raw/empresa-001/obra-001/videos/a.mp4"))["target"], "LingBot-Map")
