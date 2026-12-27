"""PhonoTally's Saved children section in a real browser, with a fake Google sign-in and a fake Drive.
Run from anywhere:  python3 tools/phonotally-library/test/browser.test.py [screenshot-folder]
Needs: pip install playwright && playwright install chromium
"""
import functools, http.server, json, re, sys, threading
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok: passed += 1
    else: failed += 1
    print(("ok    " if ok else "FAIL  ") + name + (f"  -- {detail}" if not ok else ""), flush=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://localhost:{srv.server_port}/PHONOTALLY/"

GIS = """window.google={accounts:{oauth2:{initTokenClient:c=>({requestAccessToken:()=>setTimeout(()=>c.callback({access_token:'tok',expires_in:3600,scope:'https://www.googleapis.com/auth/drive.file'}),0)}),hasGrantedAllScopes:()=>true,revoke:(t,d)=>d&&d()}}};"""


class Drive:
    def __init__(self): self.files, self.n, self.uploads = {}, 0, 0

    def handle(self, route):
        q = route.request
        u, m = urlparse(q.url), q.method
        cors = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*"}
        if m == "OPTIONS": return route.fulfill(status=204, headers=cors)
        fid = u.path.split("/files/")[1] if "/files/" in u.path else None
        body = q.post_data_buffer or b""
        if m == "GET" and fid:
            f = self.files[fid]
            if "alt=media" in u.query: return route.fulfill(status=200, headers=cors, body=f["_c"])
            return self.send(route, cors, f)
        if m == "GET":
            role = re.search(r"value%3D%27([a-z-]+)%27|value\+%3D\+%27([a-z-]+)%27", u.query.split("iceboltRole")[-1])
            role = role and (role[1] or role[2])
            hits = [f for f in self.files.values() if not f["trashed"] and f["appProperties"].get("iceboltRole") == role]
            return route.fulfill(status=200, headers=cors, json={"files": [self.pub(f) for f in hits]})
        content = None
        if "uploadType=multipart" in u.query:
            b = re.search(r"boundary=(\S+)", q.headers["content-type"])[1].encode()
            _, a, c, _ = body.split(b"--" + b, 3)
            meta = json.loads(a.split(b"\r\n\r\n", 1)[1])
            content = c.split(b"\r\n\r\n", 1)[1][:-2]
            self.uploads += 1
        else: meta = json.loads(body or b"{}")
        if not fid:
            self.n += 1; fid = f"F{self.n}"
            self.files[fid] = {"id": fid, "name": "", "trashed": False, "parents": ["root"], "appProperties": {}, "_c": b"", "v": 0}
        f = self.files[fid]; f.update(meta); f["v"] += 1
        if content is not None: f["_c"] = content
        self.send(route, cors, f)

    def pub(self, f):
        return {**{k: v for k, v in f.items() if k not in ("_c", "v")}, "headRevisionId": f"r{f['v']}", "modifiedTime": f"2026-12-26T00:00:{f['v'] % 60:02d}Z", "size": str(len(f["_c"]))}

    def send(self, route, cors, f): route.fulfill(status=200, headers=cors, json=self.pub(f))

    @property
    def db(self): return next(f for f in self.files.values() if f["appProperties"].get("iceboltRole") == "primary")


def main(pw):
    browser = pw.chromium.launch()
    drive = Drive()
    errors = []

    def new_page(ctx, client_id="test.apps.googleusercontent.com"):
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"{m.text} {m.location.get('url', '')}") if m.type == "error" and not re.search(r"favicon|/PHONOTALLY/x$", m.location.get("url", "")) else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        def html(route):
            r = route.fetch()
            route.fulfill(response=r, body=re.sub(r'data-google-client-id="[^"]*"', f'data-google-client-id="{client_id}"', r.text()))
        page.route(URL, html)
        page.route("https://accounts.google.com/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=GIS))
        page.route("https://www.googleapis.com/**", drive.handle)
        page.goto(URL); page.wait_for_timeout(300)
        return page

    def settle(page):
        n = drive.uploads
        for _ in range(60):
            page.wait_for_timeout(100)
            if drive.uploads > n: page.wait_for_timeout(200); return True
        return False

    dialogs = []
    def answer(page, accept):
        page.once("dialog", lambda d: (dialogs.append(d.message), d.accept() if accept else d.dismiss()))

    ctx = browser.new_context(viewport={"width": 1240, "height": 1100}); ctx.set_default_timeout(5000)
    p = new_page(ctx, "")
    check("hidden until a client ID is set", not p.locator("#library").is_visible()); p.close()

    seen = []
    p = ctx.new_page(); p.on("request", lambda r: seen.append(r.url)); p.close()
    p = new_page(ctx)
    p.on("request", lambda r: seen.append(r.url))
    check("shown once it is", p.locator("#library").is_visible())
    check("no Google script or database engine before opening", p.evaluate("!window.google && !window.initSqlJs"))
    p.click("#library > summary"); p.wait_for_selector("button:has-text('Connect Google Drive')")
    p.get_by_role("button", name="Connect Google Drive", exact=False).last.click()
    p.wait_for_selector("dialog input")
    check("no plain-file option", p.locator("dialog button").all_inner_texts() == ["Cancel", "Encrypt"], str(p.locator("dialog button").all_inner_texts()))
    for i in p.locator("dialog input").all(): i.fill("correct horse battery")
    p.locator("dialog button", has_text="Encrypt").click(); p.wait_for_selector("button:has-text('New child')"); settle(p)
    check("file in Drive is encrypted", drive.db["_c"][:4] == b"ICEB" and drive.db["name"] == "phonotally.icebolt", drive.db["name"])

    def sample(words, name, dob, date, stype="single-word picture-naming"):
        p.fill("#sample", "\n".join("\t".join(w) for w in words)); p.wait_for_timeout(300)
        p.fill("#c-name", name); p.fill("#c-dob", dob); p.fill("#c-date", date); p.select_option("#c-type", stype)
        p.fill("#c-ref", "Referred by parent.")

    A = [("cat", "kæt", "tæt"), ("dog", "dɔg", "dɔd"), ("sun", "sʌn", "tʌn"), ("fish", "fɪʃ", "pɪt"), ("key", "ki", "ti"), ("go", "goʊ", "doʊ")]
    B = [("cat", "kæt", "kæt"), ("dog", "dɔg", "dɔd"), ("sun", "sʌn", "sʌn"), ("fish", "fɪʃ", "fɪt"), ("key", "ki", "ki"), ("go", "goʊ", "doʊ")]
    C = B[:4] + [("ship", "ʃɪp", "sɪp"), ("five", "faɪv", "faɪv")]

    p.click("#b-clear"); sample(A, "Kaytlin Testperson", "2022-04-10", "2026-06-01")
    p.get_by_role("button", name="New child", exact=False).last.click(); p.fill(".lib-form input[type=text]", "KT-01"); p.get_by_role("button", name="Add child", exact=False).last.click()
    p.get_by_role("button", name="Save session to KT-01", exact=False).last.click(); check("saved and uploaded", settle(p), p.locator(".lib-msg").inner_text())
    check("page counts as saved", p.evaluate("PHONOTALLY_API.isSaved()"))

    # second session: Clear detaches, so the first one is not overwritten
    p.click("#b-clear"); check("Clear lets go of the child", p.locator("#libraryBox select").input_value() == "")
    sample(B, "", "2022-04-10", "2026-09-01")
    p.select_option("#libraryBox select", label="KT-01"); p.get_by_role("button", name="Save session to KT-01", exact=False).last.click(); settle(p)
    p.click("#b-clear"); sample(C, "", "2022-04-10", "2026-12-01")
    p.select_option("#libraryBox select", label="KT-01"); p.get_by_role("button", name="Save session to KT-01", exact=False).last.click(); settle(p)
    check("three sessions kept", p.locator(".lib-list li").count() == 3)
    prog = p.locator(".lib-progress").inner_text()
    check("shared words compared", "On the 4 words in both" in prog, prog[:300])
    check("changed word list is flagged", "different words (4 of 6 were in the previous sample)" in prog, prog)
    check("line drawn only between comparable samples", p.locator(".lib-chart .line").count() == 1)
    print("      " + prog.split("\n")[1])
    if SHOTS: p.screenshot(path=str(SHOTS / "progress.png"), full_page=False)

    # wrong child
    p.get_by_role("button", name="New child", exact=False).last.click(); p.fill(".lib-form input[type=text]", "kt-01"); p.get_by_role("button", name="Add child", exact=False).last.click()
    check("duplicate code refused", "already in your list" in p.locator(".lib-err").inner_text())
    p.fill(".lib-form input[type=text]", "ZZ-02"); p.fill(".lib-form input[type=date]", "2021-01-01"); p.get_by_role("button", name="Add child", exact=False).last.click()
    check("can't save one child's words to another", p.locator("text=belong to KT-01").count() == 1 and p.locator("text=Save session to").count() == 0)
    p.click("#b-clear"); sample(A, "", "2022-04-10", "2026-06-01")
    p.select_option("#libraryBox select", label="ZZ-02"); p.get_by_role("button", name="Save session to ZZ-02", exact=False).last.click()
    check("birth date mismatch refused", "Not saved. The date of birth" in p.locator(".lib-msg").inner_text())
    p.fill("#c-dob", "2021-01-01"); p.fill("#c-name", "Zed Zulu"); p.fill("#c-ref", "Zulu was referred by mum.")
    answer(p, False); p.get_by_role("button", name="Save session to ZZ-02", exact=False).last.click(); p.wait_for_timeout(200)
    check("name in free text is caught", "Zulu" in dialogs[-1] and p.locator(".lib-msg").inner_text() == "Not saved.", dialogs[-1])

    # report edits, rejected labels and a hostile saved report survive or die as they should
    p.click("#b-clear"); p.select_option("#libraryBox select", label="KT-01")
    p.locator(".lib-open").last.click(); p.wait_for_timeout(200)
    check("session reopened", "tæt" in p.input_value("#sample") and p.input_value("#c-date") == "2026-06-01")
    check("name was not saved", p.input_value("#c-name") == "" and "Kaytlin" not in p.locator("#report").inner_text())
    p.fill("#c-name", "Kaytlin Testperson")
    check("typing the name fills the report again", "Kaytlin" in p.locator("#report").inner_text())
    p.locator("details.fold", has_text="Analysis details").locator("summary").first.click()
    p.locator("button.tag").first.click()
    p.evaluate("""() => { const r = document.getElementById('report'); r.insertAdjacentHTML('beforeend','<p>MY OWN SENTENCE</p><p onclick="x()">hi<a href="https://evil.example">link</a><img src=x onerror="window.pwned=1"></p><script>window.pwned=1<\\/script><style>*{color:red}</style>'); r.dispatchEvent(new Event('input')); }""")
    p.wait_for_timeout(200); p.evaluate("window.pwned = 0")
    answer(p, True); p.get_by_role("button", name="Save changes").last.click(); settle(p)
    ctx2 = browser.new_context(viewport={"width": 1240, "height": 1100}); ctx2.set_default_timeout(5000); first, p = p, new_page(ctx2)   # another device
    p.click("#library > summary"); p.wait_for_selector("button:has-text('Connect Google Drive')"); p.get_by_role("button", name="Connect Google Drive", exact=False).last.click()
    p.wait_for_selector("dialog input"); p.fill("dialog input", "wrong"); p.locator("dialog button", has_text="Unlock").last.click(); p.wait_for_selector("text=didn’t open it")
    p.locator("dialog input").last.fill("correct horse battery"); p.locator("dialog button", has_text="Unlock").last.click()
    p.wait_for_selector("button:has-text('New child')"); p.select_option("#libraryBox select", label="KT-01")
    p.locator(".lib-open").last.click(); p.wait_for_timeout(300)
    rep = p.inner_html("#report")
    check("edited report came back on a second device", "MY OWN SENTENCE" in rep and p.locator("#edited").is_visible())
    check("nothing active came back with it", not re.search(r"onclick|onerror|<img|<a |<script|<style|evil", rep) and not p.evaluate("window.pwned"), rep[-300:])
    check("rejected label came back", p.evaluate("PHONOTALLY_API.snapshot().rejected.length") == 1)
    check("name still not saved", "Kaytlin" not in rep)
    check("opening does not count as a change", p.evaluate("PHONOTALLY_API.isSaved()"))

    # older scoring version keeps the report as written
    kept = p.evaluate("""() => { const a = PHONOTALLY_API, s = a.snapshot(); a.open({...s, reportHtml:'<h1>OLD REPORT</h1>', reportEdited:false}, {keepReport:true}); return document.getElementById('report').innerText; }""")
    check("a report from older scoring reopens as written", kept.strip() == "OLD REPORT", kept[:80])

    hostile = p.evaluate("""() => { const a = PHONOTALLY_API, s = a.snapshot(); window.pwned = 0; a.open({...s, reportHtml:'<p data-f="x" onclick="pwned=1">ok</p><img src=x onerror="pwned=1"><svg onload="pwned=1"></svg><iframe srcdoc="x"></iframe><math><a href="javascript:pwned=1">m</a></math>', reportEdited:true}, {keepReport:true}); return document.getElementById('report').innerHTML; }""")
    p.wait_for_timeout(200)
    check("a planted report comes back as plain text", hostile == '<p data-f="x">ok</p>' and p.evaluate("pwned") == 0, hostile)

    p.set_viewport_size({"width": 390, "height": 800}); p.wait_for_timeout(100)
    check("fits a phone", p.evaluate("document.documentElement.scrollWidth <= innerWidth"), str(p.evaluate("document.documentElement.scrollWidth")))
    if SHOTS: p.locator("#library").screenshot(path=str(SHOTS / "phone.png"))
    p.set_viewport_size({"width": 1240, "height": 1100})
    answer(p, True); p.locator(".lib-list button", has_text="Delete").first.click(); settle(p)
    check("session deleted", p.locator(".lib-list li").count() == 2)
    answer(p, True); p.get_by_role("button", name="Delete KT-01", exact=False).last.click(); settle(p)
    check("child and sessions deleted", p.locator("#libraryBox option", has_text="KT-01").count() == 0)
    p.locator("summary", has_text="Storage").first.click(); check("no switches that expose the data", p.locator(".icebolt-pop input").count() == 0); p.get_by_role("button", name="Disconnect Google Drive", exact=False).last.click(); p.wait_for_selector("button:has-text('Connect Google Drive')")
    check("disconnect hides everything", p.locator("#libraryBox select").count() == 0)
    check("no console errors", not errors, "; ".join(errors)[:600])
    browser.close()


with sync_playwright() as pw: main(pw)
print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
