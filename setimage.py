"""setimage.py <compose> service=image ... : change only the image of these services."""
import sys, yaml
f = sys.argv[1]; d = yaml.safe_load(open(f))
for p in sys.argv[2:]:
    s, _, i = p.partition("="); print("  ", s, d["services"][s]["image"], "->", i); d["services"][s]["image"] = i
open(f, "w").write(yaml.safe_dump(d, sort_keys=False))
