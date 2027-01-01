"""app.py <app> make|check : create an account in the app, later sign in again."""
import sys, json, requests, urllib3, time, subprocess, re
urllib3.disable_warnings()
app, what = sys.argv[1:3]
import os
B = os.environ.get("BASE")
if not B: H = json.load(open("run/meta.json"))["hosts"]; B = "https://" + H[0]
S = requests.Session(); S.verify = False; S.headers['User-Agent'] = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'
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
def n8n():
    P = "CorrectHorse9Battery"; hd = {"browser-id": "check"}
    st = j("GET", "/rest/settings").json()["data"]; print("   version", st.get("versionCli"), "setup page", st["userManagement"]["showSetupOnFirstLoad"]); assert not st["userManagement"]["showSetupOnFirstLoad"]
    r = S.post(B + "/rest/owner/setup", json={"email": "stranger@example.com", "firstName": "A", "lastName": "B", "password": "Stranger9Battery"}, headers=hd); print("   a stranger's setup", r.status_code); assert r.status_code >= 400
    j("POST", "/rest/login", json={"emailOrLdapLoginId": M, "password": P}, headers=hd)
    if what == "make":
        hook = {"id": "a1", "name": "Webhook", "type": "n8n-nodes-base.webhook", "typeVersion": 2, "position": [0, 0], "webhookId": "kept-hook", "parameters": {"path": "kept", "responseMode": "lastNode", "options": {}}}
        code = {"id": "a2", "name": "Code", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [200, 0], "parameters": {"jsCode": "return [{json:{kept: 6*7}}]"}}
        w = j("POST", "/rest/workflows", json={"name": "Kept", "nodes": [hook, code], "connections": {"Webhook": {"main": [[{"node": "Code", "type": "main", "index": 0}]]}}, "settings": {}, "active": False}, headers=hd).json()["data"]
        j("POST", f"/rest/workflows/{w['id']}/activate", json={"versionId": w.get("versionId")}, headers=hd)
        j("POST", "/rest/credentials", json={"name": "Kept key", "type": "httpHeaderAuth", "data": {"name": "X-A", "value": "kept-value"}}, headers=hd); time.sleep(3)
    w = [x for x in j("GET", "/rest/workflows", headers=hd).json()["data"] if x["name"] == "Kept"]; print("   workflow", len(w), "active", w and (w[0].get("active") or bool(w[0].get("activeVersionId")))); assert w
    c = [x for x in j("GET", "/rest/credentials", headers=hd).json()["data"] if x["name"] == "Kept key"]; assert c
    d = j("GET", f"/rest/credentials/{c[0]['id']}", params={"includeData": "true"}, headers=hd).json()["data"]; print("   saved key opens", bool(d.get("data")))
    for k in range(20):
        r = S.get(B + "/webhook/kept");
        if r.ok: break
        time.sleep(3)
    print("   webhook", r.status_code, r.text[:80]); assert r.ok and "42" in r.text
    e = j("GET", "/rest/executions", headers=hd).json()["data"]; print("   runs on record", e.get("count", len(e.get("results", []))))
