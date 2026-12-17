#!/usr/bin/env python3
"""Build the price files for the portfolio dashboard (runs in GitHub Actions every ~15 min).

Symbols come from:
  * the private holdings repo (secrets DATA_REPO=owner/repo, DATA_TOKEN; decrypted with NEXUS_DATA_KEY)
  * if that can't be read: the symbols priced last time
  * benchmarks below
With NEXUS_DATA_KEY set, every output file is encrypted (data/*.bin: "NXP1" + 12-byte IV + AES-256-GCM of the
zlib-compressed JSON, key = HKDF-SHA256(data key, info "nexus-prices-v1")), so the public site shows no symbols.
The run log on GitHub (public for this repo) never names a symbol; details go into the encrypted log.

For each symbol: 5 years of daily closes (full fetch once a day, small 5-day top-up otherwise),
5 days of 15-minute bars, last price, previous close, 52-week range, currency, name, type.
FX: EUR crosses for every currency that appears (Yahoo EURxxx=X), same history.

The previous file is read back from the live GitHub Pages site so nothing has to be committed.
"""
import http.cookiejar, json, os, sys, time, urllib.error, urllib.request, base64
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "prices.json")
NOW = int(time.time())
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "application/json,text/plain,*/*", "Accept-Language": "en-US,en;q=0.9"}
BENCH = {"EUNL.DE": "MSCI World", "^GSPC": "S&P 500", "^NDX": "Nasdaq 100", "^GDAXI": "DAX",
         "^STOXX50E": "Euro Stoxx 50", "^NSEI": "Nifty 50"}
FULL_EVERY = 20 * 3600          # re-download 5y history at most every 20 h
LOG = []


def log(m, private=None):
    """m goes into the data file's log; the public Actions log gets `private` instead when given ('' = nothing)."""
    LOG.append(m)
    if private is None or not KEY:
        print(m, flush=True)
    elif private:
        print(private, flush=True)


def _data_key():
    import base64 as b
    k = os.environ.get("NEXUS_DATA_KEY", "").strip()
    return b.b64decode(k) if k else None


DK = _data_key()
KEY = None
if DK:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    KEY = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"nexus-prices-v1").derive(DK)
MAGIC = b"NXP1"


def enc_bytes(obj):
    import zlib
    iv = os.urandom(12)
    return MAGIC + iv + AESGCM(KEY).encrypt(iv, zlib.compress(json.dumps(obj, separators=(",", ":")).encode(), 9), None)


def dec_bytes(b):
    import zlib
    if b[:4] != MAGIC:
        raise ValueError("not an encrypted price file")
    return json.loads(zlib.decompress(AESGCM(KEY).decrypt(b[4:16], b[16:], None)))


def write_data(name, obj):
    """data/<name>.bin (encrypted) when the key is set, else data/<name>.json; the other variant is removed."""
    js, bn = os.path.join(DATA, name + ".json"), os.path.join(DATA, name + ".bin")
    if KEY:
        with open(bn, "wb") as f:
            f.write(enc_bytes(obj))
        if os.path.exists(js):
            os.remove(js)
        return bn
    with open(js, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    if os.path.exists(bn):
        os.remove(bn)
    return js


_cj = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cj))


def get(url, timeout=25, headers=None):
    req = urllib.request.Request(url, headers=dict(UA, **(headers or {})))
    with _op.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


_crumb = None


def crumb():
    global _crumb
    if _crumb is None:
        try:
            try:
                get("https://fc.yahoo.com")
            except urllib.error.HTTPError:
                pass  # 404 is normal; it still sets the cookie
            _crumb = get("https://query2.finance.yahoo.com/v1/test/getcrumb").strip()
        except Exception as e:
            log(f"yahoo crumb failed: {e}")
            _crumb = ""
    return _crumb


def chart(sym, rng, interval, events=False):
    last = None
    for attempt, host in enumerate(("query2", "query1", "query2")):
        try:
            c = crumb()
            url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}"
                   f"?range={rng}&interval={interval}&includePrePost=false"
                   + ("&events=div" if events else "")
                   + (f"&crumb={urllib.request.quote(c)}" if c else ""))
            return json.loads(get(url))["chart"]["result"][0]
        except Exception as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{sym} {rng}/{interval}: {last}")


def day_of(ts, gmtoff):
    return (ts + (gmtoff or 0)) // 86400          # exchange-local calendar day number


