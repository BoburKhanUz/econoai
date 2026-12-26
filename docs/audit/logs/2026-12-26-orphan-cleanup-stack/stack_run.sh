#!/bin/bash
# Real-stack check of cleanup-orphan-files. Prints a sanitized log.
cd "${REPO:-.}" || exit 1
EMAIL="orphan-probe@example.invalid"
PW="orphan-probe-$(head -c6 /dev/urandom | od -An -tx1 | tr -d ' \n')"
CLI="docker compose exec -T api python -m app.cli"
step() { echo; echo "## $*"; }
echo "# $(date -u +%FT%TZ) code: $(git rev-parse --short HEAD) (api image rebuilt from it)"
step "1. dry-run (yetim fayllar ro‘yxati; faqat qisqa natija)"
$CLI cleanup-orphan-files > /tmp/o1.txt 2>&1; echo "exit=$?"; grep -v '^yetim' /tmp/o1.txt
step "2. --apply WITHOUT --allow-empty-db (bazada fayl qatori yo‘q) — rad etilishi kerak"
$CLI cleanup-orphan-files --apply 2>&1 | grep -v '^yetim'; echo "exit=${PIPESTATUS[0]}"
step "3. haqiqiy foydalanuvchi va yuklangan to‘plam (qatori bor fayl saqlanishi kerak)"
echo "$PW" | $CLI create-user --email "$EMAIL" --name "Orphan probe" --password-stdin | sed 's/id=[0-9]*/id=…/'
python3 - "$EMAIL" "$PW" <<'PY'
import http.cookiejar, json, sys, urllib.request
email, pw = sys.argv[1:]
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(method, path, data=None, ctype="application/json"):
    r = urllib.request.Request("http://localhost:3000" + path, data=data, method=method, headers={"content-type": ctype})
    with op.open(r, timeout=60) as f:
        return f.status, json.loads(f.read() or b"null")
print("login", req("POST", "/api/auth/login", json.dumps({"email": email, "password": pw}).encode())[0])
csv = b"Hudud;Yil;YaIM\nToshkent;2022;100,5\nToshkent;2023;110,2\n"
st, body = req("POST", "/api/datasets?filename=probe.csv", csv, "application/octet-stream")
print("dataset upload", st)
open("/tmp/o_ds_id", "w").write(body["id"])
PY
step "4. dry-run endi: bazada fayl qatorlari bor, ular omborda topiladi"
$CLI cleanup-orphan-files 2>&1 | grep -v '^yetim'
step "5. zaxira (avval zaxira — qoida)"
python3 scripts/backup.py create 2>&1 | tail -3 | sed -E 's#[^ ]*/backups/[^ ]*#<backups>#g'
step "6. --apply"
$CLI cleanup-orphan-files --apply 2>&1 | grep -v '^yetim'; echo "exit=${PIPESTATUS[0]}"
step "7. qayta dry-run (idempotent: yetim 0)"
$CLI cleanup-orphan-files 2>&1; echo "exit=$?"
step "8. qatori bor to‘plam hali ham o‘qiladi (API orqali preview)"
python3 - "$EMAIL" "$PW" <<'PY'
import http.cookiejar, json, sys, urllib.request
email, pw = sys.argv[1:]
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(method, path, data=None):
    r = urllib.request.Request("http://localhost:3000" + path, data=data, method=method, headers={"content-type": "application/json"})
    with op.open(r, timeout=60) as f:
        return f.status, json.loads(f.read() or b"null")
req("POST", "/api/auth/login", json.dumps({"email": email, "password": pw}).encode())
ds = open("/tmp/o_ds_id").read()
st, body = req("GET", f"/api/datasets/{ds}")
pv = body.get("preview"); print("dataset get", st, "preview rows:", len(pv.get("rows", pv)) if isinstance(pv, dict) else len(pv or []))
PY
step "9. vaqtinchalik foydalanuvchini o‘chirish (fayllari bilan)"
$CLI delete-user --email "$EMAIL"
step "10. yakuniy dry-run"
$CLI cleanup-orphan-files 2>&1; echo "exit=$?"
