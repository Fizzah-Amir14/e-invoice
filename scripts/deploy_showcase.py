"""Publish the static showcase to a free Hugging Face Static Space.

Usage:  python -m scripts.build_showcase
        python -m scripts.deploy_showcase --space fizzahamir-14/rechnung2x
"""
import argparse
import os

from dotenv import load_dotenv
from huggingface_hub import HfApi

load_dotenv()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--space", required=True)
    args = parser.parse_args()

    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(args.space, repo_type="space", space_sdk="static", exist_ok=True)
    api.upload_folder(repo_id=args.space, repo_type="space", folder_path="showcase",
                      commit_message="Update showcase from pipeline results")
    print(f"Live at: https://huggingface.co/spaces/{args.space}")


if __name__ == "__main__":
    main()