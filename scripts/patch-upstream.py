#!/usr/bin/env python3
"""Apply minimal, idempotent compatibility patches to the checked-out upstream fxfall/ZWRT tree.

Current patches:
  1. scripts/ubinize-image.sh:
     Fix `--part <name>=<image>[=<size>]` parsing when `<image>` contains `=`
     (e.g. `root.squashfs+pkg=<hash>` under CONFIG_TARGET_PER_DEVICE_ROOTFS=y,
     used by `Build/ubinize-rootfs-tar` for ZTE ZXHN G7615).
  2. Give the G7615AV5 recovery initramfs a separate DTS with writable partitions.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

G7615_DTS = "zx279133-zte-g7615av5"
G7615_RECOVERY_DTS = f"{G7615_DTS}-recovery"
G7615_DTS_LINE = f"  DEVICE_DTS := {G7615_DTS}\n"
G7615_RECOVERY_RECIPE = (
    f"  DEVICE_DTS := {G7615_DTS} {G7615_RECOVERY_DTS}\n"
    "  KERNEL_INITRAMFS = kernel-bin | gzip | fit gzip "
    "$$(KDIR)/image-$$(word 2,$$(DEVICE_DTS)).dtb with-initrd\n"
)

OLD_UBINIZE_BLOCK = """\t\timage="${part%%=*}"
\t\tif [ "${image#:}" != "$image" ]; then
\t\t\tvoltype=static
\t\t\timage="${image#:}"
\t\tfi
\t\tprev="$part"
\t\tpart="${part#*=}"
\t\t[ "$prev" = "$part" ] && part=
"""

NEW_UBINIZE_BLOCK = """\t\tif [ -f "${part#:}" ]; then
\t\t\timage="$part"
\t\t\tpart=
\t\telse
\t\t\tcand="${part%=*}"
\t\t\tif [ "$cand" != "$part" ] && [ -f "${cand#:}" ]; then
\t\t\t\timage="$cand"
\t\t\t\tpart="${part##*=}"
\t\t\telse
\t\t\t\timage="${part%%=*}"
\t\t\t\tprev="$part"
\t\t\t\tpart="${part#*=}"
\t\t\t\t[ "$prev" = "$part" ] && part=
\t\t\tfi
\t\tfi
\t\tif [ "${image#:}" != "$image" ]; then
\t\t\tvoltype=static
\t\t\timage="${image#:}"
\t\tfi
"""


def patch_ubinize_image(zwrt_dir: Path) -> None:
    target = zwrt_dir / "scripts" / "ubinize-image.sh"
    if not target.is_file():
        raise FileNotFoundError(f"Expected upstream script not found: {target}")

    content = target.read_text(encoding="utf-8")
    if NEW_UBINIZE_BLOCK in content or 'if [ -f "${part#:}" ]; then' in content:
        print(f"[OK] {target} already handles '=' in --part paths; skipping.")
        return

    if OLD_UBINIZE_BLOCK not in content:
        print(
            f"[WARN] {target} no longer matches expected upstream snippet "
            "(upstream may have already refactored it); skipping patch."
        )
        return

    updated = content.replace(OLD_UBINIZE_BLOCK, NEW_UBINIZE_BLOCK, 1)
    target.write_text(updated, encoding="utf-8")
    subprocess.run(["sh", "-n", str(target)], check=True)
    print(f"[OK] Patched {target} to handle '=' in --part image paths (PER_DEVICE_ROOTFS).")


def patch_g7615av5_recovery(zwrt_dir: Path) -> None:
    dts_dir = zwrt_dir / "target/linux/zte/files/arch/arm64/boot/dts/zte"
    source = dts_dir / f"{G7615_DTS}.dts"
    recovery = dts_dir / f"{G7615_RECOVERY_DTS}.dts"
    recipe = zwrt_dir / "target/linux/zte/image/boards/community/zte_g7615av5.mk"

    content = source.read_text(encoding="utf-8")
    recipe_content = recipe.read_text(encoding="utf-8")
    if G7615_RECOVERY_RECIPE not in recipe_content:
        if recipe_content.count(G7615_DTS_LINE) != 1 or re.search(
            r"^[ \t]*KERNEL_INITRAMFS\s*[:+?]?=", recipe_content, re.MULTILINE
        ):
            raise ValueError(f"Unexpected G7615AV5 image recipe in {recipe}")
        recipe_content = recipe_content.replace(G7615_DTS_LINE, G7615_RECOVERY_RECIPE, 1)
    if len(re.findall(r"^[ \t]*KERNEL_INITRAMFS\s*[:+?]?=", recipe_content, re.MULTILINE)) != 1:
        raise ValueError(f"Unexpected G7615AV5 initramfs recipe in {recipe}")

    partition = re.compile(
        r"(^[ \t]*(?:[\w-]+:\s*)?partition@[0-9a-fA-F]+\s*\{)"
        r"([^{}]*)(^[ \t]*\};)",
        re.MULTILINE,
    )
    read_only = re.compile(r"^[ \t]*read-only\s*;[ \t]*(?://[^\n]*)?\n", re.MULTILINE)
    partitions = list(partition.finditer(content))
    if not partitions:
        raise ValueError(f"No supported G7615AV5 partition nodes found in {source}")
    partition_starts = re.findall(
        r"^[ \t]*(?:[\w-]+:\s*)?partition@[0-9a-fA-F]+\s*\{",
        content,
        re.MULTILINE,
    )
    if len(partitions) != len(partition_starts):
        raise ValueError(f"Unsupported G7615AV5 partition node structure in {source}")

    def make_writable(match: re.Match[str]) -> str:
        body = read_only.sub("", match.group(2))
        if re.search(r"\bread-only\s*;", body):
            raise ValueError(f"Unsupported read-only property format in {source}")
        return match.group(1) + body + match.group(3)

    recovery_content = partition.sub(make_writable, content)
    recovery.write_text(recovery_content, encoding="utf-8")
    recipe.write_text(recipe_content, encoding="utf-8")
    print(f"[OK] Prepared writable-partition recovery DTS for {G7615_DTS}.")


def main() -> int:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <zwrt_dir> <comma-separated profiles>", file=sys.stderr)
        return 2

    zwrt_dir = Path(sys.argv[1])
    patch_ubinize_image(zwrt_dir)
    if "zte_g7615av5" in sys.argv[2].split(","):
        patch_g7615av5_recovery(zwrt_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
