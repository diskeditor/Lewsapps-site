#!/usr/bin/env python3
"""Builds lewsapps.com/private/: Lew's private apps, encrypted with his password.

The list of private apps and the password are NOT in this repo (the repo is public). They live on Lew's Mac in
~/Apps/zTools/lewsapps-private/:
    apps.json     the private apps, same fields as apps.json here (id, name, kind, summary, features,
                  version, download, …); [] for none
    password.txt  the password for the page (first line)
    icons/<id>.png  optional app icons (embedded in the encrypted page, so they aren't public either)

    python3 build_private.py --apps …/apps.json --password-file …/password.txt [--icons …/icons]

The page holds only the encrypted cards: AES-256-GCM with a key from the password (PBKDF2-SHA256, 600,000
rounds, random salt). It's decrypted in the browser, so without the password the repo copy can't be read.
The installers themselves are in the public Space under their own names; the page only keeps them unlisted.
"""
import argparse, base64, html, json, os, sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

sys.path.insert(0, str(Path(__file__).parent))
import build  # noqa: E402  (the public site's page template, styles and helpers)

ITER = 600_000
e = html.escape


def b64(b):
    return base64.b64encode(b).decode()


def icon_html(a, icons_dir):
    p = icons_dir / f"{a['id']}.png" if icons_dir else None
    if p and p.exists():
        return f'<img class="icon pic" src="data:image/png;base64,{b64(p.read_bytes())}" alt="">'
    return f'<div class="icon" style="--c:{a.get("color", "#9b6dff")}" aria-hidden="true">{e(a["name"][:1])}</div>'


def card(a, icons_dir):
    items = a.get("downloads") or [{"label": a.get("download_label", "Download"), "url": a["download"]}]
    btns = "\n    ".join(
        f'<a class="btn primary sm" href="{e(d["url"])}">{e(d["label"])}</a>\n    '
        f'<button type="button" class="btn sm copy-link" data-url="{e(d["url"])}" onclick="copyLink(this)">'
        f'Copy link{(" (" + e(d["label"]) + ")") if len(items) > 1 else ""}</button>'
        for d in items)
    feats = "".join(f"<li>{e(f)}</li>" for f in a.get("features", []))
    ver = f'<div class="req">Version {e(a["version"])}</div>' if a.get("version") else ""
    return f"""<article class="card app" style="--c:{a.get('color', '#9b6dff')}">
  <div class="head">{icon_html(a, icons_dir)}<div><div class="kind">{e(a.get('kind', 'Mac app'))}</div><h3>{e(a['name'])}</h3></div></div>
  <p>{e(a.get('summary', ''))}</p>
  {f'<ul class="pv-feats">{feats}</ul>' if feats else ''}
  {ver}
  <div class="actions">
    {btns}
  </div>
</article>"""


def encrypt(plain, password):
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(password.encode())
    ct = AESGCM(key).encrypt(iv, plain.encode(), None)
    return {"v": 1, "iter": ITER, "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)}


UNLOCK = """<section class="pv-wrap">
  <div class="card pv-lock" id="pv-lock">
    <h1>Private apps</h1>
    <p class="pv-note">This page is locked.</p>
    <form onsubmit="return pvUnlock(event)">
      <input type="password" id="pv-pw" autocomplete="current-password" aria-label="Password" required>
      <label class="pv-remember"><input type="checkbox" id="pv-rem"> Remember on this computer</label>
      <button class="btn primary" type="submit" id="pv-go">Unlock</button>
      <div class="pv-err" id="pv-err"></div>
    </form>
  </div>
  <div id="pv-open" hidden>
    <div class="pv-bar"><h1>Private apps</h1><button type="button" class="btn sm" onclick="pvLock()">Lock</button></div>
    <div class="grid" id="pv-grid"></div>
  </div>
</section>
<script>
var PV = __DATA__;
function pvB(s){return Uint8Array.from(atob(s),function(c){return c.charCodeAt(0);});}
async function pvKey(pw){
  var base=await crypto.subtle.importKey('raw',new TextEncoder().encode(pw),'PBKDF2',false,['deriveKey']);
  return crypto.subtle.deriveKey({name:'PBKDF2',salt:pvB(PV.salt),iterations:PV.iter,hash:'SHA-256'},base,{name:'AES-GCM',length:256},true,['decrypt']);
}
async function pvOpen(key){
  var plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:pvB(PV.iv)},key,pvB(PV.ct));
  document.getElementById('pv-grid').innerHTML=new TextDecoder().decode(plain);
  document.getElementById('pv-lock').hidden=true; document.getElementById('pv-open').hidden=false;
}
async function pvUnlock(ev){
  ev.preventDefault();
  var b=document.getElementById('pv-go'), err=document.getElementById('pv-err'); b.disabled=true; err.textContent='';
  try{
    var key=await pvKey(document.getElementById('pv-pw').value); await pvOpen(key);
    if(document.getElementById('pv-rem').checked){
      var raw=new Uint8Array(await crypto.subtle.exportKey('raw',key));
      try{localStorage.setItem('pv-key',JSON.stringify({salt:PV.salt,k:btoa(String.fromCharCode.apply(null,raw))}));}catch(x){}
    }
    document.getElementById('pv-pw').value='';
  }catch(x){err.textContent='That password didn\\'t work.';}
  finally{b.disabled=false;}
  return false;
}
function pvLock(){try{localStorage.removeItem('pv-key');}catch(x){} location.reload();}
(async function(){
  try{
    var s=JSON.parse(localStorage.getItem('pv-key')||'null');
    if(s&&s.salt===PV.salt){var k=await crypto.subtle.importKey('raw',pvB(s.k),{name:'AES-GCM'},false,['decrypt']);await pvOpen(k);}
  }catch(x){try{localStorage.removeItem('pv-key');}catch(y){}}
  if(document.getElementById('pv-open').hidden)document.getElementById('pv-pw').focus();
})();
function copyLink(b){
  var u=b.getAttribute('data-url'), t=b.textContent;
  function done(){b.textContent='Link copied';b.classList.add('copied');setTimeout(function(){b.textContent=t;b.classList.remove('copied');},1800);}
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(u).then(done,function(){prompt('Copy this link:',u);});}
  else{prompt('Copy this link:',u);}
}
</script>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apps", required=True)
    ap.add_argument("--password-file", required=True)
    ap.add_argument("--icons")
    o = ap.parse_args()
    apps = json.loads(Path(o.apps).read_text() or "[]")
    pw = Path(o.password_file).read_text().splitlines()[0].strip()
    if len(pw) < 8:
        sys.exit("The password must be at least 8 characters.")
    icons = Path(o.icons) if o.icons else None
    cards = "\n".join(card(a, icons) for a in apps) or '<p class="pv-empty">No private apps yet.</p>'
    data = json.dumps(encrypt(cards, pw))
    body = UNLOCK.replace("__DATA__", data)
    out = build.page("Private apps", body, depth=1, desc="Private.")
    out = out.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
    (build.OUT / "private").mkdir(parents=True, exist_ok=True)
    (build.OUT / "private" / "index.html").write_text(out)
    print(f"built private page: {len(apps)} app(s), encrypted")


if __name__ == "__main__":
    main()
