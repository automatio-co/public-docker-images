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
def read_toml(x):
    try: return tomllib.loads(x)
    except tomllib.TOMLDecodeError:  # Dokploy's own reader (npm "toml" 5.0.1) takes some files the strict one refuses
        import subprocess; d = "/tmp/tomlreader"; subprocess.run(f"mkdir -p {d} && cd {d} && npm init -y && npm i toml@5.0.1", shell=True, capture_output=True)
        return json.loads(subprocess.run(["node", "-e", "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>console.log(JSON.stringify(require('/tmp/tomlreader/node_modules/toml').parse(s))))"], input=x, capture_output=True, text=True, check=True).stdout)
t = read_toml(get("template.toml")); compose = yaml.safe_load(get("docker-compose.yml"))
n = [0]
GEN = {'domain', 'password', 'base64', 'username', 'hash', 'email', 'uuid', 'timestamp', 'randomPort', 'jwt'}
def gen(m):
    k, _, a = m.group(1).partition(":")
    if k not in GEN: return m.group(0)
    if k == "domain": n[0] += 1; return f"{app}-{n[0]}.pod.example.com"
    if k == "password": return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(int(a or 16)))
    if k == "base64": return base64.b64encode(secrets.token_bytes(int(a or 32))).decode()
    if k == "username": return "user" + secrets.token_hex(4)
    if k == "hash": return secrets.token_hex(int(a or 8) )[:int(a or 8)] if a else secrets.token_hex(4)
    if k == "email": return "user" + secrets.token_hex(4) + "@example.com"
    if k == "uuid": import uuid; return str(uuid.uuid4())
    if k == "timestamp": import time; return str(int(time.time() * 1000)) if not a else a
    if k == "randomPort": return str(20000 + secrets.randbelow(20000))
    if k == "jwt": return jwt(a)
    return m.group(0)
def jwt(a):  # jwt, jwt:<length>, jwt:<secret variable>[:<payload variable>]
    import hmac, hashlib, time
    if a.isdigit(): return secrets.token_hex(int(a))
    sv, _, pv = a.partition(":"); b = lambda x: base64.urlsafe_b64encode(x).decode().rstrip("=")
    body = b(b'{"alg":"HS256","typ":"JWT"}') + "." + b((v.get(pv) or json.dumps({"iss": "dokploy", "iat": int(time.time()), "exp": 1893456000})).encode())
    return body + "." + b(hmac.new((v.get(sv) or secrets.token_hex(16)).encode(), body.encode(), hashlib.sha256).digest())
v = {}
for k, s in t.get("variables", {}).items():
    s = re.sub(r"\$\{([a-zA-Z0-9]+(?::\w+)*)\}", lambda m: v.get(m.group(1)) or gen(m), str(s))
    s = re.sub(r"\$\{(\w+)\}", lambda m: v.get(m.group(1), m.group(0)), s); v[k] = s
sub = lambda s: re.sub(r"\$\{(\w+(?::\w+)*)\}", lambda m: v.get(m.group(1)) or gen(m), str(s))
c = t.get("config", {}); env = c.get("env", {})
lines = [sub(x) for x in env] if isinstance(env, list) else [f"{k}={sub(x)}" for k, x in env.items()]
doms = [dict(d, host=sub(d.get("host") or "${domain}"), port=int(d["port"])) for d in c.get("domains", [])]
envtxt = "\n".join([f"APP_NAME={app}", *lines]) + "\n"  # Dokploy writes APP_NAME too
pod = "pod.example.com"
hosts = [d["host"] for d in doms]
if mode == "one":
    for h in hosts: envtxt = envtxt.replace(h, pod)
    for d in doms: d["host"] = pod
plain = "plain" in imgs; imgs = [i for i in imgs if i != "plain"]  # leave out the self-signed certificate setting below: some apps read it
only = [i[5:] for i in imgs if i.startswith("only=")]; imgs = [i for i in imgs if not i.startswith("only=")]
if only: doms = [d for d in doms if f"{d['serviceName']}:{d['port']}" in only]; assert doms, only
for h in {pod, *hosts}: envtxt = envtxt.replace("http://" + h, "https://" + h)
root = pathlib.Path("run"); (root / "code").mkdir(parents=True, exist_ok=True)
mounts = [m for m in c.get("mounts", []) if m.get("filePath")]  # the others name a volume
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
    if "no-new-privileges:true" not in s.setdefault("security_opt", []): s["security_opt"].append("no-new-privileges:true")
    lab = []
    for j, d in enumerate(doms):  # Dokploy adds the path of a domain to its rule, and the longer rule wins
        if d["serviceName"] != name: continue
        r = f"app-{j+1}"
        lab += ["traefik.enable=true", "traefik.docker.network=edge", f"traefik.http.routers.{r}.rule=Host(`{d['host']}`)" + (f" && PathPrefix(`{d['path']}`)" if d.get("path") not in (None, "", "/") else ""), f"traefik.http.routers.{r}.entrypoints=websecure", f"traefik.http.routers.{r}.tls=true", f"traefik.http.routers.{r}.service={r}", f"traefik.http.services.{r}.loadbalancer.server.port={d['port']}"]
        if d.get("stripPath"): lab += [f"traefik.http.middlewares.{r}.stripprefix.prefixes={d['path']}", f"traefik.http.routers.{r}.middlewares={r}"]
    if lab:  # keeps the networks its template names, as an install does
        s["labels"] = lab; own = s.get("networks") or ["default"]
        s["networks"] = {**own, "edge": None} if isinstance(own, dict) else [*own, "edge"]
    # only for the self-signed certificate of this check
    e = s.get("environment")
    x = ("NODE_TLS_REJECT_UNAUTHORIZED", "0")
    if plain: pass
    elif lab and isinstance(e, dict): e[x[0]] = x[1]
    elif lab and isinstance(e, list): e.append("=".join(x))
nets = {k: {} if (x or {}).get("external") else x for k, x in (compose.get("networks") or {}).items()}  # an outside network is not on a test machine
compose["networks"] = {**nets, "edge": {"external": True}}
(root / "code" / ".env").write_text(envtxt)
(root / "code" / "docker-compose.yml").write_text(yaml.safe_dump(compose, sort_keys=False))
alias = {"services": {"traefik": {"image": "traefik:v3.6", "command": ["--providers.docker=true", "--providers.docker.exposedbydefault=false", "--entrypoints.websecure.address=:443", "--log.level=ERROR", "--providers.file.directory=/dynamic", "--providers.file.watch=true"], "volumes": ["/var/run/docker.sock:/var/run/docker.sock:ro", "/tmp/dynamic:/dynamic:ro"], "networks": {"edge": {"aliases": allh}}}}, "networks": {"edge": {"external": True}}}
(root / "traefik.yml").write_text(yaml.safe_dump(alias))
(root / "hosts").write_text("".join(f"127.0.0.1 {h}\n" for h in allh))
json.dump({"hosts": [d["host"] for d in doms]}, open(root / "meta.json", "w"))
print("images:", [s.get("image") for s in compose["services"].values()]); print("hosts:", [(d["serviceName"], d["port"], d["host"]) for d in doms])
print("env keys:", [l.split("=")[0] + ("=" + l.split("=", 1)[1] if "http" in l else "") for l in envtxt.splitlines() if "http" in l and "=" in l])
