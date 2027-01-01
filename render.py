"""Render a Dokploy template the way a one-address server does.
render.py <app> <commit> <mode: one|many> [image=new ...]"""
import sys, tomllib, yaml, secrets, string, base64, re, os, pathlib, urllib.request, json
app, commit, mode, *imgs = sys.argv[1:]
base = f"https://cdn.jsdelivr.net/gh/Dokploy/templates@{commit}/blueprints/{app}/"
SEC = {}
NATIVE = {"n8n": 5678, "ghost": 2368}
NATIVE_TOML = f"""[variables]
main_domain = "${{domain}}"
[[config.domains]]
serviceName = "{app}"
port = {NATIVE.get(app, 0)}
host = "${{main_domain}}"
"""
def get(f):
    if commit == "native":  # our own template: {{NAME}} is filled at install, as the install workflow does
        if f == "template.toml": return NATIVE_TOML
        import yaml as y; t = open(f"native/{app}/docker-compose.yml").read(); host = "pod.example.com"
        for k, x in {"HOST": host, "URL": "https://" + host, "ADMIN_EMAIL": "owner@example.com", "ADMIN_PASSWORD": "CorrectHorse9Battery"}.items(): t = t.replace("{{" + k + "}}", x)
        t = re.sub(r"\{\{(\w+)\}\}", lambda m: SEC.setdefault(m.group(1), secrets.token_hex(12)), t); d = y.safe_load(t); d.pop("networks", None)
        for s in d["services"].values(): s.pop("networks", None); s.pop("labels", None)
        return y.safe_dump(d, sort_keys=False)
    if commit == "proposed": return open(f"proposed/{app}/{f}").read()
    for k in range(4):
        try: return urllib.request.urlopen(base + f, timeout=30).read().decode()
        except OSError as e: print("try", k + 1, f, e, flush=True)
    sys.exit("no template file " + f)
t = tomllib.loads(get("template.toml")); compose = yaml.safe_load(get("docker-compose.yml"))
n = [0]
def gen(m):
    k, _, a = m.group(1).partition(":")
    if k == "domain": n[0] += 1; return f"{app}-{n[0]}.pod.example.com"
    L = int(a or 16)
    if k == "password": return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(int(a or 16)))
    if k == "base64": return base64.b64encode(secrets.token_bytes(int(a or 32))).decode()
    if k == "username": return "user" + secrets.token_hex(4)
    if k == "hash": return secrets.token_hex(int(a or 8) )[:int(a or 8)] if a else secrets.token_hex(4)
    return m.group(0)
v = {}
for k, s in t["variables"].items():
    s = re.sub(r"\$\{([a-z0-9]+(?::\d+)?)\}", lambda m: v.get(m.group(1)) or gen(m), str(s))
    s = re.sub(r"\$\{(\w+)\}", lambda m: v.get(m.group(1), m.group(0)), s); v[k] = s
sub = lambda s: re.sub(r"\$\{(\w+(?::\d+)?)\}", lambda m: v.get(m.group(1)) or gen(m), str(s))
c = t.get("config", {}); env = c.get("env", {})
lines = [sub(x) for x in env] if isinstance(env, list) else [f"{k}={sub(x)}" for k, x in env.items()]
doms = [dict(d, host=sub(d["host"]), port=int(d["port"])) for d in c.get("domains", [])]
envtxt = "\n".join(lines) + "\n"
pod = "pod.example.com"
hosts = [d["host"] for d in doms]
if mode == "one":
    for h in hosts: envtxt = envtxt.replace(h, pod)
    for d in doms: d["host"] = pod
for h in {pod, *hosts}: envtxt = envtxt.replace("http://" + h, "https://" + h)
root = pathlib.Path("run"); (root / "code").mkdir(parents=True, exist_ok=True)
mounts = c.get("mounts", [])
for m in mounts:
    p = root / "files" / m["filePath"].lstrip("/"); p.parent.mkdir(parents=True, exist_ok=True); s = sub(m["content"])
    if mode == "many":
        for h in hosts: s = s.replace("http://" + h, "https://" + h)
    p.write_text(s)
for i in imgs:
    a, _, b = i.partition("="); hit = 0
    if a.startswith("dotenv:"): envtxt = re.sub(rf"(?m)^{a[7:]}=.*$", lambda m: f"{a[7:]}={b}", envtxt); assert f"{a[7:]}={b}" in envtxt; continue
    if a.startswith("env:"):
        k, _, x = a[4:].partition("."); compose["services"][k]["environment"][x] = b; continue
    for s in compose["services"].values():
        if s["image"].split(":")[0] == a: s["image"] = b; hit = 1
    assert hit, i
compose.pop("version", None)
allh = sorted({d["host"] for d in doms} | {pod})
for name, s in compose["services"].items():
    lim = ((s.get("deploy") or {}).get("resources") or {}).get("limits")
    if lim is not None: lim.setdefault("pids", 1024)
    else: s.setdefault("pids_limit", 1024)
    s.setdefault("security_opt", []).append("no-new-privileges:true")
    lab = []
    for j, d in enumerate(doms):
        if d["serviceName"] != name: continue
        r = f"app-{j+1}"
        lab += ["traefik.enable=true", "traefik.docker.network=edge", f"traefik.http.routers.{r}.rule=Host(`{d['host']}`)", f"traefik.http.routers.{r}.entrypoints=websecure", f"traefik.http.routers.{r}.tls=true", f"traefik.http.routers.{r}.service={r}", f"traefik.http.services.{r}.loadbalancer.server.port={d['port']}"]
    if lab: s["labels"] = lab; s["networks"] = ["default", "edge"]
    # only for the self-signed certificate of this check
    e = s.get("environment")
    x = ("NODE_TLS_REJECT_UNAUTHORIZED", "0")
    if lab and isinstance(e, dict): e[x[0]] = x[1]
    elif lab and isinstance(e, list): e.append("=".join(x))
compose["networks"] = {"edge": {"external": True}}
(root / "code" / ".env").write_text(envtxt)
(root / "code" / "docker-compose.yml").write_text(yaml.safe_dump(compose, sort_keys=False))
alias = {"services": {"traefik": {"image": "traefik:v3.6", "command": ["--providers.docker=true", "--providers.docker.exposedbydefault=false", "--entrypoints.websecure.address=:443", "--log.level=ERROR"], "volumes": ["/var/run/docker.sock:/var/run/docker.sock:ro"], "networks": {"edge": {"aliases": allh}}}}, "networks": {"edge": {"external": True}}}
(root / "traefik.yml").write_text(yaml.safe_dump(alias))
(root / "hosts").write_text("".join(f"127.0.0.1 {h}\n" for h in allh))
json.dump({"hosts": [d["host"] for d in doms]}, open(root / "meta.json", "w"))
print("images:", [s["image"] for s in compose["services"].values()]); print("hosts:", [(d["serviceName"], d["port"], d["host"]) for d in doms])
print("env keys:", [l.split("=")[0] + ("=" + l.split("=", 1)[1] if "http" in l else "") for l in envtxt.splitlines() if "http" in l])
