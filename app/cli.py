"""Batch index local files or an S3 prefix. Never deletes absent files."""

import argparse
from pathlib import Path

from .config import COLLECTIONS, Settings
from .ingest import MAX_FILE
from .models import Models
from .store import Store, identity


def s3_objects(bucket, prefix):
    import boto3

    client = boto3.client("s3")
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            if not key.lower().endswith((".md", ".txt", ".docx", ".pdf")):
                continue
            if item["Size"] > MAX_FILE:
                raise ValueError(f"Oversized S3 object {key}")
            stream = client.get_object(Bucket=bucket, Key=key)["Body"]
            try:
                yield identity(bucket, key)[:12] + "-" + Path(key).name, stream.read(MAX_FILE + 1)
            finally:
                stream.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--folder", type=Path)
    source.add_argument("--bucket")
    parser.add_argument("--prefix", default="")
    parser.add_argument("--collection", choices=COLLECTIONS, required=True)
    args = parser.parse_args()
    cfg = Settings()
    store = Store(cfg, Models(cfg))
    if args.folder:
        if not args.folder.is_dir():
            parser.error("Folder does not exist.")
        files = (
            (f.name, f.read_bytes())
            for f in sorted(args.folder.iterdir())
            if f.is_file() and f.suffix.lower() in {".md", ".txt", ".pdf", ".docx"}
        )
    else:
        files = s3_objects(args.bucket, args.prefix)
    for name, data in files:
        row = store.upsert(name, data, args.collection)
        print(row["status"], row["name"], row["passages"])


if __name__ == "__main__":
    main()
