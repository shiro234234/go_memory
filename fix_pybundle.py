# APK の中の Python 標準モジュール（_python_bundle/modules/*.so）に、libpython への依存（DT_NEEDED）を足す。
#
# 理由: python-for-android の Python 3.12 ビルドでは、これらのモジュールが libpython3.12.so に
#       リンクされておらず、Android では起動時に「PyExc_MemoryError が見つからない」で読み込みに失敗する
#       （その結果 Python が起動できず、アプリがすぐ閉じる）。旧環境（Python 3.11）では依存が入っていた。
#
# 使い方: python3 fix_pybundle.py 入力.apk 出力.apk   （出力は未署名。あとで zipalign と apksigner を通す）
#         python3 fix_pybundle.py 入力.aab 出力.aab   （AAB も同じ。base/lib/... の中を直す。あとで jarsigner で署名）
import io, os, re, subprocess, sys, tarfile, tempfile, zipfile

src, dst = sys.argv[1], sys.argv[2]
PATCHELF = os.environ.get('PATCHELF', 'patchelf')


def needed(path):
    out = subprocess.run([PATCHELF, '--print-needed', path], capture_output=True, text=True)
    return out.stdout.split() if out.returncode == 0 else None


def is_aarch64_elf(data):
    return data[:4] == b'\x7fELF' and data[4] == 2 and int.from_bytes(data[18:20], 'little') == 183


zin = zipfile.ZipFile(src)
bundles = [i for i in zin.infolist() if re.fullmatch(r'(?:base/)?lib/[^/]+/libpybundle\.so', i.filename)]
pylibs = {i.filename.rsplit('/', 1)[0]: os.path.basename(i.filename)
          for i in zin.infolist() if re.fullmatch(r'(?:base/)?lib/[^/]+/libpython3\.\d+\.so', i.filename)}
if not bundles:
    sys.exit('libpybundle.so が見つかりません')

new_bundles = {}
total_patched = 0
for info in bundles:
    libdir = info.filename.rsplit('/', 1)[0]
    pylib = pylibs.get(libdir)
    if not pylib:
        sys.exit('%s に libpython3.x.so がありません' % libdir)
    raw = zin.read(info.filename)
    tin = tarfile.open(fileobj=io.BytesIO(raw), mode='r:*')
    out = io.BytesIO()
    tout = tarfile.open(fileobj=out, mode='w:gz', compresslevel=6)
    patched = 0
    with tempfile.TemporaryDirectory() as td:
        for m in tin.getmembers():
            if m.isfile():
                data = tin.extractfile(m).read()
                name = m.name.lstrip('./')
                if (name.startswith('_python_bundle/modules/') and name.endswith('.so')
                        and is_aarch64_elf(data)):
                    tmp = os.path.join(td, 'm.so')
                    with open(tmp, 'wb') as f:
                        f.write(data)
                    n = needed(tmp)
                    if n is not None and pylib not in n:
                        subprocess.run([PATCHELF, '--page-size', '16384', '--add-needed', pylib, tmp], check=True)
                        if pylib not in (needed(tmp) or []):
                            sys.exit('パッチ後も依存が入っていません: ' + name)
                        with open(tmp, 'rb') as f:
                            data = f.read()
                        patched += 1
                m.size = len(data)
                tout.addfile(m, io.BytesIO(data))
            else:
                tout.addfile(m)
    tout.close()
    print('%s: %d 個のモジュールに %s への依存を追加' % (info.filename, patched, pylib))
    total_patched += patched
    new_bundles[info.filename] = out.getvalue()

if total_patched == 0:
    print('変更なし（すでに依存が入っています）')

SIG = re.compile(r'^META-INF/(MANIFEST\.MF|[^/]+\.(SF|RSA|DSA|EC))$')
with zipfile.ZipFile(dst, 'w') as zout:
    for info in zin.infolist():
        if SIG.match(info.filename):
            continue                              # 署名は付け直す
        data = new_bundles.get(info.filename, None)
        if data is None:
            data = zin.read(info.filename)
        zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        zout.writestr(zi, data)
print('書き出し:', dst)
