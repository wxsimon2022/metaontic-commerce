# Desktop update manifest

`latest.json` is the stable endpoint compiled into the desktop app. The app reads it
from the latest published GitHub Release:

```text
https://github.com/wxsimon2022/metaontic-commerce/releases/latest/download/latest.json
```

The release workflow generates this asset from the signed updater artifacts and
uploads it with the GitHub Release. Do not edit or commit it by hand.

The release asset URLs inside the manifest are version-pinned. Only the manifest
itself lives at a stable URL.
