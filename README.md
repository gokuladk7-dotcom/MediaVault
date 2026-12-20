# MediaVault

Organize saved links offline and back up authorized media from direct HTTPS links. Search collections, check file integrity and keep duplicate content from using extra disk space.

**Early preview · MIT · Single-user · Local SQLite**

![MediaVault with fictional data](docs/preview.png)

## Install and run

Install 64-bit Python 3.12 with Python on PATH and use a current browser such as Edge. Target platforms are Windows 10 and 11. Download and extract the source ZIP or use PowerShell.

```powershell
git clone https://github.com/gokuladk7-dotcom/MediaVault.git
cd MediaVault
python app.py
```

No pip packages are needed. On Windows you can also double-click Start.cmd. Keep the terminal open. If no browser opens, visit http://127.0.0.1:8742/ on the same computer. Press Ctrl+C in the terminal to stop. Run one copy at a time.

Data stays in `%LOCALAPPDATA%\MediaVault` on Windows or `~/.local/share/MediaVault` elsewhere. Local files are unencrypted. Use a trusted account. Back up before updating.

## First steps

1. In **Import**, choose a collection. Paste whitespace-separated URLs or select a UTF-8 TXT, CSV or JSON file up to 5 MB. For an official Instagram export, unpack it locally and select the saved posts JSON. The importer finds URL strings in nested structures. It may include other links from the selected file. Review them before downloading.
2. Host names normalize to lowercase and fragments are dropped. Query strings remain distinct. The first collection keeps a duplicate. Use Move to change it. Search by URL, collection or filename and filter by status. Export manifest includes the entire selected collection, omitting query strings. Paths can still be private.
3. Only download media you own or have permission to copy. Confirm each request. Respect copyright, service terms and rate limits. A download contacts the source directly, revealing your IP and the requested URL. No cookies, logins, DRM bypass, redirects or social page extraction. Supported direct HTTPS responses include JPEG, PNG, WebP, GIF, MP4, WebM, MP3, Ogg and M4A. Maximum 4 GiB per file. One transfer runs at a time.
4. Retry interrupted transfers. A server supporting byte ranges and a strong ETag can resume a partial file. Otherwise the download starts over. Expiry checks recognize common timestamp parameters and AWS/Google signed URL dates. Replace expired links with fresh authorized ones. Wait before retrying rate limits.
5. Use **Open folder** on Windows to find files named by SHA-256. Verify compares the current bytes with the original local hash. A matching hash does not establish the source's authenticity. Codecs optionally uses an updated ffprobe from FFmpeg on PATH. Avoid untrusted files. Some containers cannot be probed through a pipe.
6. Removing a bookmark preserves finished files. Back up the complete data folder with the app stopped. The database contains full URLs, potentially including private query parameters. Never publish it. No automatic cloud sync, encryption or scheduled backup.

## Maintenance

[Developer guide](docs/development.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Roadmap](ROADMAP.md) · [Changes](CHANGELOG.md) · [License](LICENSE)
