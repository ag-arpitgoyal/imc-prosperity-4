#!/usr/bin/env python3
import os
import sys
import shutil
import hashlib
import re
import datetime
import argparse

VERSION_DIR = ".local_versions"

def get_file_hash(filepath: str) -> str:
    if not os.path.exists(filepath):
        return None
    with open(filepath, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()

def check_submission(submission_file: str):
    """Parses a bundled submission file and checks if the local files have changed."""
    if not os.path.exists(submission_file):
        print(f"Error: {submission_file} not found.")
        return

    with open(submission_file, "r", encoding="utf-8") as f:
        content = f.read()

    # Match lines like: # --- BEGIN BUNDLED: strategies/market_making.py HASH: 1234abcd ---
    pattern = re.compile(r"^# --- BEGIN BUNDLED:\s+(.*?)\s+HASH:\s+([a-f0-9]+)\s+---$", re.MULTILINE)
    matches = pattern.findall(content)

    if not matches:
        print("No bundled files with hashes found in this submission.")
        return

    print(f"Checking {len(matches)} files from {submission_file}...")
    all_up_to_date = True
    
    print(f"{'FILE':<40} | {'STATUS':<15}")
    print("-" * 58)
    for filepath, bundled_hash in matches:
        local_hash = get_file_hash(filepath)
        if local_hash is None:
            status = "DELETED LOCALLY"
            all_up_to_date = False
        elif local_hash == bundled_hash:
            status = "UP TO DATE"
        else:
            status = "MODIFIED"
            all_up_to_date = False
            
        print(f"{filepath:<40} | {status:<15}")

    print("-" * 58)
    if all_up_to_date:
        print("✅ All local files perfectly match the submission bundle!")
    else:
        print("❌ Warning: Local files have been modified since this bundle was generated.")
        print("Run `python scripts/bundle.py active/trader.py bundled/submission.py` to update it.")

def save_version(message: str, specific_files=None, full=False):
    """Saves versioned state to a folder."""
    if not os.path.exists(VERSION_DIR):
        os.makedirs(VERSION_DIR)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_message = re.sub(r'[^a-zA-Z0-9_\-]', '_', message)
    version_name = f"{timestamp}_{safe_message}"
    dest_path = os.path.join(VERSION_DIR, version_name)
    
    os.makedirs(dest_path)
    
    # Logic for what to backup
    if specific_files:
        to_backup = specific_files
    elif full:
        to_backup = ["active", "strategies"]
    else:
        # Default: just the active development folder
        to_backup = ["active"]

    for item in to_backup:
        if os.path.exists(item):
            if os.path.isdir(item):
                shutil.copytree(item, os.path.join(dest_path, item))
            else:
                shutil.copy2(item, os.path.join(dest_path, item))
                
    print(f"✅ Saved snapshot ({'full' if full else 'selective'}) to {dest_path}")

def list_versions():
    if not os.path.exists(VERSION_DIR):
        print("No versions found.")
        return
        
    versions = sorted(os.listdir(VERSION_DIR))
    if not versions:
        print("No versions found.")
        return
        
    print("Available Local Versions:")
    for v in versions:
        files = os.listdir(os.path.join(VERSION_DIR, v))
        file_list = ", ".join(files)
        print(f" - {v} [{file_list}]")

def restore_version(version_name: str):
    source_path = os.path.join(VERSION_DIR, version_name)
    if not os.path.exists(source_path):
        print(f"Error: Version '{version_name}' not found.")
        return
        
    print(f"Restoring from {version_name}...")
    
    # Be safe: backup current state just in case
    save_version("auto_backup_before_restore", full=True)
    
    items_to_restore = os.listdir(source_path)
    for item in items_to_restore:
        src_item = os.path.join(source_path, item)
        if os.path.isdir(src_item):
            if os.path.exists(item):
                shutil.rmtree(item)
            shutil.copytree(src_item, item)
        else:
            shutil.copy2(src_item, item)
                
    print(f"✅ Restore complete! Restored: {', '.join(items_to_restore)}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prosperity Versioning System")
    subparsers = parser.add_subparsers(dest="command")

    # Check
    check_parser = subparsers.add_parser("check")
    check_parser.add_argument("file", help="Bundled submission file to check")

    # Save
    save_parser = subparsers.add_parser("save")
    save_parser.add_argument("message", help="Commit message")
    save_parser.add_argument("--file", action="append", help="Specific files to save (can be used multiple times)")
    save_parser.add_argument("--full", action="store_true", help="Save both active/ and strategies/ folder")

    # List
    subparsers.add_parser("list")

    # Restore
    restore_parser = subparsers.add_parser("restore")
    restore_parser.add_argument("version", help="Version folder name")

    args = parser.parse_args()

    if args.command == "check":
        check_submission(args.file)
    elif args.command == "save":
        save_version(args.message, specific_files=args.file, full=args.full)
    elif args.command == "list":
        list_versions()
    elif args.command == "restore":
        restore_version(args.version)
    else:
        parser.print_help()
