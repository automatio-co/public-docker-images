"""app.py <app> make|check : create an account in the app, later sign in again."""
import sys, json, requests, urllib3, time, subprocess, re
urllib3.disable_warnings()
app, what = sys.argv[1:3]
import os
B = os.environ.get("BASE")
if not B: H = json.load(open("run/meta.json"))["hosts"]; B = "https://" + H[0]
S = requests.Session(); S.verify = False
M, P = "owner@example.com", "Correct-Horse-9-Battery"
def j(m, p, ok=(200, 201, 204), **k):
    r = S.request(m, B + p, timeout=90, **k); print("  ", m, p, r.status_code, re.sub(r"\s+", " ", r.text[:160]) if r.status_code not in ok else "")
    if r.status_code not in ok: sys.exit(1)
    return r
def sh(c): return subprocess.run(c, shell=True, capture_output=True, text=True)
def dc(c): r = sh("cd run/code && docker compose " + c); print("  ", (r.stdout + r.stderr).strip()[:600]); return r
def vaultwarden():
    hdr = {"Device-Type": "8", "Bitwarden-Client-Name": "web", "Bitwarden-Client-Version": "2026.1.0"}
    import hashlib, base64
    k = hashlib.pbkdf2_hmac("sha256", P.encode(), M.encode(), 600000); h = base64.b64encode(hashlib.pbkdf2_hmac("sha256", k, P.encode(), 1)).decode()
    enc = "2." + "|".join(base64.b64encode(b"x" * n).decode() for n in (16, 64, 32))
    if what == "make":
        r = S.post(B + "/identity/accounts/register/send-verification-email", json={"email": M, "name": "Owner", "receiveMarketingEmails": False}, headers=hdr); print("   verification", r.status_code)
        body = {"email": M, "name": "Owner", "masterPasswordHash": h, "masterPasswordHint": None, "userSymmetricKey": enc, "kdf": 0, "kdfIterations": 600000, "userAsymmetricKeys": {"publicKey": "AAAA", "encryptedPrivateKey": enc}}
        if r.ok and r.text.strip('"'): body["emailVerificationToken"] = r.text.strip('"')
        j("POST", "/identity/accounts/register/finish", json=body, headers=hdr)
    t = j("POST", "/identity/connect/token", data={"grant_type": "password", "username": M, "password": h, "scope": "api offline_access", "client_id": "web", "deviceType": 9, "deviceIdentifier": "11111111-1111-4111-8111-111111111111", "deviceName": "chrome"}, headers=hdr).json()
    a = dict(hdr, Authorization="Bearer " + t["access_token"])
    if what == "make": j("POST", "/api/folders", json={"name": enc}, headers=a)
    if what == "check":
        open_ = "CLOSED" not in os.environ
        r = requests.post(B + "/identity/accounts/register/send-verification-email", json={"email": "stranger@example.com", "name": "Stranger", "receiveMarketingEmails": False}, headers=hdr, verify=False, timeout=60); print("   sign-up of a stranger", r.status_code, r.text[:160], "expected open" if open_ else "expected closed"); assert r.ok == open_
    s = j("GET", "/api/sync", headers=a).json(); f = s.get("folders") or s.get("Folders"); print("   folders", len(f)); assert len(f) == 1
def uptimekuma():
    if what == "make":
        i = S.get(B + "/setup-database-info"); print("   setup-database-info", i.status_code, i.text[:100])
        j("POST", "/setup-database", json={"dbConfig": {"type": "sqlite"}}); time.sleep(25)
    r = sh(f"NODE_TLS_REJECT_UNAUTHORIZED=0 node kuma.cjs {B} {what} owner '{P}'"); print("  ", r.stdout, r.stderr[:500]); sys.exit(r.returncode)
def nextauth(extra={}):
    c = j("GET", "/api/auth/csrf").json()["csrfToken"]
    j("POST", "/api/auth/callback/credentials", data=dict({"csrfToken": c, "email": M, "password": P, "callbackUrl": B, "json": "true"}, **extra))
    s = j("GET", "/api/auth/session").json(); print("   session", s.get("user", {}).get("email"), s.get("user", {}).get("role")); assert s["user"]["email"] == M
def calcom():
    if what == "make": j("POST", "/api/auth/setup", json={"username": "owner", "full_name": "Owner", "email_address": M, "password": P})
    nextauth()
    if what == "make": return
    def signup(n): return requests.post(B + "/api/auth/signup", json={"username": f"stranger{n}", "email": f"stranger{n}@example.com", "password": P, "language": "en"}, verify=False, timeout=60)
    def page(): r = requests.get(B + "/signup", verify=False, timeout=60, allow_redirects=False); return r.status_code, r.headers.get("location")
    if "CLOSED" in os.environ:
        r = signup(50); print("   sign-up of a stranger", r.status_code, r.text[:120], page()); assert r.status_code == 403; return
    r = signup(1); print("   sign-up before", r.status_code, r.text[:120], page()); assert r.status_code in (200, 201)
    t = S.get(B + "/settings/admin/flags").text; print("   admin page asks for two-step sign-in:", "two-factor" in t.lower() or "2fa" in t.lower())
    if os.environ.get("SWITCH") != "1": return
    r = S.get(B + "/settings/admin/flags"); print("   switch page", r.status_code, r.url, "disable-signup" in r.text)
    r = S.post(B + "/api/trpc/admin/toggleFeatureFlag?batch=1", json={"0": {"json": {"slug": "disable-signup", "enabled": True}}}); print("   switch", r.status_code, r.text[:200]); assert r.ok
    for n in range(25):
        r = signup(10 + n)
        if r.status_code == 403: break
        time.sleep(15)
    print("   sign-up after", r.status_code, r.text[:120], page(), "seconds", n * 15); assert r.status_code == 403