def ghost():
    P = "CorrectHorse9Battery"; hd = {"Origin": B, "Accept-Version": "v6.0"}; A = "/ghost/api/admin"
    st = j("GET", A + "/authentication/setup/").json()["setup"][0]; print("   set up", st["status"], "version", j("GET", A + "/site/").json()["site"]["version"]); assert st["status"]
    r = S.post(B + A + "/authentication/setup/", json={"setup": [{"name": "X", "email": "stranger@example.com", "password": "Stranger9Battery", "blogTitle": "X"}]}, headers=hd); print("   a stranger's setup", r.status_code); assert r.status_code >= 400
    r = S.post(B + A + "/session/", json={"username": M, "password": P}, headers=hd); print("   sign in", r.status_code, r.text[:120]); assert r.status_code == 201
    if what == "make":
        j("POST", A + "/posts/?source=html", json={"posts": [{"title": "Kept", "slug": "kept", "html": "<p>written on the old version</p>", "status": "published"}]}, headers=hd)
        j("POST", A + "/members/", json={"members": [{"email": "reader@example.com", "name": "Reader"}]}, headers=hd)
        import zlib, struct; ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        png = b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress((b"\0" + b"\x20\x40\xc0" * 64) * 64)) + ch(b"IEND", b"")
        r = j("POST", A + "/images/upload/", files={"file": ("kept.png", png, "image/png")}, data={"purpose": "image"}, headers=hd).json(); open("run/img", "w").write(r["images"][0]["url"])
    r = S.get(B + "/kept/"); print("   post page", r.status_code); assert "written on the old version" in r.text
    m = j("GET", A + "/members/", headers=hd).json()["members"]; print("   members", [x["email"] for x in m]); assert m
    u = open("run/img").read(); r = S.get(u); print("   picture", r.status_code, len(r.content)); assert r.ok
def immich():
    import datetime
    if what == "make": j("POST", "/api/auth/admin-sign-up", json={"email": M, "password": P, "name": "Owner"})
    v = j("GET", "/api/server/version").json(); print("   version", v)
    t = j("POST", "/api/auth/login", json={"email": M, "password": P}).json()["accessToken"]; hd = {"Authorization": "Bearer " + t}
    from PIL import Image; import io
    if what == "make":
        im = Image.new("RGB", (640, 480), (200, 30, 30)); im.paste((20, 20, 220), (100, 100, 400, 300)); b = io.BytesIO(); im.save(b, "JPEG"); open("run/kept.jpg", "wb").write(b.getvalue()); now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        a = j("POST", "/api/assets", data={"deviceAssetId": "kept-1", "deviceId": "check", "fileCreatedAt": now, "fileModifiedAt": now, "isFavorite": "false"} if v["major"] < 3 else {"fileCreatedAt": now, "fileModifiedAt": now}, files={"assetData": ("kept.jpg", b.getvalue(), "image/jpeg")}, headers=hd).json()
        j("POST", "/api/albums", json={"albumName": "Kept", "assetIds": [a["id"]]}, headers=hd); open("run/asset", "w").write(a["id"])
    al = j("GET", "/api/albums", headers=hd).json(); print("   albums", [(x["albumName"], x.get("assetCount")) for x in al]); assert any(x["albumName"] == "Kept" for x in al)
    i = open("run/asset").read(); r = j("GET", f"/api/assets/{i}/original", headers=hd); print("   picture the same", r.content == open("run/kept.jpg", "rb").read()); assert r.content == open("run/kept.jpg", "rb").read()
    for k in range(40):
        r = S.get(B + f"/api/assets/{i}/thumbnail", headers=hd)
        if r.ok: break
        time.sleep(3)
    print("   small picture", r.status_code, len(r.content)); assert r.ok
    for k in range(40):  # the machine-learning service and the vector index
        r = S.post(B + "/api/search/smart", json={"query": "a blue rectangle"}, headers=hd, timeout=120); n = r.json().get("assets", {}).get("total") if r.ok else None
        if n: break
        time.sleep(6)
    print("   search by words", r.status_code, n, "" if r.ok else r.text[:200]); assert n
def activepieces():
    if what == "make": j("POST", "/api/v1/authentication/sign-up", json={"email": M, "password": P, "firstName": "Owner", "lastName": "Test", "trackEvents": False, "newsLetter": False})
    print("   version", S.get(B + "/api/v1/flags").json().get("CURRENT_VERSION"))
    r = j("POST", "/api/v1/authentication/sign-in", json={"email": M, "password": P}).json(); hd = {"Authorization": "Bearer " + r["token"]}; pid = r.get("projectId")
    if what == "make":
        f = j("POST", "/api/v1/flows", json={"displayName": "Kept", "projectId": pid}, headers=hd).json(); open("run/flow", "w").write(f["id"])
    l = j("GET", "/api/v1/flows", params={"projectId": pid}, headers=hd).json()["data"]; print("   flows", [x["version"]["displayName"] for x in l]); assert any(x["version"]["displayName"] == "Kept" for x in l)
    f = j("GET", "/api/v1/flows/" + open("run/flow").read(), headers=hd).json(); print("   flow opens", f["version"]["trigger"]["type"], "schema", f["version"].get("schemaVersion"))
    r = S.post(B + "/api/v1/authentication/sign-up", json={"email": "stranger@example.com", "password": P, "firstName": "A", "lastName": "B", "trackEvents": False, "newsLetter": False}); print("   a stranger signs up", r.status_code, r.text[:120])
