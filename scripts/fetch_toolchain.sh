#!/usr/bin/env bash
# Fetch and build the pinned external tools into toolchain/ (git-ignored).
#
#   bash scripts/fetch_toolchain.sh            # everything
#   bash scripts/fetch_toolchain.sh bc7enc     # bc7enc_rdo only
#   bash scripts/fetch_toolchain.sh meshoptimizer   # meshoptimizer only (fewer triangles, LODs, remeshing)
#   bash scripts/fetch_toolchain.sh blender    # Blender LTS only
#
# Pins:
#   bc7enc_rdo  richgel999/bc7enc_rdo @ b9438627eef73a1157e84201b6fa6eb2ffd6d9f0 (MIT or public domain)
#               plain CMake build, no ISPC; build -j 12 at most
#   meshoptimizer  zeux/meshoptimizer v1.3 (MIT), one shared library
#   Blender     5.2.6 LTS, linux-x64 tarball, sha256 from the official blender-5.2.6.sha256
#
# Needs: curl, tar, xz, cmake, a C++ compiler.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TC="$ROOT/toolchain"
DL="$TC/downloads"
mkdir -p "$DL"

BC7_COMMIT=b9438627eef73a1157e84201b6fa6eb2ffd6d9f0
# sha256 of the codeload tarball as fetched on 2026-12-19. GitHub may regenerate archives; if this
# check fails, the script falls back to a git clone and checks the commit id instead.
BC7_TGZ_SHA256=bbb33d1dbb6178a3a2c044956c3cc0b8ea9fc2f2903824379dd86f87d53b64c6

MESHOPT_COMMIT=9e1f07b159d3cb777f1c67ed31fc11fd117986f4   # v1.3
# as for bc7enc: when GitHub packs the archive anew, a git clone of the same commit is taken instead
MESHOPT_TGZ_SHA256=e753b45fbc410031bd69cb278180ae31fa0d5430d0c3e662e3a3b100467ce0b3

BLENDER_VERSION=5.2.6
BLENDER_SERIES=5.2
BLENDER_TARBALL="blender-${BLENDER_VERSION}-linux-x64.tar.xz"
BLENDER_SHA256=cb46b4a3f2cb033e4a1813d024ca5b184bd8738194e5aca8e6d313cd8a4cde4e
# download.blender.org sits behind a browser challenge; these official mirrors serve the same files.
BLENDER_MIRRORS=(
  "https://ftp.nluug.nl/pub/graphics/blender/release"
  "https://mirrors.ocf.berkeley.edu/blender/release"
  "https://mirror.clarkson.edu/blender/release"
  "https://download.blender.org/release"
)

check_sha() { # file expected
  local got
  got="$(sha256sum "$1" | cut -d' ' -f1)"
  [[ "$got" == "$2" ]] || { echo "sha256 mismatch for $1: got $got, want $2" >&2; return 1; }
}

fetch_bc7enc() {
  local src="$TC/bc7enc_rdo-src" tgz="$DL/bc7enc_rdo-${BC7_COMMIT}.tar.gz"
  if [[ ! -f "$src/.commit" || "$(cat "$src/.commit")" != "$BC7_COMMIT" ]]; then
    rm -rf "$src"
    mkdir -p "$src"
    [[ -f "$tgz" ]] || curl -fsSL --max-time 300 -o "$tgz" "https://codeload.github.com/richgel999/bc7enc_rdo/tar.gz/${BC7_COMMIT}"
    if check_sha "$tgz" "$BC7_TGZ_SHA256"; then
      tar -xzf "$tgz" -C "$src" --strip-components=1
    else
      echo "tarball checksum differs; cloning and checking the commit instead" >&2
      rm -rf "$src"
      git clone --quiet https://github.com/richgel999/bc7enc_rdo "$src"
      git -C "$src" checkout --quiet "$BC7_COMMIT"
      [[ "$(git -C "$src" rev-parse HEAD)" == "$BC7_COMMIT" ]]
    fi
    echo "$BC7_COMMIT" > "$src/.commit"
  fi
  local jobs
  jobs="$(nproc)"; (( jobs > 12 )) && jobs=12
  # CMAKE_POLICY_VERSION_MINIMUM: the project asks for CMake 2.8, which CMake 4 refuses.
  # "-include cstdint": ert.h uses uint8_t/uint32_t without including <cstdint> (GCC 13+ no longer pulls it in).
  rm -rf "$TC/bc7enc_rdo-build"
  cmake -S "$src" -B "$TC/bc7enc_rdo-build" -DCMAKE_BUILD_TYPE=Release -DSUPPORT_BC7E=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_CXX_FLAGS="-include cstdint" >/dev/null
  cmake --build "$TC/bc7enc_rdo-build" -j "$jobs"
  mkdir -p "$TC/bin"
  install -m 0755 "$TC/bc7enc_rdo-build/bc7enc" "$TC/bin/bc7enc"
  cp "$src/LICENSE" "$TC/bin/bc7enc.LICENSE"
  echo "bc7enc_rdo ${BC7_COMMIT} -> $TC/bin/bc7enc"
}