def appsmith():
    h = {"X-Requested-By": "Appsmith", "Origin": B}
    for n in range(60):
        r = S.get(B + "/api/v1/health", headers=h)
        if r.status_code == 200: break
        time.sleep(3)
    print("   server ready after", n * 3, "s more:", r.status_code)
    S.get(B + "/api/v1/users/me", headers=h); x = S.cookies.get("XSRF-TOKEN")
    if x: h["X-XSRF-TOKEN"] = x
    if what == "make": j("POST", "/api/v1/users/super", ok=(200, 201, 302), data={"email": M, "password": P, "name": "Owner", "allowCollectingAnonymousData": "false", "signupForNewsletter": "false"}, headers=h, allow_redirects=False); S.cookies.clear(); S.get(B + "/api/v1/users/me", headers=h); h["X-XSRF-TOKEN"] = S.cookies.get("XSRF-TOKEN") or ""
    r = j("POST", "/api/v1/login", ok=(200, 302), data={"username": M, "password": P}, headers=h, allow_redirects=False); print("   to", r.headers.get("location"))
    d = j("GET", "/api/v1/users/me", headers=h).json()["data"]; print("   me", d.get("email"), d.get("isSuperUser"), d.get("version")); assert d["email"] == M
def baserow():
    if what == "make": j("POST", "/api/user/", json={"name": "Owner", "email": M, "password": P, "language": "en", "authenticate": True})
    r = j("POST", "/api/user/token-auth/", json={"email": M, "password": P}).json(); print("   user", r["user"]["username"], "staff", r["user"].get("is_staff"))
    a = {"Authorization": "JWT " + (r.get("access_token") or r["token"])}
    if what == "make": j("POST", "/api/workspaces/", json={"name": "Kept"}, headers=a)
    w = j("GET", "/api/workspaces/", headers={"Authorization": "JWT " + (r.get("access_token") or r["token"])}).json(); print("   workspaces", [x["name"] for x in w]); assert "Kept" in [x["name"] for x in w]
def strapi():
    if what == "make": j("POST", "/admin/register-admin", json={"firstname": "Owner", "lastname": "One", "email": M, "password": P})
    r = j("POST", "/admin/login", json={"email": M, "password": P}).json(); print("   admin", r["data"]["user"]["email"])
def typebot():
    for h in H: 
        r = S.get("https://" + h + "/", allow_redirects=True); print("   page", h, r.status_code, r.url, re.findall(r"<title[^>]*>([^<]*)", r.text)[:1])
    r = S.get(B + "/api/auth/csrf"); 
    if r.ok and "csrfToken" in r.text:
        r = S.post(B + "/api/auth/signin/nodemailer", data={"csrfToken": r.json()["csrfToken"], "email": "typebot@example.com", "callbackUrl": B, "json": "true"}, allow_redirects=False); print("   sign-in by mail", r.status_code, r.headers.get("location"), r.text[:200])
        r = S.get(B + "/api/auth/providers"); print("   ways to sign in", r.text[:300])
    for _ in range(30):
        if "User" in sh("cd run/code && docker compose exec -T typebot-db psql -U typebot -c '\\dt'").stdout: break
        time.sleep(5)
    if what == "make": dc("""exec -T typebot-db psql -U typebot -c "insert into \\"User\\"(id,email,name,\\"updatedAt\\") values('u1','owner@example.com','Owner',now())" """)
    o = dc("""exec -T typebot-db psql -U typebot -tc "select email from \\"User\\" " """); assert M in o.stdout
def outline():
    for h in H:
        r = S.get("https://" + h + "/", allow_redirects=True); print("   page", h, r.status_code, r.url, re.findall(r"<title[^>]*>([^<]*)", r.text)[:1])
    r = S.get(B + "/auth/oidc", allow_redirects=True); print("   sign-in", r.status_code, r.url[:120], re.findall(r"<title[^>]*>([^<]*)", r.text)[:1], [x.url.split("?")[0] for x in r.history])
    a = re.search(r'action="([^"]+)"', r.text)
    if not a: print("   NO SIGN-IN FORM:", re.sub(r"<[^>]+>|\s+", " ", r.text)[-300:]); sys.exit(3)
    import html, urllib.parse
    u = urllib.parse.urljoin(r.url, html.unescape(a.group(1)))
    r = S.post(u, data={"login": "admin@example.com", "password": "password"}, allow_redirects=True); print("   after", r.status_code, r.url[:140], [x.url.split("?")[0] for x in r.history])
    tok = S.cookies.get("accessToken"); hd = {"Authorization": "Bearer " + (tok or "")}
    i = j("POST", "/api/auth.info", headers=hd, json={}).json()["data"]; print("   user", i["user"]["email"] if "email" in i["user"] else i["user"]["name"], i["user"].get("role"))
    if what == "make": j("POST", "/api/collections.create", headers=hd, json={"name": "Kept"})
    c = [x["name"] for x in j("POST", "/api/collections.list", headers=hd, json={}).json()["data"]]; print("   collections", c); assert "Kept" in c