def chatwoot():
    P = "Correct-Horse-9-Battery!"
    if what == "make":
        r = S.get(B + "/installation/onboarding"); t = re.search(r'name="authenticity_token"[^>]*value="([^"]+)"', r.text); print("   first page", r.status_code, "form", sorted(set(re.findall(r'name="([^"]+)"', r.text)))[:12])
        r = S.post(B + "/installation/onboarding", data={"authenticity_token": t.group(1) if t else "", "user[name]": "Owner", "user[company]": "Kept Ltd", "user[email]": M, "user[password]": P}, headers={"Origin": B, "Referer": B + "/installation/onboarding"}, allow_redirects=False); print("   owner made", r.status_code, r.headers.get("location")); assert r.status_code in (302, 303)
        S.cookies.clear()
    r = S.get(B + "/installation/onboarding", allow_redirects=False); print("   first page now", r.status_code, r.headers.get("location"))
    r = j("POST", "/auth/sign_in", json={"email": M, "password": P}); hd = {k: r.headers[k] for k in ("access-token", "client", "uid")}; ac = r.json()["data"]["account_id"]; A = f"/api/v1/accounts/{ac}"
    if what == "make":
        c = j("POST", A + "/contacts", json={"name": "Kept Contact", "email": "kept@example.com"}, headers=hd).json()["payload"]["contact"]
        ib = j("POST", A + "/inboxes", json={"name": "Kept inbox", "channel": {"type": "api", "webhook_url": ""}}, headers=hd).json()
        ci = j("POST", A + f"/contacts/{c['id']}/contact_inboxes", json={"inbox_id": ib["id"]}, headers=hd).json()
        cv = j("POST", A + "/conversations", json={"source_id": ci["source_id"], "inbox_id": ib["id"], "contact_id": c["id"]}, headers=hd).json()
        j("POST", A + f"/conversations/{cv['id']}/messages", json={"content": "kept words", "message_type": "outgoing"}, headers=hd); open("run/conv", "w").write(str(cv["id"]))
    l = j("GET", A + "/contacts", headers=hd).json()["payload"]; print("   contacts", [x["name"] for x in l]); assert any(x["name"] == "Kept Contact" for x in l)
    m = j("GET", A + f"/conversations/{open('run/conv').read()}/messages", headers=hd).json()["payload"]; print("   messages", [x.get("content") for x in m][:4]); assert any(x.get("content") == "kept words" for x in m)
    v = S.get(B + "/api"); print("   version", v.text[:160])
