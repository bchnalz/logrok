#!/usr/bin/env python3
"""
Isi database DEMO dengan PC palsu selama N hari terakhir, untuk mencoba dashboard tanpa agent.

    python tools/simulate.py --pcs 60 --days 7 --db demo.db
    set LOGROK_DB=demo.db & python run_local.py      (Windows)
    LOGROK_DB=demo.db python run_local.py            (Linux)

JANGAN arahkan ke database produksi.
"""
import argparse
import os
import random
import sys
from datetime import datetime, timedelta, timezone

ap = argparse.ArgumentParser()
ap.add_argument("--pcs", type=int, default=60)
ap.add_argument("--days", type=int, default=7)
ap.add_argument("--step", type=int, default=10, help="menit antar heartbeat simulasi")
ap.add_argument("--db", default="demo.db")
ap.add_argument("--seed", type=int, default=7)
args = ap.parse_args()

os.environ["LOGROK_DB"] = os.path.abspath(args.db)
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from logrok import app as L  # noqa: E402

if os.path.exists(args.db):
    os.remove(args.db)
L.init_db()
rnd = random.Random(args.seed)
WIB = timezone(timedelta(hours=7))

UNITS = ["LOKET", "ADM", "KEU", "IGD", "RM", "FARMASI", "POLI", "GUDANG", "HRD", "IT"]
MODELS = [("Dell", "OptiPlex 3080"), ("HP", "ProDesk 400 G7"), ("Lenovo", "ThinkCentre M70s"), ("Acer", "Veriton M200"), ("ASUS", "ExpertCenter D5")]
CPUS = ["Intel(R) Core(TM) i3-10100 CPU @ 3.60GHz", "Intel(R) Core(TM) i5-10500 CPU @ 3.10GHz", "Intel(R) Core(TM) i3-7100 CPU @ 3.90GHz",
        "AMD Ryzen 5 5600G with Radeon Graphics", "Intel(R) Pentium(R) CPU G4560 @ 3.50GHz"]


