import os
import urllib.request
import zipfile

def download_and_extract_font():
    # Google Fonts の API から Noto Sans JP のZIPを落とす
    url = "https://fonts.google.com/download?family=Noto%20Sans%20JP"
    zip_path = "noto_sans_jp.zip"
    fonts_dir = "fonts"
    
    if not os.path.exists(fonts_dir):
        os.makedirs(fonts_dir)
        
    print(f"Downloading from {url}...")
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req) as response, open(zip_path, 'wb') as out_file:
        out_file.write(response.read())
        
    print("Extracting...")
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(fonts_dir)
        
    # static フォルダの中身を外に出す
    static_dir = os.path.join(fonts_dir, "static")
    if os.path.exists(static_dir):
        for f in os.listdir(static_dir):
            if f.endswith(".ttf"):
                os.rename(os.path.join(static_dir, f), os.path.join(fonts_dir, f))
                
    print("Done. Fonts available in 'fonts' directory.")

if __name__ == "__main__":
    download_and_extract_font()
