#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
if [ -n "${HG5585_TEST_UCI:-}" ]; then
    python3 -m unittest discover -s tests/hg5585f -v
    exit
fi
if command -v uci >/dev/null; then
    export HG5585_TEST_UCI="$(command -v uci)"
else
    test_build="$(mktemp -d)"
    trap 'rm -rf "$test_build"' EXIT
    python3 - "$test_build" <<'PY'
import io,re,sys,tarfile,urllib.request
from pathlib import Path
root=Path(sys.argv[1])
for project,mk in [('libubox','package/libs/libubox/Makefile'),('uci','package/system/uci/Makefile')]:
    sha=re.search(r'^PKG_SOURCE_VERSION:=(\w+)$',Path(mk).read_text(),re.M).group(1)
    data=urllib.request.urlopen(f'https://codeload.github.com/openwrt/{project}/tar.gz/{sha}').read()
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as tar:
        tar.extractall(root,filter='data')
    (root/f'{project}-{sha}').rename(root/project)
PY
    mkdir -p "$test_build/install/include" "$test_build/install/lib"
    ln -s "$test_build/libubox" "$test_build/install/include/libubox"
    # Only the unmodified libubox primitives used by the actual UCI parser.
    gcc -shared -fPIC -std=gnu99 -o "$test_build/install/lib/libubox.so" \
        "$test_build"/libubox/{blob.c,blobmsg.c,utils.c,avl.c,avl-cmp.c}
    cmake -S "$test_build/uci" -B "$test_build/build" -DBUILD_LUA=OFF \
        -DCMAKE_PREFIX_PATH="$test_build/install" -DCMAKE_INSTALL_PREFIX="$test_build/install" \
        -DCMAKE_INSTALL_LIBDIR=lib > "$test_build/build.log" 2>&1
    cmake --build "$test_build/build" -j2 >> "$test_build/build.log" 2>&1
    cmake --install "$test_build/build" >> "$test_build/build.log" 2>&1
    export LD_LIBRARY_PATH="$test_build/install/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export HG5585_TEST_UCI="$test_build/install/bin/uci"
fi
python3 -m unittest discover -s tests/hg5585f -v
