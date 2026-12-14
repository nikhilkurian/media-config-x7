
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse

SOURCE_URL = os.environ.get("SOURCE_URL", "").strip()
OUTPUT_FILE = Path("ssiptv_movies_vod_all.m3u")


def download_playlist():
    if urlparse(SOURCE_URL).scheme not in ("http", "https"):
        raise ValueError("Configure a valid SOURCE_URL")

    request = Request(
        SOURCE_URL,
        headers={"User-Agent": "PlaylistSync/1.0"}
    )

    with urlopen(request, timeout=120) as response:
        content = response.read(50_000_001)

    if len(content) > 50_000_000:
        raise ValueError("Source playlist is too large")

    content = content.decode("utf-8-sig")

    if not content.lstrip().startswith("#EXTM3U"):
        raise ValueError("Invalid source playlist")

    return content


def convert_playlist(content):
    output = ["#EXTM3U"]
    pending = None
    extra = []
    count = 0

    for line in content.splitlines():
        line = line.strip()

        if not line:
            continue

        if line.startswith("#EXTINF:"):
            if pending is not None:
                raise ValueError("Incomplete playlist entry")

            # Find the separator outside quoted attributes
            quoted = False
            separator = None

            for i, char in enumerate(line):
                if char == '"':
                    quoted = not quoted
                elif char == "," and not quoted:
                    separator = i
                    break

            if separator is None:
                raise ValueError("Invalid EXTINF entry")

            metadata = line[:separator]
            title = line[separator + 1:].strip()

            # Remove any existing type attribute
            metadata = re.sub(
                r'\s+type\s*=\s*"[^"]*"',
                "",
                metadata,
                flags=re.IGNORECASE
            )

            # Set duration to zero
            metadata = re.sub(
                r"^#EXTINF:[^\s]+",
                "#EXTINF:0",
                metadata
            )

            # Mark the entry as video on demand
            pending = f'{metadata} type="video",{title}'
            extra = []

        elif line.startswith("#"):
            if pending is not None:
                extra.append(line)

        elif pending is not None:
            video_url = urljoin(SOURCE_URL, line)

            if urlparse(video_url).scheme not in ("http", "https"):
                raise ValueError("Invalid video URL")

            output.append(pending)
            output.extend(extra)
            output.append(video_url)

            pending = None
            extra = []
            count += 1

    if pending is not None:
        raise ValueError("Incomplete final entry")

    if count == 0:
        raise ValueError("No valid videos found")

    return "\n".join(output) + "\n", count


def main():
    print("Downloading source playlist...")

    source = download_playlist()
    converted, count = convert_playlist(source)

    if OUTPUT_FILE.exists():
        previous = OUTPUT_FILE.read_text(encoding="utf-8")
        old_count = previous.count("#EXTINF:")

        print(f"Previous entries: {old_count}")

        # Protect against unexpectedly truncated downloads
        if old_count and count < old_count * 0.5:
            raise ValueError(
                "Playlist has lost more than 50% of its entries. "
                "Keeping previous version."
            )

        if previous == converted:
            print("No changes detected.")
            return

    temporary = OUTPUT_FILE.with_suffix(".tmp")
    temporary.write_text(converted, encoding="utf-8")
    temporary.replace(OUTPUT_FILE)

    print(f"Successfully updated {count} video entries.")


if __name__ == "__main__":
    main()
