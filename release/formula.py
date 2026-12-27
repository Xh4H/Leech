"""Rewrites Formula/leech.rb for a published release, with the checksums it lists.

  python3 release/formula.py 0.2.0
"""
import os, re, sys, urllib.request

version = sys.argv[1].removeprefix("v")
base = f"https://github.com/Xh4H/Leech/releases/download/v{version}"
with urllib.request.urlopen(f"{base}/SHA256SUMS.txt") as f:
    sums = dict(reversed(l.split()) for l in f.read().decode().splitlines())


def source(system, indent):
    name = f"leech-{system}.tar.gz"
    assert re.fullmatch("[0-9a-f]{64}", sums[name])
    return f'{indent}url "{base}/{name}"\n{indent}sha256 "{sums[name]}"'


text = f'''class Leech < Formula
  desc "Small, fast web fuzzer with ffuf's flags"
  homepage "https://leech.run"
  version "{version}"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :sequoia
    on_arm do
{source("macos-arm64", "      ")}
    end
  end

  on_linux do
    on_intel do
{source("linux-x86_64", "      ")}
    end
    on_arm do
{source("linux-arm64", "      ")}
    end
  end

  def install
    bin.install "leech"
  end

  test do
    assert_match "FUZZ", shell_output("#{{bin}}/leech -h 2>&1")
  end
end
'''
with open(f"{os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}/Formula/leech.rb", "w") as f:
    f.write(text)
