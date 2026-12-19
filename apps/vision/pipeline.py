"""Planificador local para eventos S3 de EventBridge. Sin llamadas de red."""
import hashlib
import re

import os

BUCKET = os.environ.get("FAENA_S3_BUCKET", "")
REGION = os.environ.get("FAENA_S3_REGION", "us-east-2")


def plan(event):
    if not BUCKET:   # sin FAENA_S3_BUCKET no se planifica nada
        return None
    if (event.get("source"), event.get("detail-type"), event.get("region")) != (
        "aws.s3", "Object Created", REGION
    ):
        return None
    detail = event["detail"]
    if detail["bucket"]["name"] != BUCKET:
        return None
    obj = detail["object"]
    key = obj["key"]
    match = re.fullmatch(
        r"raw/(empresa-[0-9]+)/(obra-[0-9]+)/(images|videos)/([^/]+)", key
    )
    if not match or obj["size"] <= 0:
        return None
    company, site, folder, filename = match.groups()
    image = folder == "images"
    if not filename.lower().endswith((".jpg", ".jpeg") if image else (".mp4",)):
        return None
    revision = obj.get("version-id") or obj["sequencer"]
    job = hashlib.sha256(f"{BUCKET}/{key}\0{revision}".encode()).hexdigest()
    prefix = "analysis" if image else "reconstruction"
    return dict(job_id=job, bucket=BUCKET, key=key, region=REGION,
                company=company, site=site, status="PENDING_APPROVAL",
                target="amazon.nova-lite-v1:0" if image else "LingBot-Map",
                output_prefix=f"{prefix}/{company}/{site}/{job}/")
