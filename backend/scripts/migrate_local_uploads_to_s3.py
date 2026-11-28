"""Copy legacy local uploads into the configured private S3 bucket without deleting them."""
import argparse
from pathlib import Path

from app.core import settings
from app.storage import S3Storage, configure_storage, private_object_key, public_object_key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="Copy files. Without this flag, only report the file count.")
    args = parser.parse_args()
    root = Path(settings.upload_dir).resolve()
    if not root.is_dir():
        print("No local upload directory exists; nothing to copy.")
        return
    storage = configure_storage(settings)
    if not isinstance(storage, S3Storage):
        raise SystemExit("Set STORAGE_PROVIDER=s3 before running this migration utility.")

    copied = skipped = 0
    for local_file in sorted(root.rglob("*")):
        if not local_file.is_file() or local_file.is_symlink():
            continue
        parts = local_file.relative_to(root).parts
        if len(parts) == 2 and parts[0] == "products":
            key = public_object_key(parts[1])
        elif len(parts) == 3 and parts[0] == "private":
            key = private_object_key(parts[1], parts[2])
        else:
            continue
        if not args.execute:
            copied += 1
            continue
        if storage.exists(key):
            skipped += 1
            continue
        storage.put(key, local_file.read_bytes(), "image/webp")
        copied += 1
    action = "Copied" if args.execute else "Would copy"
    print(f"{action} {copied} local upload(s); skipped {skipped} existing S3 object(s). No local files were removed.")


if __name__ == "__main__":
    main()
