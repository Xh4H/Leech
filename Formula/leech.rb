class Leech < Formula
  desc "Small, fast web fuzzer with ffuf's flags"
  homepage "https://leech.run"
  version "0.3.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :sequoia
    on_arm do
      url "https://github.com/Xh4H/Leech/releases/download/v0.3.0/leech-macos-arm64.tar.gz"
      sha256 "12dcebd5a0d02ed0cfaf9da60b3898b471e5cfc07370487ac768b425bb548062"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/Xh4H/Leech/releases/download/v0.3.0/leech-linux-x86_64.tar.gz"
      sha256 "fd979aeec9576da6f755d25971a0debaee341a87f0ee9348d68eb3c5ae36234e"
    end
    on_arm do
      url "https://github.com/Xh4H/Leech/releases/download/v0.3.0/leech-linux-arm64.tar.gz"
      sha256 "1614beedeadd332eabb266d25d6364d122f6e4fd4e1522a855a33e0a5f2caec4"
    end
  end

  def install
    bin.install "leech"
  end

  test do
    assert_match "FUZZ", shell_output("#{bin}/leech -h 2>&1")
  end
end
