"""If DATA_DIR has no candles and DATA_URL is set, download and unpack a .zip or .tar.gz of the data folder
(candles/<SYMBOL>.parquet, funding/<SYMBOL>.parquet). Use a private or pre-signed S3 URL."""
import os, sys, tarfile, tempfile, urllib.request, zipfile

data_dir = os.environ.get("DATA_DIR", "data")
url = os.environ.get("DATA_URL", "").strip()
if os.path.isdir(os.path.join(data_dir, "candles")) and os.listdir(os.path.join(data_dir, "candles")):
    print("data already present"); sys.exit(0)
if not url:
    print("No data found and DATA_URL not set. The app will start but backtests will say no data is stored.")
    sys.exit(0)
os.makedirs(data_dir, exist_ok=True)
with tempfile.NamedTemporaryFile(delete=False) as tmp:
    print("downloading data ...")
    with urllib.request.urlopen(url) as r:
        while chunk := r.read(1 << 20):
            tmp.write(chunk)
root = os.path.realpath(data_dir)

def safe(name):
    return os.path.realpath(os.path.join(root, name)).startswith(root + os.sep)

if zipfile.is_zipfile(tmp.name):
    with zipfile.ZipFile(tmp.name) as z:
        for n in z.namelist():
            if not safe(n):
                raise SystemExit("unsafe path in archive")
        z.extractall(root)
else:
    with tarfile.open(tmp.name) as t:
        for m in t.getmembers():
            if not safe(m.name) or not (m.isfile() or m.isdir()):
                raise SystemExit("unsafe entry in archive")
        t.extractall(root)
os.unlink(tmp.name)
print("data ready")
