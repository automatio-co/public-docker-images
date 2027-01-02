"""probe.py <app> : what a visitor who only has the address sees and may do."""
import sys, re, json, subprocess, html, requests, urllib3
urllib3.disable_warnings(); app = sys.argv[1]; B = "https://pod.example.com"
S = requests.Session(); S.verify = False; S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) Chrome/143.0.0.0"
def sh(c, t=200): r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t); return r.stdout + r.stderr
def dc(c): return sh("cd run/code && docker compose " + c)
env = dict(l.split("=", 1) for l in open("run/code/.env").read().splitlines() if "=" in l)
def q(m, p, **k):
    try: r = requests.request(m, B + p, verify=False, timeout=60, **k)
    except Exception as e: print("  ", m, p, type(e).__name__); return None
    print("  ", m, p, r.status_code, re.sub(r"\s+", " ", r.text[:170])); return r
r = S.get(B + "/", timeout=60); print("FIRST PAGE", r.status_code, r.url, "|", "|".join(re.findall(r"<title[^>]*>([^<]*)", r.text)[:1]))
d = sh("google-chrome --headless=new --no-sandbox --ignore-certificate-errors --window-size=1280,900 --virtual-time-budget=25000 --dump-dom " + B + "/ 2>/dev/null")
t = re.sub(r"<(script|style|svg|noscript)\b.*?</\1>", " ", d, flags=re.S); print("TEXT", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))[:420])
print("FIELDS", re.findall(r'<input[^>]*?(?:name|placeholder|type)="([^"]*)"', d)[:12])
def searxng(): q("GET", "/search?q=berlin"); q("GET", "/preferences")
def rss_bridge(): q("GET", "/?action=list"); q("GET", "/?action=display&bridge=FeedMergeBridge&format=Json")
def ntfy(): q("POST", "/some-topic", data="hello"); q("GET", "/some-topic/json?poll=1")
def libretranslate(): q("GET", "/languages"); q("POST", "/translate", json={"q": "Hello", "source": "en", "target": "de"})
def couchdb():
    q("GET", "/"); q("GET", "/_all_dbs"); q("PUT", "/strangers"); a = (env["COUCHDB_USER"], env["COUCHDB_PASSWORD"]); r = requests.get(B + "/_all_dbs", auth=a, verify=False); print("   with the login of the install", r.status_code)
obsidian_livesync = couchdb
def clickhouse():
    q("GET", "/?query=SELECT%201"); q("GET", "/play"); u = "/?query=SELECT%20currentUser()"; r = requests.get(B + u, auth=(env["CLICKHOUSE_USER"], env["CLICKHOUSE_PASSWORD"]), verify=False); print("   with the login of the install", r.status_code, len(r.text.strip()) > 0)
def qdrant(): q("GET", "/collections"); q("GET", "/dashboard"); r = requests.get(B + "/collections", headers={"api-key": env["QDRANT_API_KEY"]}, verify=False); print("   with the key of the install", r.status_code)
def meilisearch(): q("GET", "/indexes"); print("   MEILI_ENV", env.get("MEILI_ENV")); r = requests.get(B + "/indexes", headers={"Authorization": "Bearer " + env["MEILI_MASTER_KEY"]}, verify=False); print("   with the key of the install", r.status_code)
def netdata(): q("GET", "/api/v1/info"); q("GET", "/v1/"); q("GET", "/api/v1/data?chart=system.cpu&points=1")
def syncthing():
    r = S.get(B + "/"); c = {k: v for k, v in S.cookies.items()}; h = {"X-" + k: v for k, v in c.items() if k.startswith("CSRF")}
    for p in ("/rest/system/status", "/rest/config/gui"): r = S.get(B + p, headers=h); print("   GET", p, r.status_code, re.sub(r"\s+", " ", re.sub(r'("apiKey": ")[^"]+', r"\1...", r.text))[:200])
def grist():
    q("GET", "/"); q("GET", "/api/orgs"); q("GET", "/admin"); q("GET", "/boot"); q("POST", "/api/docs", json={})
    l = dc("logs grist"); print("   boot key in the log:", bool(re.search(r"boot.?key", l, re.I))); print("  ", "\n   ".join(re.sub(r"[0-9a-zA-Z_-]{24,}", "<key>", x)[:200] for x in l.splitlines() if re.search("boot", x, re.I)))
def passbolt():
    q("GET", "/auth/login"); q("GET", "/users/register"); q("GET", "/setup/install")
    g = requests.Session(); g.verify = False; g.get(B + "/auth/login"); c = g.cookies.get("csrfToken"); r = g.post(B + "/users/register.json", json={"username": "stranger@example.com", "profile": {"first_name": "S", "last_name": "T"}}, headers={"X-CSRF-Token": c or ""}); print("   a stranger registers", r.status_code, re.sub(r"\s+", " ", r.text)[:260])
    o = dc("exec -T passbolt su -s /bin/bash -c '/usr/share/php/passbolt/bin/cake passbolt register_user -u owner@example.com -f Own -l Er -r admin' www-data"); print("   the command:", re.sub(r"[0-9a-f-]{36}", "<id>", re.sub(r"\s+", " ", o))[-420:])
def barrage(): q("GET", "/login")
def glance(): print("   users in the config:", bool(re.search(r"(?m)^auth:", sh("cat run/files/app/config/*.yml"))))
f = globals().get(app.replace("-", "_"))
print("ASKED"); f() if f else None