fetch_meshoptimizer() {
  local src="$TC/meshoptimizer-src" tgz="$DL/meshoptimizer-${MESHOPT_COMMIT}.tar.gz" lib=libmeshoptimizer.so
  [[ "$(uname -s)" == Darwin ]] && lib=libmeshoptimizer.dylib
  if [[ ! -f "$src/.commit" || "$(cat "$src/.commit")" != "$MESHOPT_COMMIT" ]]; then
    rm -rf "$src"
    mkdir -p "$src"
    [[ -f "$tgz" ]] || curl -fsSL --max-time 300 -o "$tgz" "https://codeload.github.com/zeux/meshoptimizer/tar.gz/${MESHOPT_COMMIT}"
    if check_sha "$tgz" "$MESHOPT_TGZ_SHA256"; then
      tar -xzf "$tgz" -C "$src" --strip-components=1
    else
      echo "tarball checksum differs; cloning and checking the commit instead" >&2
      rm -rf "$src"
      git clone --quiet https://github.com/zeux/meshoptimizer "$src"
      git -C "$src" checkout --quiet "$MESHOPT_COMMIT"
      [[ "$(git -C "$src" rev-parse HEAD)" == "$MESHOPT_COMMIT" ]]
    fi
    echo "$MESHOPT_COMMIT" > "$src/.commit"
  fi
  mkdir -p "$TC/bin"
  "${CXX:-c++}" -O2 -DNDEBUG -std=c++11 -shared -fPIC -o "$TC/bin/$lib" "$src"/src/*.cpp
  cp "$src/LICENSE.md" "$TC/bin/meshoptimizer.LICENSE"
  echo "meshoptimizer ${MESHOPT_COMMIT} -> $TC/bin/$lib"
}

fetch_blender() {
  local tar="$DL/$BLENDER_TARBALL" dest="$TC/blender-${BLENDER_VERSION}-linux-x64"
  if [[ ! -f "$tar" ]] || ! check_sha "$tar" "$BLENDER_SHA256" 2>/dev/null; then
    rm -f "$tar"
    local ok=0 m
    for m in "${BLENDER_MIRRORS[@]}"; do
      if curl -fsSL --max-time 1800 -o "$tar.part" "$m/Blender${BLENDER_SERIES}/$BLENDER_TARBALL"; then
        mv "$tar.part" "$tar"; ok=1; break
      fi
      rm -f "$tar.part"
    done
    (( ok )) || { echo "could not download $BLENDER_TARBALL" >&2; exit 1; }
  fi
  check_sha "$tar" "$BLENDER_SHA256"
  if [[ ! -x "$dest/blender" ]]; then
    rm -rf "$dest"
    tar -xJf "$tar" -C "$TC"
  fi
  ln -sfn "blender-${BLENDER_VERSION}-linux-x64" "$TC/blender"
  echo "Blender ${BLENDER_VERSION} -> $TC/blender/blender"
}

case "${1:-all}" in
  bc7enc) fetch_bc7enc ;;
  meshoptimizer) fetch_meshoptimizer ;;
  blender) fetch_blender ;;
  all) fetch_bc7enc; fetch_meshoptimizer; fetch_blender ;;
  *) echo "usage: $0 [all|bc7enc|meshoptimizer|blender]" >&2; exit 2 ;;
esac
