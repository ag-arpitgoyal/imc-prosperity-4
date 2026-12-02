#!/usr/bin/env python3
import os
import re
import sys
import hashlib
import subprocess

# Modules we should never inline, even if they exist locally
IGNORE_MODULES = ["datamodel"]


import ast

def resolve_module_path(module_name: str) -> str:
    """Converts a python module name to a relative file path."""
    return module_name.replace(".", os.sep) + ".py"

def get_used_names(source: str) -> set:
    try:
        tree = ast.parse(source)
        used_names = set(["Trader"]) # Trader is the implicit entrypoint
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used_names.add(node.id)
        return used_names
    except SyntaxError:
        return None

def is_import_used(import_string: str, used_names: set) -> bool:
    if used_names is None or '*' in import_string:
        return True # Safety fallback
        
    if ' import ' in import_string:
        s = import_string.split(' import ', 1)[1]
    else:
        s = import_string.replace('import ', '')
        
    words = re.findall(r'[a-zA-Z0-9_]+', s)
    names = set(w for w in words if w != 'as')
    
    if not names:
        return True
        
    return any(n in used_names for n in names)

def get_file_hash(filepath: str) -> str:
    with open(filepath, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()

def parse_file(
    filepath: str, included_modules: set, all_imports: set, output_lines: list
):
    """
    Recursively parses a file, extracting global imports to `all_imports`
    and appending the actual code to `output_lines`.
    """
    if not os.path.exists(filepath):
        print(f"Warning: Could not find file {filepath}")
        return

    module_name = filepath.replace(".py", "").replace(os.sep, ".")
    if module_name in included_modules:
        return
    included_modules.add(module_name)

    print(f"Bundling: {filepath}")

    with open(filepath, "r", encoding="utf-8") as f:
        source_code = f.read()
        
    used_names = get_used_names(source_code)
    lines = source_code.splitlines(keepends=True)

    local_code = []

    # Simple regexes for import matching
    import_regex = re.compile(r"^import\s+([a-zA-Z0-9_\.]+)")
    from_import_regex = re.compile(
        r"^from\s+([a-zA-Z0-9_\.]+)\s+import\s+(.*)"
    )

    skip_next_lines = False

    for i, line in enumerate(lines):
        # Handle multi-line imports simply by not supporting them or joining them.
        # For simplicity, we assume imports are single-line or enclosed in parenthesis
        # But we have some like `from datamodel import (\n...\n)` in trader.py.
        # If we are inside a multi-line import, we should just extract the whole block.
        if skip_next_lines:
            if ")" in line:
                skip_next_lines = False
            continue

        match_import = import_regex.match(line)
        match_from = from_import_regex.match(line)

        is_import_block = False
        target_module = None

        if match_import:
            is_import_block = True
            target_module = match_import.group(1)
        elif match_from:
            is_import_block = True
            target_module = match_from.group(1)

            # Check for multi-line import start
            if "(" in line and ")" not in line:
                skip_next_lines = True

        if is_import_block:
            # First, extract the full import block text (handling multi-line)
            if skip_next_lines:
                import_block = line
                curr_idx = i + 1
                while curr_idx < len(lines):
                    import_block += lines[curr_idx]
                    if ")" in lines[curr_idx]:
                        break
                    curr_idx += 1
            else:
                import_block = line

            # TREE SHAKING: Check if this import is actually used in this file
            if not is_import_used(import_block, used_names):
                continue

            # If the target module is a local file (and not ignored), we recurse into it
            potential_path = resolve_module_path(target_module)
            if target_module not in IGNORE_MODULES and os.path.exists(
                potential_path
            ):
                # It's a local module, recursively bundle it!
                parse_file(
                    potential_path, included_modules, all_imports, output_lines
                )
            else:
                # It's an external module or datamodel, keep the import for the top of the file
                all_imports.add(import_block)
        else:
            # It's regular code
            clean_line = line.strip()
            # Strip any existing global instantiations to prevent duplicates in the bundle
            if clean_line in [
                "logger = Logger()",
                "limits: dict[str, int] = {}",
                "limits = {}",
                "strategies: dict = {}",
                "strategies = {}",
            ]:
                continue
            local_code.append(line)

    file_hash = get_file_hash(filepath)
    output_lines.extend(
        [f"\n# --- BEGIN BUNDLED: {filepath} HASH: {file_hash} ---\n"]
    )
    output_lines.extend(local_code)
    output_lines.extend([f"# --- END BUNDLED: {filepath} ---\n\n"])

    # Inject our critical globals exactly once, right after the Logger class is defined
    if module_name == "strategies.logger":
        output_lines.extend(
            [
                "# --- GLOBAL INSTANTIATIONS ---\n",
                "logger = Logger()\n",
                "limits: dict[str, int] = {}\n",
                "strategies: dict = {}\n\n",
            ]
        )


def strip_unused_classes(source_code: str) -> str:
    """
    Performs global AST-based tree-shaking on the final bundled file to remove
    any unused class definitions (e.g. uninstantiated strategies).
    """
    try:
        tree = ast.parse(source_code)
    except Exception as e:
        print(f"🌲 Tree Shaking skipped due to AST Error: {e}")
        return source_code

    lines = source_code.splitlines(keepends=True)
    unused_lines = set()

    while True:
        dropped_this_pass = 0
        
        current_used_names = set(["Trader"])
        for node in tree.body:
            if getattr(node, "_marked_for_deletion", False):
                continue
            for subnode in ast.walk(node):
                if isinstance(subnode, ast.Name) and isinstance(subnode.ctx, ast.Load):
                    current_used_names.add(subnode.id)

        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not getattr(node, "_marked_for_deletion", False):
                if node.name not in current_used_names:
                    node._marked_for_deletion = True
                    start_line = node.lineno
                    if node.decorator_list:
                        start_line = min(d.lineno for d in node.decorator_list)
                    for i in range(start_line - 1, node.end_lineno):
                        unused_lines.add(i)
                    dropped_this_pass += 1
                    print(f"🌲 Tree Shaking: Dropping unused class '{node.name}'")
                    
        if dropped_this_pass == 0:
            break

    if not unused_lines:
        return source_code

    return "".join([l for i, l in enumerate(lines) if i not in unused_lines])

def bundle(entrypoint: str, output_file: str):
    included_modules = set()
    all_imports = set()
    output_lines = []

    # Parse the entrypoint (which will recursively parse dependencies)
    parse_file(entrypoint, included_modules, all_imports, output_lines)

    # Write the final bundled file
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(
            "# ====================================================================\n"
        )
        f.write("# BUNDLED SUBMISSION FILE\n")
        f.write("# Automatically generated by script\n")
        f.write(
            "# ====================================================================\n\n"
        )

        # 1. Write all standard/external imports
        future_imports = [imp for imp in all_imports if "__future__" in imp]
        other_imports = [imp for imp in all_imports if "__future__" not in imp]

        for imp in sorted(future_imports):
            f.write(imp)
            if not imp.endswith("\n"):
                f.write("\n")

        for imp in sorted(other_imports):
            f.write(imp)
            if not imp.endswith("\n"):
                f.write("\n")

        f.write("\n\n")

        # 2. Collect all the bundled code, tree-shake it, then write it
        raw_code = "".join(output_lines)
        shaken_code = strip_unused_classes(raw_code)
        f.write(shaken_code)

    print(
        f"\nSuccessfully bundled {len(included_modules)} files into {output_file}!"
    )

    # Attempt to format the file using black or ruff if available
    formatters = [
        ([sys.executable, "-m", "ruff", "format", output_file], "Ruff (module)"),
        ([sys.executable, "-m", "black", "-q", output_file], "Black (module)"),
        (["ruff", "format", output_file], "Ruff (global)"),
        (["black", "-q", output_file], "Black (global)"),
    ]

    for cmd, name in formatters:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                print(f"✨ Formatted with {name}!")
                return
        except FileNotFoundError:
            continue

    print("⚠️ No formatter (ruff/black) found in environment, skipping formatting.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/bundle.py <entrypoint.py> [output.py]")
        sys.exit(1)

    entrypoint = sys.argv[1]
    if len(sys.argv) >= 3:
        output_file = sys.argv[2]
    else:
        # Default to placing it in the 'bundled/' folder
        base = os.path.basename(entrypoint)
        if not base.startswith("bundled_"):
            base = "bundled_" + base
        output_file = os.path.join("bundled", base)

    bundle(entrypoint, output_file)