def setting(k):
    t = os.environ.get("APP_ENV") or open("run/code/.env").read()
    return re.search(rf"^{k}=(.*)$", t, re.M).group(1).strip().strip('"')
def rails(path, fields):
    r = S.get(B + path); print("   page", path, r.status_code, re.findall(r"<title[^>]*>([^<]*)", r.text)[:1])
    form = next((f for f in re.findall(r"(?s)<form.*?</form>", r.text) if "password" in f), "")
    t = re.search(r'name="authenticity_token"[^>]*value="([^"]+)"', form) or re.search(r'name="csrf-token" content="([^"]+)"', r.text)
    print("   fields", re.findall(r'name="([^"]+)"', form), "token", bool(t))
    return S.post(B + {"/registration/new": "/registration", "/sessions/new": "/sessions"}[path], data=dict(fields, authenticity_token=t.group(1) if t else ""), headers={"Origin": B, "Referer": B + path}, allow_redirects=False)
def sure():
    P = "Correct-Horse-9-Battery!"  # it wants a special character
    if what == "make":
        r = rails("/registration/new", {"user[email]": M, "user[password]": P, "user[password_confirmation]": P}); print("   register", r.status_code, r.headers.get("location"), [re.sub(r"<[^>]+>|\s+", " ", x).strip()[:300] for x in re.findall(r"(?s)text-red-600.*?</div>|<h1.*?</h1>|role=.alert.*?</div>", r.text)]); assert r.status_code == 302
        S.cookies.clear()
    r = rails("/sessions/new", {"email": M, "password": P}); print("   sign in", r.status_code, r.headers.get("location")); assert r.status_code in (302, 303) and "sessions" not in r.headers["location"]
    r = S.get(B + "/"); print("   after", r.status_code, r.url, re.findall(r"<title[^>]*>([^<]*)", r.text)[:1]); assert r.ok and "sessions/new" not in r.url
    S.cookies.clear(); r = rails("/sessions/new", {"email": M, "password": "wrong-password"}); print("   wrong password", r.status_code, r.headers.get("location")); assert r.status_code != 302 or "sessions" in r.headers.get("location", "")
    if what == "make": return
    # Sign-up is open to everyone who has the address; its owner can close it.
    S.cookies.clear(); r = S.get(B + "/registration/new", allow_redirects=False); print("   sign-up before", r.status_code); assert r.status_code == 200
    rails("/sessions/new", {"email": M, "password": P}); r = S.get(B + "/settings/hosting"); words = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
    print("   settings", r.status_code, r.url, [w in words for w in ("Self-Hosting", "Invite Codes", "Onboarding")], "choice", re.findall(r'(?s)<select[^>]*setting\[onboarding_state\].*?</select>', r.text)[:1])
    t = re.search(r'name="csrf-token" content="([^"]+)"', r.text).group(1)
    r = S.post(B + "/settings/hosting", data={"_method": "patch", "setting[onboarding_state]": "closed"}, headers={"X-CSRF-Token": t, "Origin": B, "Referer": B + "/settings/hosting"}, allow_redirects=False); print("   close", r.status_code, r.headers.get("location")); assert r.status_code in (302, 303)
    S.cookies.clear(); r = S.get(B + "/registration/new", allow_redirects=False); print("   sign-up after", r.status_code, r.headers.get("location")); assert r.status_code == 302 and "session" in r.headers["location"]
def filebrowserquantum():
    import urllib.parse
    r = S.get(B + "/api/resources", params={"path": "/", "source": "Files"}); print("   without sign-in", r.status_code); assert r.status_code in (401, 403)
    r = j("POST", "/api/auth/login", params={"username": "admin"}, headers={"X-Password": urllib.parse.quote(setting("FILEBROWSER_ADMIN_PASSWORD"))}); tok = r.text.strip().strip('"'); h = {"Authorization": "Bearer " + tok}
    u = j("GET", "/api/users", params={"username": "self"}, headers=h).json(); print("   user", u.get("username"), "admin", (u.get("permissions") or {}).get("admin"))
    q = {"path": "/kept.txt", "source": "Files"}
    if what == "make": j("POST", "/api/resources", params=q, data=b"kept after a restart", headers=h)
    r = j("GET", "/api/resources/download", params={"source": "Files", "file": "/kept.txt"}, headers=h); print("   file", r.text[:40]); assert r.text == "kept after a restart"
globals()[app.replace("-", "")](); print("   OK", app, what)
