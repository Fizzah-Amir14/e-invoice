"""Upload the demo to a Hugging Face Space (only the files it needs, no git history).

Usage:  python -m scripts.deploy_space --space <hf-username>/rechnung2x
"""
import argparse
import os

from dotenv import load_dotenv
from huggingface_hub import HfApi

load_dotenv()

FILES = ["app.py", "Dockerfile", "start.sh", "requirements-space.txt",
         "scripts/fetch_validator.sh"]
PATTERNS = FILES + ["src/*.py", "src/templates/*.html", "demo/samples/*.pdf"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--space", required=True, help="e.g. fizzah-amir/rechnung2x")
    args = parser.parse_args()

    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(args.space, repo_type="space", space_sdk="docker", exist_ok=True)
    api.upload_folder(repo_id=args.space, repo_type="space", folder_path=".",
                      allow_patterns=PATTERNS, commit_message="Deploy demo")
    api.upload_file(path_or_fileobj="space/README.md", path_in_repo="README.md",
                    repo_id=args.space, repo_type="space", commit_message="Space README")
    print(f"Uploaded. Build logs: https://huggingface.co/spaces/{args.space}")


if __name__ == "__main__":
    main()