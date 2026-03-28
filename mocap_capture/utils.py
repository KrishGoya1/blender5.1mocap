import os
import urllib.request

def download_model(url, path, name):
    if not os.path.exists(path):
        print(f"📥 Downloading {name} (Please wait)...")
        urllib.request.urlretrieve(url, path)
        print(f"✅ {name} ready!")