def daily_points(res):
    off = res["meta"].get("gmtoffset", 0)
    q = res["indicators"]["quote"][0]
    adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose")
    out = {}
    for i, t in enumerate(res.get("timestamp") or []):
        c = (q.get("close") or [None])[i]
        if c is None:
            continue
        out[day_of(t, off)] = round(c, 6)
    return out


def pack(days):
    ks = sorted(days)
    if not ks:
        return {"d0": 0, "dd": [], "c": []}
    return {"d0": ks[0], "dd": [b - a for a, b in zip(ks, ks[1:])], "c": [days[k] for k in ks]}


def unpack(o):
    if not o or not o.get("c"):
        return {}
    d, out = o["d0"], {}
    for i, c in enumerate(o["c"]):
        if i:
            d += o["dd"][i - 1]
        out[d] = c
    return out


def sig(x):
    return float(f"{x:.6g}") if x is not None else None


def private_symbols():
    repo, tok = os.environ.get("DATA_REPO", "").strip(), os.environ.get("DATA_TOKEN", "").strip()
    path = os.environ.get("DATA_PATH", "holdings.json").strip() or "holdings.json"
    if not repo or not tok:
        return []
    try:
        j = json.loads(get(f"https://api.github.com/repos/{repo}/contents/{path}",
                           headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"}))
        h = json.loads(base64.b64decode(j["content"]).decode("utf-8"))
        if h.get("nexus") == "enc-v1":
            if not DK:
                log("holdings are encrypted: add the NEXUS_DATA_KEY secret")
                return []
            h = json.loads(AESGCM(DK).decrypt(base64.b64decode(h["iv"]), base64.b64decode(h["ct"]), None))
        syms = [p["symbol"] for p in h.get("positions", []) if p.get("symbol") and not p.get("closed") and not p.get("manual")]
        log(f"private repo: {len(syms)} symbols")
        return syms
    except Exception as e:
        log(f"private repo read failed: {e}")
        return []


def previous():
    url = os.environ.get("PAGES_URL", "").rstrip("/")
    if url:
        if KEY:
            try:
                req = urllib.request.Request(url + "/data/prices.bin?t=" + str(NOW), headers=UA)
                with _op.open(req, timeout=40) as r:
                    return dec_bytes(r.read())
            except Exception as e:
                log(f"previous prices.bin not available ({e})")
        try:
            return json.loads(get(url + "/data/prices.json?t=" + str(NOW), timeout=40))
        except Exception as e:
            log(f"previous prices.json not available ({e}); doing a full fetch")
    try:
        with open(OUT) as f:
            return json.load(f)
    except Exception:
        return {}


def build_symbol(sym, old, full):
    o = {}
    days = {} if full else unpack(old)
    res = chart(sym, "5y" if full or not days else "1mo", "1d", events=True)
    m = res["meta"]
    fresh = daily_points(res)
    ccy = m.get("currency") or "EUR"
    div = 1
    if ccy in ("GBp", "GBX"):
        ccy, div = "GBP", 100
    if ccy == "ZAc":
        ccy, div = "ZAR", 100
    if ccy == "ILA":
        ccy, div = "ILS", 100
    days.update({k: v / div for k, v in fresh.items()})
    cut = max(days) - 5 * 366 if days else 0          # keep ~5 years
    days = {k: v for k, v in days.items() if k >= cut}
    p = m.get("regularMarketPrice")
    mt = m.get("regularMarketTime") or NOW
    off = m.get("gmtoffset", 0)
    today = day_of(mt, off)
    if p is not None:
        p = p / div
        days[today] = round(p, 6)
    prior = [k for k in days if k < today]
    pc = days[max(prior)] if prior else None
    o.update({"n": m.get("longName") or m.get("shortName") or sym, "cur": ccy, "t": m.get("instrumentType") or "",
              "x": m.get("fullExchangeName") or m.get("exchangeName") or "", "tz": m.get("exchangeTimezoneName") or "",
              "p": sig(p), "pc": sig(pc), "mt": mt,
              "h52": sig((m.get("fiftyTwoWeekHigh") or 0) / div) or None,
              "l52": sig((m.get("fiftyTwoWeekLow") or 0) / div) or None})
    o.update(pack({k: sig(v) for k, v in days.items()}))
    # dividends per share (ex-date day, amount in the trading currency); merged with what earlier runs kept
    dv = {d: a for d, a in ((old or {}).get("dv") or [])} if not full else {}
    for e in ((res.get("events") or {}).get("dividends") or {}).values():
        if e.get("amount") and e.get("date"):
            dv[day_of(e["date"], off)] = sig(e["amount"] / div)
    if dv:
        o["dv"] = [[d, dv[d]] for d in sorted(dv) if d >= cut]
    # intraday
    try:
        r2 = chart(sym, "5d", "15m")
        ts, cs = [], []
        for t, c in zip(r2.get("timestamp") or [], r2["indicators"]["quote"][0].get("close") or []):
            if c is not None:
                ts.append(t)
                cs.append(sig(c / div))
        if ts:
            o["i"] = {"t0": ts[0], "dt": [(b - a) // 60 for a, b in zip(ts, ts[1:])], "c": cs}
    except Exception as e:
        log(f"intraday {sym}: {e}", "an intraday fetch failed")
        if old and old.get("i"):
            o["i"] = old["i"]
    return o


def write_split(out):
    """Phone-friendly split: history.json (daily closes up to the previous trading day; changes about once a day,
    fetched with a version in its URL so browsers and the offline cache keep it) and latest.json (last prices,
    intraday, the newest daily close; small, fetched on every refresh)."""
    import hashlib
    hist, lat = {"q": {}, "fx": {}}, {"q": {}, "fx": {}}
    for kind in ("q", "fx"):
        for s, o in out[kind].items():
            days = unpack(o)
            meta = {k: v for k, v in o.items() if k not in ("d0", "dd", "c")}
            if days:
                last = max(days)
                meta["last"] = {"d": last, "c": days[last]}
                rest = {k: v for k, v in days.items() if k < last}
                if rest:
                    h = pack(rest)
                    h["dl"] = max(rest)
                    hist[kind][s] = h
            lat[kind][s] = meta
    blob = json.dumps(hist, separators=(",", ":"), sort_keys=True)
    v = hashlib.sha1(blob.encode()).hexdigest()[:12]
    hp = write_data("history", hist)
    lat.update({"ts": out["ts"], "full": out["full"], "bench": out["bench"], "log": out["log"], "histV": v})
    lp = write_data("latest", lat)
    log(f"split: history {os.path.getsize(hp)//1024} KB (v {v}), latest {os.path.getsize(lp)//1024} KB"
        + (" (encrypted)" if KEY else ""))


def main():
    os.makedirs(DATA, exist_ok=True)
    if KEY and os.path.exists(os.path.join(DATA, "universe.json")):
        os.remove(os.path.join(DATA, "universe.json"))   # never publish the symbol list alongside encrypted prices
    uni = []
    if not KEY:   # legacy public list, only without encryption
        try:
            with open(os.path.join(DATA, "universe.json")) as f:
                uni = json.load(f).get("symbols", [])
        except Exception:
            pass
    prev = previous()
    mine = private_symbols()
    if not mine and not uni:
        mine = [k for k in prev.get("q", {}) if k not in BENCH]
        if mine:
            log(f"using the {len(mine)} symbols priced last time")
    syms = list(dict.fromkeys([s.strip() for s in uni + mine if s and s.strip()]))
    full = NOW - int(prev.get("full", 0) or 0) > FULL_EVERY
    log(f"{len(syms)} holdings symbols, {'full' if full else 'incremental'} fetch")
    q, oldq = {}, prev.get("q", {})
    for s in syms + list(BENCH):
        try:
            q[s] = build_symbol(s, oldq.get(s), full or s not in oldq)
        except Exception as e:
            log(f"FAILED {s}: {e}", "FAILED: one symbol (details in the encrypted log)")
            if s in oldq:
                q[s] = oldq[s]
        time.sleep(0.25)
    # currencies of priced holdings plus common ones for cash / FCNR deposits
    ccys = sorted({v["cur"] for v in q.values() if v.get("cur") and v["cur"] != "EUR"} | {"USD", "INR", "GBP", "CHF", "JPY", "CAD", "AUD", "HKD"})
    fx, oldfx = {}, prev.get("fx", {})
    for c in ccys:
        try:
            fx[c] = build_symbol(f"EUR{c}=X", oldfx.get(c), full or c not in oldfx)
        except Exception as e:
            log(f"FAILED fx {c}: {e}")
            if c in oldfx:
                fx[c] = oldfx[c]
        time.sleep(0.25)
    out = {"ts": NOW, "full": NOW if full else prev.get("full", NOW), "bench": BENCH,
           "q": q, "fx": fx, "log": LOG[-40:]}
    write_data("prices", out)
    write_split(out)
    ok = sum(1 for s in syms if s in q)
    log(f"wrote prices: {ok}/{len(syms)} holdings, {len(fx)} fx")
    if syms and ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
