class Leech < Formula
  desc "Small, fast web fuzzer with ffuf's flags"
  homepage "https://leech.run"
  version "0.2.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :sequoia
    on_arm do
      url "https://github.com/Xh4H/Leech/releases/download/v0.2.0/leech-macos-arm64.tar.gz"
      sha256 "1a1ef9b0bbd0a11a2af1177716dffd58780389c3db2241b21d05023e1a29f816"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/Xh4H/Leech/releases/download/v0.2.0/leech-linux-x86_64.tar.gz"
      sha256 "3a6849c3a84df30a024ce58b047179c86a89fbcb3673ca10a7ceb5e3c8070cf5"
    end
    on_arm do
      url "https://github.com/Xh4H/Leech/releases/download/v0.2.0/leech-linux-arm64.tar.gz"
      sha256 "051cb4e211a9cb0119940cb7b2c4bef43e01b51c6c7e4d5614ddcfc81de68fe3"
    end
  end

  def install
    bin.install "leech"
  end

  test do
    assert_match "FUZZ", shell_output("#{bin}/leech -h 2>&1")
  end
end