def make_pc(i):
    unit = rnd.choice(UNITS)
    mac = "00-1A-2B-%02X-%02X-%02X" % (i // 65536 % 256, i // 256 % 256, i % 256)
    vlan = UNITS.index(unit) + 10
    r = rnd.random()
    if unit in ("LOKET", "IGD") and r < 0.6:
        kind = "pelayanan"       # nyala terus
    elif r < 0.15:
        kind = "lupa"            # kantor, tapi sering lupa dimatikan
    elif r < 0.22:
        kind = "nyala-terus"     # PC biasa yang tidak pernah dimatikan
    else:
        kind = "kantor"
    mf, model = rnd.choice(MODELS)
    ram = rnd.choice([4, 4, 8, 8, 8, 16])
    hdd = rnd.random() < 0.25
    av_on = rnd.random() > 0.06
    av_upd = rnd.random() > 0.08
    disk_total = rnd.choice([237.9, 475.8, 931.5])
    disk_free = round(disk_total * (rnd.uniform(0.02, 0.09) if rnd.random() < 0.08 else rnd.uniform(0.2, 0.7)), 1)
    lu_days = rnd.choice([3, 5, 9, 12, 20]) if rnd.random() > 0.15 else rnd.randint(35, 200)
    return {
        "mac": mac, "hostname": f"{unit}-{i:03d}", "ip": f"10.10.{vlan}.{20 + i % 200}", "kind": kind, "unit": unit,
        "user": f"RSUD\\{rnd.choice(['andi', 'budi', 'citra', 'dewi', 'eka', 'fajar', 'gita', 'hadi', 'indah', 'joko'])}",
        "c_total": disk_total, "c_free": disk_free, "ram": ram,
        "inv": {
            "manufacturer": mf, "model": model, "serial": "SN" + "".join(rnd.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(8)),
            "bios": f"{rnd.randint(1, 2)}.{rnd.randint(0, 20)}.0", "cpu": rnd.choice(CPUS), "ram_gb": ram, "domain": "rsud.local",
            "disks": [{"model": "ST1000DM010" if hdd else "SAMSUNG MZVLB256", "type": "HDD" if hdd else "SSD",
                       "size_gb": 932 if hdd else 238, "health": "Warning" if rnd.random() < 0.03 else "Healthy"}],
            "os_name": rnd.choice(["Windows 10 Pro", "Windows 10 Pro", "Windows 11 Pro"]), "os_version": rnd.choice(["22H2", "23H2"]),
            "os_build": "19045.5131", "os_install_date": "2023-03-14T02:00:00Z",
            "win_activated": rnd.random() > 0.05,
            "office": [{"name": rnd.choice(["Microsoft Office Standard 2019", "Microsoft Office Home and Business 2021"]),
                        "version": "16.0.10411", "activated": rnd.random() > 0.07}],
            "antivirus": [{"name": rnd.choice(["Windows Defender", "ESET Endpoint Security"]), "enabled": av_on, "uptodate": av_upd}],
            "lu_days": lu_days, "reboot_pending": rnd.random() < 0.1,
            "printers": [{"name": f"EPSON L3210 {unit}", "default": True, "network": False}, {"name": "Microsoft Print to PDF", "default": False, "network": False}],
            "monitors": [{"maker": rnd.choice(["DEL", "AOC", "SAM", "LEN"]), "name": rnd.choice(["E2016H", "22B1HS", "S22R350", "LS19"]),
                          "serial": str(rnd.randint(10000000, 99999999))}],
            "bsod_7d": rnd.choice([0] * 20 + [1, 2, 4]), "unexpected_shutdown_7d": rnd.choice([0] * 10 + [1, 3, 5]),
        },
    }


def is_on(pc, t, state):
    lt = t.astimezone(WIB)
    wd = lt.weekday() < 5
    k = pc["kind"]
    if k == "pelayanan":
        return not (lt.day % 4 == 0 and lt.hour == 3 and lt.minute < 20)   # sesekali restart
    if k == "nyala-terus":
        return True
    work = wd and (7 * 60 + 30 + state["jit"]) <= lt.hour * 60 + lt.minute <= (16 * 60 + 30 + state["jit2"])
    if k == "lupa":
        if work:
            state["left_on"] = rnd.random() < 0.0035 if not state.get("left_on") else state["left_on"]
            return True
        return bool(state.get("left_on"))
    return work


now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
start = now - timedelta(days=args.days)
pcs = [make_pc(i) for i in range(1, args.pcs + 1)]
states = {p["mac"]: {"on": False, "boot": None, "jit": rnd.randint(-20, 40), "jit2": rnd.randint(-30, 90)} for p in pcs}
# beberapa PC pindah IP (DHCP) di tengah minggu
movers = set(p["mac"] for p in rnd.sample(pcs, max(1, args.pcs // 15)))

t = start
n = 0
while t <= now:
    for p in pcs:
        st = states[p["mac"]]
        on = is_on(p, t, st)
        if on and not st["on"]:
            st["boot"] = t - timedelta(minutes=rnd.randint(1, 3))
            if p["mac"] in movers and t > start + timedelta(days=args.days / 2) and not st.get("moved"):
                parts = p["ip"].split(".")
                p["ip"] = ".".join(parts[:3] + [str(int(parts[3]) + 100)])
                st["moved"] = True
        if on:
            inv = dict(p["inv"])
            inv["last_update"] = L.iso(t - timedelta(days=inv.pop("lu_days")))
            body = {
                "event": "startup" if not st["on"] else "heartbeat", "mac": p["mac"], "hostname": p["hostname"], "ip": p["ip"],
                "os": inv["os_name"], "user": p["user"], "boot_time": L.iso(st["boot"]), "agent_version": "1.0",
                "health": {"cpu_pct": rnd.randint(2, 60), "ram_pct": rnd.randint(35, 95), "ram_total_gb": p["ram"] - 0.2,
                           "c_free_gb": p["c_free"], "c_total_gb": p["c_total"]},
                "net": {"adapter": "Realtek PCIe GbE Family Controller", "type": "LAN", "subnet": "255.255.255.0",
                        "gateway": ".".join(p["ip"].split(".")[:3] + ["1"]), "dns": ["10.10.1.2", "8.8.8.8"], "dhcp": True,
                        "all_macs": [p["mac"]]},
            }
            if not st["on"]:
                body["inventory"] = inv
            L.handle_report(body, now=t)
            n += 1
        elif st["on"] and rnd.random() < 0.8:
            # 80% dimatikan normal, sisanya mati paksa (tanpa laporan)
            L.handle_report({"event": "shutdown", "mac": p["mac"], "hostname": p["hostname"], "ip": p["ip"]}, now=t)
            n += 1
        st["on"] = on
    t += timedelta(minutes=args.step)

# contoh: tandai sebagian PC pelayanan & kunci IP
with L.db() as c:
    for p in pcs:
        if p["kind"] == "pelayanan" and rnd.random() < 0.6:
            c.execute("UPDATE computers SET role='pelayanan', note=? WHERE mac=?", (f"Pelayanan {p['unit']}", p["mac"]))
        elif p["kind"] == "kantor" and rnd.random() < 0.5:
            c.execute("UPDATE computers SET role='biasa' WHERE mac=?", (p["mac"],))
        elif p["kind"] == "nyala-terus" and rnd.random() < 0.5:
            c.execute("UPDATE computers SET role='biasa' WHERE mac=?", (p["mac"],))
    for p in pcs:
        if p["mac"] in movers:
            c.execute("UPDATE computers SET expected_ip=(SELECT old_ip FROM ip_history WHERE mac=? AND old_ip IS NOT NULL LIMIT 1) WHERE mac=?",
                      (p["mac"], p["mac"]))
print(f"Selesai: {len(pcs)} PC, {n} laporan simulasi, database {args.db}")
