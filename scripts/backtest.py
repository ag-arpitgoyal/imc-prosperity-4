#!/usr/bin/env python3
import os
import sys
import subprocess

def main():
    if len(sys.argv) < 2:
        print("Usage: backtest.py <trader_file.py> [additional rust_backtester args...]")
        print("Example: backtest.py trader_samrudh.py")
        sys.exit(1)

    entrypoint = sys.argv[1]
    
    if not os.path.exists(entrypoint):
        print(f"Error: Could not find '{entrypoint}'")
        sys.exit(1)

    # Create a bundled filename (e.g., bundled_trader_samrudh.py)
    bundled_file = "bundled_" + os.path.basename(entrypoint)
    
    # Find the bundle.py script assuming it's in the same directory as this script
    bundle_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bundle.py")
    
    # Step 1: Run the bundler
    result = subprocess.run([sys.executable, bundle_script, entrypoint, bundled_file], capture_output=True, text=True)
    if result.returncode != 0:
        print("❌ Bundling failed! Aborting backtest.")
        print(result.stderr)
        sys.exit(result.returncode)

    # Step 2: Prepare the rust_backtester command
    extra_args = sys.argv[2:]
    if not extra_args:
        # Default behavior: run with no artifacts to keep logs clean
        cmd = ["rust_backtester", "--trader", bundled_file, "--artifact-mode", "none"]
    else:
        # If the user provides arguments, trust them to pass their own flags
        cmd = ["rust_backtester", "--trader", bundled_file] + extra_args
    
    print(f"🚀 Running Backtest: {' '.join(cmd)}\n" + "="*60)
    
    try:
        # We replace the current process with the rust_backtester so logs stream naturally
        # If os.execvp fails, we catch it. But subprocess.run is safer for cross-platform.
        sys.exit(subprocess.run(cmd).returncode)
    except FileNotFoundError:
        print("❌ Error: 'rust_backtester' command not found.")
        print("Make sure it is installed or added to your system's PATH.")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nBacktest cancelled by user.")
        sys.exit(0)

if __name__ == "__main__":
    main()
