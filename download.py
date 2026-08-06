import os
import yt_dlp

def download_video(url: str, output_dir: str = "data/temp") -> str:
    """
    Downloads a YouTube video using yt_dlp.
    Returns the path to the downloaded video file (mp4).
    """
    os.makedirs(output_dir, exist_ok=True)
    
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': os.path.join(output_dir, 'video_%(id)s.%(ext)s'),
        'merge_output_format': 'mp4',
        'quiet': False,
    }
    
    print(f"Downloading video from {url}...")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info_dict = ydl.extract_info(url, download=True)
        # ydl.prepare_filename might return the original video extension before merge
        # but yt-dlp will automatically change the extension to .mp4 after merge
        filename = ydl.prepare_filename(info_dict)
        base, ext = os.path.splitext(filename)
        if ext != '.mp4':
            filename = base + '.mp4'
            
        print(f"Download completed: {filename}")
        return filename

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        url = sys.argv[1]
        print(f"Final video path: {download_video(url)}")
    else:
        print("Usage: python download.py <youtube_url>")