def registry():
    import hashlib
    u, p = (setting("USERNAME"), setting("PASSWORD")) if "USERNAME=" in open("run/code/.env").read() else ("docker", "password")
    r = S.get(B + "/v2/"); print("   without a login", r.status_code); assert r.status_code == 401
    r = S.get(B + "/v2/", auth=("docker", "password")); print("   with the login printed in the old template", r.status_code)
    S.auth = (u, p); j("GET", "/v2/"); blob = b"kept layer " * 1000; cfg = json.dumps({"architecture": "amd64", "os": "linux", "rootfs": {"type": "layers", "diff_ids": []}}).encode(); dg = lambda x: "sha256:" + hashlib.sha256(x).hexdigest(); T = "application/vnd.docker.distribution.manifest.v2+json"
    if what == "make":
        for x in (blob, cfg):
            r = j("POST", "/v2/kept/blobs/uploads/", ok=(202,)); l = r.headers["location"]; print("   upload at", re.sub(r"_state=[^&]+", "_state=", l)[:120]); l = l if l.startswith("http") else B + l
            r = S.put(l, params={"digest": dg(x)}, data=x, headers={"Content-Type": "application/octet-stream"}); print("   stored", r.status_code); assert r.status_code == 201
        man = json.dumps({"schemaVersion": 2, "mediaType": T, "config": {"mediaType": "application/vnd.docker.container.image.v1+json", "size": len(cfg), "digest": dg(cfg)}, "layers": [{"mediaType": "application/vnd.docker.image.rootfs.diff.tar.gzip", "size": len(blob), "digest": dg(blob)}]})
        j("PUT", "/v2/kept/manifests/one", data=man, headers={"Content-Type": T})
    print("   tags", j("GET", "/v2/kept/tags/list").json()); m = j("GET", "/v2/kept/manifests/one", headers={"Accept": T}).json(); r = j("GET", "/v2/kept/blobs/" + m["layers"][0]["digest"]); print("   layer the same", r.content == blob); assert r.content == blob
