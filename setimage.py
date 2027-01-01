"""setimage.py <compose> service=image ... service!key ... : change only the image of these services, or take one key away."""
import sys, yaml
f = sys.argv[1]; d = yaml.safe_load(open(f))
for p in sys.argv[2:]:
    if "!" in p and "=" not in p: s, k = p.split("!"); print("  ", s, "without", k); del d["services"][s][k]; continue
    s, _, i = p.partition("="); print("  ", s, d["services"][s]["image"], "->", i); d["services"][s]["image"] = i
open(f, "w").write(yaml.safe_dump(d, sort_keys=False))
