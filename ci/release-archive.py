#!/usr/bin/env python3
"""Check the exact released file set, target linkage and an input-field result."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


def require(ok, row, reason):
    if not ok:
        raise SystemExit(f"FAIL {row}: {reason}")


def run(argv, home, data=b""):
    return subprocess.run(argv, cwd=home, input=data, capture_output=True, timeout=30,
                          env={"HOME": str(home), "LC_ALL": "C", "PATH": "/usr/bin:/bin", "SHELL": "/bin/sh"})


def check(binpath, host, version, home):
    if host == "aarch64-apple-darwin":
        got = run(["file", "-b", str(binpath)], home)
        require(got.returncode == 0 and got.stdout.startswith(b"Mach-O 64-bit executable arm64"),
                "release-linkage", got.stdout)
    else:
        got = run(["readelf", "-h", "-l", "-d", str(binpath)], home)
        out = got.stdout
        require(got.returncode == 0 and b"ELF64" in out and b"Advanced Micro Devices X86-64" in out,
                "release-linkage", "expected x86-64 ELF")
        if host == "static":
            require(b"EXEC (Executable file)" in out and all(word not in out for word in (b"INTERP", b"DYNAMIC", b"NEEDED")),
                    "release-linkage", "expected ET_EXEC without PT_INTERP, PT_DYNAMIC or DT_NEEDED")
        else:
            require(b"ld-linux-x86-64.so.2" in out and b"Shared library: [libc.so.6]" in out,
                    "release-linkage", "expected glibc dynamic linkage")
    print(f"PASS release-linkage {host}")
    got = run([str(binpath), "--version"], home)
    want = f"rend {version}\nGPL-3.0-or-later with the wolf Training Data Permission.\n".encode()
    require((got.returncode, got.stdout, got.stderr) == (0, want, b""), "release-observed-version", str(got))
    print(f"PASS release-observed-version {host} rend {version}")
    got = run([str(binpath), "-F:", '$1 ~ /^alpha$/ { sum += $2 } END { printf "%d\\n", sum }'],
              home, b"alpha:3\nbeta:11\nalpha:4\n")
    require((got.returncode, got.stdout, got.stderr) == (0, b"7\n", b""), "release-field-smoke", str(got))
    print(f"PASS release-field-smoke {host} sum=7")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=["x86_64-unknown-linux-gnu", "aarch64-apple-darwin", "static"])
    parser.add_argument("version")
    parser.add_argument("payload", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    payload = args.payload.resolve()
    with tempfile.TemporaryDirectory(prefix="rend-release-check-") as tmp:
        home = Path(tmp)
        if args.host != "static":
            config = json.loads(args.config.read_text())
            top = f"rend-{args.version}-{args.host}"
            files = {"rend", "BUILD.json", "THIRD-PARTY-NOTICES", "LICENSE", "README.md",
                     "CHANGELOG.md", "wolf-toolchain.toml", *config["extra_files"]}
            directories = {top, f"{top}/docs"}
            with tarfile.open(payload, "r:gz") as archive:
                entries = archive.getmembers()
                seen = {m.name for m in entries}
                require(len(entries) == len(seen) and seen == directories | {f"{top}/{f}" for f in files},
                        "release-bin-set", "archive has missing, extra or repeated members")
                require(all(m.isdir() if m.name in directories else m.isfile() for m in entries),
                        "release-bin-set", "archive contains a link or special member")
                exe = archive.getmember(f"{top}/rend")
                require(exe.mode & 0o111, "release-bin-set", "rend is not executable")
                payload = home / "rend"
                payload.write_bytes(archive.extractfile(exe).read())
                payload.chmod(0o755)
            print(f"PASS release-bin-set {args.host} rend")
        check(payload, args.host, args.version, home)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        sys.exit(f"FAIL release-archive-check: {error}")