def umami():
    P = "Correct-Horse-9-Battery"
    r = S.post(B + "/api/auth/login", json={"username": "admin", "password": "umami"}); print("   the password of its manual", r.status_code)
    if what == "make":
        hd = {"Authorization": "Bearer " + r.json()["token"]}; r = S.post(B + "/api/me/password", json={"currentPassword": "umami", "newPassword": P}, headers=hd); print("   new password", r.status_code, r.text[:100]); assert r.ok
    else: assert r.status_code == 401
    hd = {"Authorization": "Bearer " + j("POST", "/api/auth/login", json={"username": "admin", "password": P}).json()["token"]}
    if what == "make":
        w = j("POST", "/api/websites", json={"name": "Kept", "domain": "kept.example.com"}, headers=hd).json(); open("run/site", "w").write(w["id"])
    w = open("run/site").read(); l = j("GET", "/api/websites", headers=hd).json(); print("   sites", [x["name"] for x in l["data"]]); assert l["data"]
    r = S.post(B + "/api/send", json={"type": "event", "payload": {"website": w, "hostname": "kept.example.com", "url": "/" + what, "title": "t", "language": "en", "screen": "1280x900", "referrer": ""}}, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"}); print("   visit counted", r.status_code, r.text[:60]); assert r.ok
    time.sleep(3); n = int(time.time() * 1000); s = j("GET", f"/api/websites/{w}/stats", params={"startAt": n - 86400000, "endAt": n + 60000}, headers=hd).json(); v = s["pageviews"]; v = v["value"] if isinstance(v, dict) else v; print("   page views", v); assert int(v) >= (1 if what == "make" else 2)
def changedetection():
    r = S.get(B + "/"); print("   opens without a login", r.status_code, "Watch" in r.text or "watch" in r.text)
    if what == "make":
        t = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', r.text).group(1)
        r = S.post(B + "/form/add/quickwatch", data={"csrf_token": t, "url": "https://example.com/kept", "tags": "", "processor": "text_json_diff", "watch_submit_button": "Watch"}, headers={"Referer": B + "/"}); print("   added", r.status_code)
    r = S.get(B + "/"); print("   kept address on the list", "example.com/kept" in r.text); assert "example.com/kept" in r.text
def trilium_next():
    r = S.get(B + "/", allow_redirects=False); print("   first page", r.status_code, r.headers.get("location"))
    if what == "make":
        r = S.post(B + "/api/setup/new-document", json={}); print("   new notebook", r.status_code); time.sleep(8)
        r = S.get(B + "/set-password"); t = re.search(r'name="_csrf"[^>]*value="([^"]*)"', r.text); r = S.post(B + "/set-password", data={"password1": P, "password2": P, **({"_csrf": t.group(1)} if t else {})}, allow_redirects=False); print("   password set", r.status_code, r.headers.get("location"))
    r = S.post(B + "/etapi/auth/login", json={"password": "wrong-password"}); print("   wrong password", r.status_code); assert r.status_code == 401
    t = j("POST", "/etapi/auth/login", json={"password": P}).json()["authToken"]; hd = {"Authorization": t}; print("   version", j("GET", "/etapi/app-info", headers=hd).json().get("appVersion"))
    if what == "make": j("POST", "/etapi/create-note", json={"parentNoteId": "root", "title": "Kept", "type": "text", "content": "<p>kept words</p>"}, headers=hd)
    l = j("GET", "/etapi/notes", params={"search": "kept words"}, headers=hd).json()["results"]; print("   notes", [x["title"] for x in l]); assert any(x["title"] == "Kept" for x in l)
def authentik():
    H = lambda: {"X-authentik-CSRF": S.cookies.get("authentik_csrf") or "", "Referer": B + "/", "Accept": "application/json"}
    def flow(slug, answers):
        u = f"/api/v3/flows/executor/{slug}/?query="; r = S.get(B + u, headers=H()); d = r.json()
        for k in range(8):
            c = d.get("component"); print("   ", slug, c, {x: y for x, y in (d.get("response_errors") or {}).items()})
            if c in ("xak-flow-redirect", "ak-stage-access-denied"): return d
            r = S.post(B + u, json=dict(answers.get(c, {}), component=c), headers=H()); d = r.json()
        return d
    for k in range(40):
        r = S.get(B + "/api/v3/flows/executor/initial-setup/?query=" if what == "make" else B + "/api/v3/root/config/", headers=H())
        if r.status_code == 200: break
        time.sleep(6)
    print("   ready", r.status_code)
    if what == "make":
        d = flow("initial-setup", {"ak-stage-prompt": {"email": M, "password": P, "password_repeat": P}}); S.cookies.clear()
    d = flow("default-authentication-flow", {"ak-stage-identification": {"uid_field": "akadmin", "password": P}, "ak-stage-password": {"password": P}}); assert d["component"] == "xak-flow-redirect"
    me = j("GET", "/api/v3/core/users/me/", headers=H()).json()["user"]; print("   signed in", me["username"], "admin", me.get("is_superuser"))
    if what == "make": j("POST", "/api/v3/core/applications/", json={"name": "Kept", "slug": "kept"}, headers=H())
    l = j("GET", "/api/v3/core/applications/", params={"superuser_full_list": "true"}, headers=H()).json()["results"]; print("   apps", [x["name"] for x in l]); assert l
    print("   version", j("GET", "/api/v3/admin/version/", headers=H()).json()["version_current"])
def penpot():
    R = "/api/rpc/command/"; hd = {"Accept": "application/json"}
    if what == "make":
        t = j("POST", R + "prepare-register-profile", json={"email": M, "password": P, "fullname": "Owner"}, headers=hd).json()
        r = j("POST", R + "register-profile", json={"token": t["token"], "fullname": "Owner", "acceptNewsletterUpdates": False}, headers=hd); S.cookies.clear()
    r = S.post(B + R + "login-with-password", json={"email": M, "password": "wrong-password"}, headers=hd); print("   wrong password", r.status_code); assert r.status_code >= 400
    u = j("POST", R + "login-with-password", json={"email": M, "password": P}, headers=hd).json(); team = u.get("defaultTeamId") or u.get("default-team-id")
    if what == "make":
        p = j("POST", R + "create-project", json={"teamId": team, "name": "Kept"}, headers=hd).json(); j("POST", R + "create-file", json={"projectId": p["id"], "name": "Kept drawing"}, headers=hd)
    l = j("POST", R + "get-projects", json={"teamId": team}, headers=hd).json(); print("   projects", [x["name"] for x in l]); p = [x for x in l if x["name"] == "Kept"]; assert p
    f = j("POST", R + "get-project-files", json={"projectId": p[0]["id"]}, headers=hd).json(); print("   files", [x["name"] for x in f]); assert f
    r = j("POST", R + "get-file", json={"id": f[0]["id"]}, headers=hd); print("   file opens", len(r.content))
def arangodb():
    r = S.get(B + "/_api/version"); print("   without a login", r.status_code); assert r.status_code == 401
    S.auth = ("root", setting("ARANGO_PASSWORD")); print("   version", j("GET", "/_api/version").json()["version"])
    if what == "make": j("POST", "/_api/collection", json={"name": "kept"}); j("POST", "/_api/document/kept", json={"_key": "one", "v": "kept words"}, ok=(201, 202))
    d = j("GET", "/_api/document/kept/one").json(); print("   row", d["v"]); assert d["v"] == "kept words"
    c = j("POST", "/_api/cursor", json={"query": "FOR d IN kept RETURN d.v"}).json()["result"]; assert c == ["kept words"]
def authorizer():
    q = lambda s, v={}, **h: S.post(B + "/graphql", json={"query": s, "variables": v}, headers=dict({"Origin": B}, **h))
    if what == "make": r = q("mutation($p:SignUpInput!){signup(params:$p){message user{id email}}}", {"p": {"email": M, "password": P + "1!", "confirm_password": P + "1!"}}); print("   sign up", r.status_code, r.text[:200])
    r = q("mutation($p:LoginInput!){login(params:$p){message access_token user{email}}}", {"p": {"email": M, "password": P + "1!"}}); print("   sign in", r.status_code, re.sub(r'"access_token":"[^"]+"', '"access_token":"…"', r.text[:900])[:200]); assert r.json()["data"]["login"]["access_token"]
    r = q("query{_users{users{email}}}", **{"x-authorizer-admin-secret": "wrong"}); print("   wrong admin word", r.text[:120])
    r = q("query{_users{users{email}}}", **{"x-authorizer-admin-secret": setting("ADMIN_SECRET")}); print("   as admin", r.text[:160]); assert M in r.text
def calibre():
    r = S.get(B + "/"); print("   without a login", r.status_code)
    r = S.get(B + "/", auth=("abc", setting("PASSWORD"))); print("   with the login", r.status_code, re.findall(r"<title[^>]*>([^<]*)", r.text)[:1]); assert r.ok
    if what == "make": dc("""exec -T -u abc calibre sh -c 'echo kept words > /tmp/kept.txt; HOME=/config calibredb add /tmp/kept.txt --title Kept --with-library /config/kept-library'""")
    r = dc("exec -T -u abc calibre sh -c 'HOME=/config calibredb list --with-library /config/kept-library; calibredb --version'"); assert "Kept" in r.stdout
def seaweedfs():
    r = S.post(B + "/kept/one.txt", files={"file": ("one.txt", b"kept words")}) if what == "make" else S.get(B + "/"); print("   a stranger without a login", "writes" if what == "make" else "reads the list", r.status_code)
    r = S.get(B + "/kept/one.txt"); print("   reads the file", r.status_code, r.text[:40]); assert r.text == "kept words"
def openclaw():
    r = S.get(B + "/"); print("   without a login", r.status_code)
    S.auth = (setting("AUTH_USERNAME"), setting("AUTH_PASSWORD")); r = S.get(B + "/"); print("   with the login", r.status_code, re.findall(r"<title[^>]*>([^<]*)", r.text)[:1]); assert r.ok
    r = S.get(B + "/healthz"); print("   health", r.status_code, r.text[:120])
    if what == "make": dc("exec -T openclaw sh -c 'mkdir -p /data/workspace && echo kept words > /data/workspace/kept.txt'")
    assert "kept words" in dc("exec -T openclaw cat /data/workspace/kept.txt").stdout
    dc("exec -T openclaw sh -c 'openclaw --version; openclaw config get gateway.auth.mode; openclaw health 2>&1 | head -5'")
globals()[app.replace("-", "_") if app.replace("-", "_") in globals() else app.replace("-", "")](); print("   OK", app, what)
