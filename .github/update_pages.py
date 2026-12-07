"""Replace (or append) this plugin's entry in the shared plugin source index.yml.

update_pages.py <built index.yml> <zip URL> <shared index.yml>
"""

import re
import sys

built, url, shared = sys.argv[1:4]
with open(built) as f:
    entry = f.read().rstrip("\n")
entry = re.sub(r"(?m)^  path: .*$", f"  path: {url}", entry)
plugin_id = re.match(r"- id: (\S+)", entry).group(1)

with open(shared) as f:
    content = f.read()
pattern = rf"- id: {re.escape(plugin_id)}\b.*?(?=\n- |\Z)"
if re.search(pattern, content, flags=re.DOTALL):
    content = re.sub(pattern, lambda _: entry, content, flags=re.DOTALL)
else:
    content = content.rstrip("\n") + "\n" + entry + "\n"
with open(shared, "w") as f:
    f.write(content)
