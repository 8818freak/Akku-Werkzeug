# Erzeugt die Sammlung isi-tum.toml aus der ISI/TUM-Tabelle (Battery Cell Database v01, Zenodo 10679242).
# Generates the isi-tum.toml collection from the ISI/TUM table.
# Eingabe: JSON der Tabellenzeilen (werkzeuge/isi_lesen.py liest die XLSX mit dem Leser der App).
# Input: JSON of the table rows (werkzeuge/isi_lesen.py reads the XLSX with the app's reader).
# Aufruf / usage:  python3 -I isi_erzeugen.py v01.json mitgeliefert.toml isi-tum.toml bericht.json
# Mac-App 3.5: Akkutyp nach Ladeschluß (Spalte OCV_Volt), im Zweifel der niedrigere; LTO als eigener Typ;
# einsatz "heimspeicher"; Namensnennung mit Urhebern. / type by end-of-charge voltage, LTO own type.
import json, re, sys, tomllib, collections

QUELL_JSON, MITGELIEFERT, ZIEL, BERICHT = sys.argv[1:5]
b = json.load(open(QUELL_JSON)); kopf = b[0]; I = {k: i for i, k in enumerate(kopf)}
mit = tomllib.load(open(MITGELIEFERT, "rb"))["vorlage"]
DOI = "https://doi.org/10.5281/zenodo.10679242"
NENNUNG = "Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM, Battery Cell Database v01 (Zenodo 10.5281/zenodo.10679242)"
EINSATZ_LFP = "heimspeicher"   # Anzeige: „Heimspeicher/Wohnmobil (Einzelzelle, nur mit BMS)“


def g(r, k):
    """Zellwert der Spalte k; Platzhalter wie „not defined“ oder „-“ werden zu None.
    EN: cell value of column k; placeholders like "not defined" or "-" become None."""
    i = I[k]; x = r[i] if i < len(r) else ""
    if isinstance(x, str):
        x = x.replace("\xa0", " ").replace("\u2011", "-").strip()
        if x in ("", "-", "not defined", "not available", "not applicable", "x", "(x)"):
            return None
    return x


def zahl(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def fz(x, n=3):
    """Zahl als Text mit Komma, ohne überflüssige Nullen; ganze Zahlen ohne Nachkommastellen.
    EN: number as text with a decimal comma and no extra zeros; integers without decimals."""
    if isinstance(x, int) or float(x).is_integer():
        return str(int(x))
    return ("%.*f" % (n, x)).rstrip("0").rstrip(".").replace(".", ",")


def rd(x, n=3):
    x = round(float(x), n)
    return int(x) if x.is_integer() and n == 0 else x


# ------------------------------------------------------------------ Ausschlüsse mit Grund
AUS = {}
def aus(grund, *idx):
    for i in idx:
        AUS[i] = grund

# Fahrzeug-Ableitungen (Werte aus Fahrzeugkonfiguration, kein Zelldatenblatt)
aus("Fahrzeugwerte (aus Fahrzeugkonfiguration errechnet, kein Zelldatenblatt)", "TUM-05", "TUM-06", "TUM-08", "ISI-126")
# Industrie/Raumfahrt/Militär, kein Handel für Privat
saft_vl = [r[0] for r in b[1:] if str(r[I["Company"]]).startswith("Saft") and str(r[I["Product_Number"]]).startswith(("VL", "VES"))]
aus("Saft VL/VES: Raumfahrt-/Militär-/Hybrid-Industriezelle, nicht im Handel für Privat", *saft_vl)
aus("Eagle Picher: Raumfahrt-/Militärzelle, nicht im Handel für Privat",
    *[r[0] for r in b[1:] if str(r[I["Company"]]).startswith("Eagle Picher")])
aus("Quallion: Medizin-/Raumfahrtzelle, nicht im Handel", "SDL-2524")
aus("Entwicklungsmuster ohne Händlerverfügbarkeit (Zenlabs/Envia)", "ISI-120", "SDL-25621", "SDL-25622")
aus("Entwicklungsmuster/Luftfahrt-Sonderzelle ohne Händlerverfügbarkeit (Amprius)", "SDL-26872", "SDL-26901")
aus("Großrundzelle ≥ 55 mm (Industrie/Hochstrom, Hersteller Gaia/EAS so nicht mehr am Markt)",
    "ISI-157a", "ISI-157b", "SDL-16835a", "SDL-16835b", "SDL-22176a", "SDL-22176b", "ISI-047")
aus("EAS 34-mm-Hochstromzelle (Industrie/Hybrid), nicht im Handel für Privat",
    "SDL-22470a", "SDL-22470b", "SDL-25591a", "SDL-25591b")
# Dubletten innerhalb der Tabelle (anderer Datensatz derselben Zelle übernommen)
aus("Dublette in der Tabelle (gleiche Zelle, anderer Prüfzustand)", "ISI-026a", "ISI-033b", "ISI-032b", "ISI-032c",
    "ISI-103b", "ISI-078b", "ISI-079b", "ISI-160b", "TUM-001b", "TUM-001c", "TUM-001d",
    "SDL-23543b", "SDL-23544b", "SDL-23547b", "SDL-20371a", "SDL-20371b")
for r in b[1:]:
    if re.match(r"SDL-2(0\d\d\d|306\d|307\d)b$", r[0]):
        AUS[r[0]] = "Dublette in der Tabelle (gleiche Zelle, anderer Prüfzustand)"
aus("Dublette in der Tabelle (GEB 32650 doppelt: ISI-071/SDL-12690)", "SDL-12690")
aus("Dublette in der Tabelle (CALB CAM72 doppelt; Maße dieser Zeile unplausibel: 1,7 kg in 0,51 l)", "ISI-149")
aus("Dublette in der Tabelle (gleiche Zelle, Zyklenzahl bei 100 % statt 80 % DoD)", "ISI-077b")
aus("Großrundzelle 55 × 380 mm (Industrie, Datenblatt 2013), nicht im Handel für Privat", "SDL-23465")
aus("wohl dieselbe Zelle wie die mitgelieferte A123 AMP20M1HD-A (gleiche Maße/Masse)", "ISI-146")


def chem_von(r):
    c, d = str(g(r, "Chemistry") or ""), str(g(r, "Chemistry_Detail") or "")
    return c, d


# ------------------------------------------------------------------ Dubletten zu mitgeliefert.toml
mit_norm = {}
for v in mit:
    mit_norm[norm(v["modell"])] = v["id"]
def dublette_mit(prod, firma):
    """id einer schon mitgelieferten Vorlage für dasselbe Modell oder None (Herstellerpräfix wird ignoriert).
    EN: id of an already shipped preset for the same model or None (the maker prefix is ignored)."""
    n = norm(prod)
    for f in ("panasonic", "samsung", "lgchem", "molicel"):
        if n.startswith(f):
            n = n[len(f):]
    if n in mit_norm:
        return mit_norm[n]
    for m, i in mit_norm.items():
        if len(m) >= 6 and (n == m or (n.startswith(m) and len(n) - len(m) <= 1)):
            return i
    return None


STANDARD = [(14, 50), (18, 35), (18, 49), (18, 65), (20, 65), (20, 70), (21, 70), (26, 65), (26, 70), (32, 60),
            (32, 65), (32, 70), (33, 140), (34, 48), (34, 57), (37, 57), (38, 120), (38, 140), (40, 152), (66, 160)]
def bauform(r):
    """Bauform: prismatisch/Pouch aus der Formatspalte, sonst Rundzellenmaß aus Typnummer oder Abmessungen.
    EN: cell format: prismatic/pouch from the format column, else the round cell size from the part number or size."""
    f = g(r, "Cell_Format")
    if f == "Prismatic":
        return "Prismatisch"
    if f == "Pouch":
        return "Pouch"
    p = str(g(r, "Product_Number") or "")
    m = re.search(r"(?<!\d)(14500|18350|18490|18650|20650|20700|21700|26650|26700|32600|32650|32700|38120|38140|40152)(?!\d)", p)
    if m:
        return m.group(1)
    d, hh = g(r, "Diameter_mm"), g(r, "Thickness_Height_mm")
    if zahl(d) and zahl(hh):
        di = int(d)
        for sd, sh in STANDARD:
            ref = sh if sh > 99 else sh
            if sd == di and abs(hh - (sh if sh > 99 else sh)) <= 5.5:
                return "%d%d" % (sd, sh) + ("0" if sh < 100 else "")
        return "Rund %s × %s mm" % (fz(d, 1), fz(hh, 1))
    return "Rundzelle"


FIRMA = {"Eemb Co": "EEMB", "Keeppower": "KeepPower", "Thunder-Sky": "Thunder Sky (heute Winston Battery)",
         "JIANGSU HIGEE": "Jiangsu Higee", "GBS ZhEJIANG Systems": "GBS Zhejiang", "COSLIGHT": "Coslight",
         "ECO POWER GROUP": "Eco Power Group", "ENERDEL": "EnerDel", "ENERTECH": "EnerTech", "LECLANCHÉ": "Leclanché",
         "ENAX": "ENAX", "Kayo battery co., ltd": "Kayo Battery", "Wuhan Lisun Power Corp. Ltd": "Wuhan Lisun Power",
         "Guangzhou FULLRIVER Battery New Technology Co": "Guangzhou Fullriver", "Lishen": "Tianjin Lishen",
         "E-One Moli Energy (Canada) Limited": "E-One Moli Energy", "Tesla/Panasonic": "Tesla/Panasonic"}
KURZ = {"Thunder Sky (heute Winston Battery)": "Thunder Sky", "General Electronics Battery Co": "GEB",
        "Yoku Energy (Shenzhen) Co": "Yoku", "ATL - Amperex Technology": "ATL", "Neosonic Li-Polymer Energy": "Neosonic",
        "Advanced Electronics Energy": "AEE", "Chengdu Jianzhong Lithium Battery Company Ltd": "Chengdu Jianzhong",
        "Dongguan K-Tech New Energy": "K-Tech", "Hangzhou Future Power Technology Co": "Future Power",
        "CRJ Technology Limited": "CRJ", "Jiangsu FREY": "FREY", "Optimum Battery Co Ltd": "Optimum",
        "Auto Energy Technology Co": "Auto Energy", "HYB Battery Co": "HYB", "Amita Technologies": "Amita",
        "GS Yuasa Technology": "GS Yuasa", "Guangzhou Fullriver": "Fullriver", "Wuhan Lisun Power": "Lisun",
        "E-One Moli Energy": "Molicel", "Tianjin Lishen": "Lishen", "Eco Power Group": "Eco Power",
        "GBS Zhejiang": "GBS", "Jiangsu Higee": "Higee", "Kayo Battery": "Kayo", "BMZ / Sony": "BMZ/Sony",
        "BMZ / TerraE": "BMZ/TerraE", "Samsung SDI": "Samsung", "LG Chem": "LG", "EVE Energy": "EVE",
        "Great Power": "Great Power", "Melasta": "Melasta", "Battronix": "Battronix", "Hitachi": "Hitachi"}

vorlagen, weg, warn, nicht_abb = [], [], [], []
gesehen_ids = {v["id"] for v in mit}
STATS = collections.Counter()

for r in b[1:]:
    idx = r[0]
    firma0 = str(g(r, "Company") or "unbekannt")
    prod = str(g(r, "Product_Number") or "").strip()
    c, d = chem_von(r)
    cap = g(r, "Capacity_Ah")
    lto = c == "LTO" or d == "LTO"
    if idx in AUS:
        weg.append((idx, firma0, prod, cap, AUS[idx])); continue
    if not zahl(cap) and not zahl(g(r, "NomVoltage_Volt")):
        weg.append((idx, firma0, prod, cap, "weder Nennkapazität noch Nennspannung")); continue
    if zahl(cap) and cap > 320:
        weg.append((idx, firma0, prod, cap, "über 320 Ah")); continue
    bf = bauform(r)
    lfp = c == "LFP"
    if not lfp and zahl(cap) and cap > 105 and bf in ("Pouch", "Prismatisch"):
        weg.append((idx, firma0, prod, cap, "Li-Ion-Großzelle über ~100 Ah (Fahrzeug)")); continue
    dub = None if idx == "ISI-125" else dublette_mit(prod, firma0)
    if dub:
        weg.append((idx, firma0, prod, cap, "schon in mitgeliefert.toml (%s)" % dub)); continue

    ocv = g(r, "OCV_Volt"); unenn = g(r, "NomVoltage_Volt"); ucut = g(r, "CutOff_Voltage_Volt")
    firma = FIRMA.get(firma0, firma0)
    modell = prod
    for pre in ("Panasonic ", "Sinopoly "):
        if modell.startswith(pre) and not modell.endswith("Ah"):
            modell = modell[len(pre):]
    hin, quellen = [], {}
    # Akkutyp nach Chemie und Ladeschluß
    if lto:
        # Mac-App 3.5: Lithiumtitanat, Ladeschluß 2,7–2,8 V – eigener Typ, kein ALC-Gerät lädt ihn
        # lithium titanate, own type, no ALC device charges it
        typ = "lto"; chemie = "LTO (Lithiumtitanat-Anode)"
        uls = ocv if zahl(ocv) and 2.6 <= ocv <= 2.85 else 2.7
        if uls != ocv:
            quellen["u_ladeschluss_v"] = "generisch nach Chemie (LTO 2,70 V)"
        hin.append("LTO-Zelle: Ladeschluß %s V – kein ALC-Gerät hat dafür ein Ladeverfahren; keinesfalls als Li-Ion oder LiFePO4 laden." % fz(uls))
    elif lfp:
        typ = "lifepo4"; uls = 3.65; chemie = "LiFePO4"
        if ocv != 3.65:
            hin.append("Tabelle nennt als Ladeschluß (Spalte „OCV_Volt“) %s V – für LiFePO4 untypisch, hier 3,65 V (generisch nach Chemie) eingetragen; Datenblatt prüfen." % fz(ocv))
            quellen["u_ladeschluss_v"] = "generisch nach Chemie (LiFePO4 3,65 V)"
    else:
        kath = d if d and d != "-" else {"Ni-Rich": "Ni-reich, NMC/NCA nicht angegeben", "LCO": "LCO",
                                          "not defined": "Kathode nicht angegeben"}.get(c, c)
        chemie = "Li-Ion (%s)" % kath.replace("NMC811", "NMC 811")
        if not zahl(ocv):
            typ, uls = "lipo", 4.2
            quellen["u_ladeschluss_v"] = "generisch nach Chemie (Li-Ion 4,20 V)"
        elif ocv <= 4.15:
            typ, uls = "liion", ocv
            if ocv > 4.1:
                hin.append("Ladeschluß laut Tabelle 4,15 V – als Li-4.1 (4,10 V) eingeordnet, damit nicht überladen wird; volle Kapazität wird so nicht ganz erreicht.")
        elif ocv < 4.3:
            typ, uls = "lipo", ocv
            if ocv > 4.2:
                hin.append("Ladeschluß laut Tabelle %s V – am Gerät als Li-4.2 (4,20 V) geladen, also leicht unter Vollladung." % fz(ocv))
        else:
            typ, uls = "li435", ocv
            if ocv > 4.35:
                hin.append("Ladeschluß laut Tabelle %s V – am Gerät als Li-4.35 geladen, also unter Vollladung." % fz(ocv))
        if c == "not defined":
            hin.append("Zellchemie in der Tabelle nicht angegeben; nach Ladeschluß %s V / Nennspannung %s V als Li-Ion eingeordnet." % (fz(ocv), fz(unenn)))
    v = collections.OrderedDict()
    mah = rd(cap * 1000, 0) if zahl(cap) else None
    kurz = KURZ.get(firma, firma)
    mk = modell
    for pre in (kurz, firma0.split()[0], firma0.split("/")[0].strip()):
        if mk.lower().startswith(pre.lower() + " "):
            mk = mk[len(pre) + 1:].strip()
    mk = re.sub(r"\s*/\s*\d+\s*Ah$", "", mk, flags=re.I)
    teile = [kurz, mk, bf.lower() if bf in ("Prismatisch", "Pouch") else bf, str(mah or "")]
    kid = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", " ".join(teile).lower().replace("ä", "ae").replace("é", "e"))).strip("-")
    n = 2; basis = kid
    while kid in gesehen_ids:
        kid = "%s-%d" % (basis, n); n += 1
    gesehen_ids.add(kid)
    v["id"] = kid; v["version"] = 1; v["hersteller"] = firma; v["modell"] = modell
    ah = fz(cap, 3)
    if bf in ("Prismatisch", "Pouch"):
        art = "LTO-Zelle" if lto else ("LiFePO4-Zelle" if lfp else "Li-Ion-Zelle")
        v["bezeichnung"] = "%s %s %s %s V %s Ah (%s)" % (kurz, mk, art, fz(unenn, 3) if zahl(unenn) else "?", ah,
                                                         "prismatisch" if bf == "Prismatisch" else "Pouch")
        if not modell.lower().replace(" ", "").endswith("ah") or True:
            pass
    else:
        v["bezeichnung"] = "%s %s %s%s mAh" % (kurz, mk, "LTO " if lto else ("LiFePO4 " if lfp else ""), fz(mah))
    v["bezeichnung"] = re.sub(r"\s+", " ", v["bezeichnung"])
    v["bauform"] = bf; v["akkutyp"] = typ; v["chemie"] = chemie; v["zellen"] = 1
    if zahl(unenn):
        v["u_nenn_v"] = rd(unenn)
    else:
        v["u_nenn_v"] = 2.3 if lto else (3.2 if lfp else 3.6)
        quellen["u_nenn_v"] = "generisch nach Chemie"
    if mah:
        v["c_typ_mah"] = mah
    cur = {}
    for f, k in (("i_lad_std_a", "Charge_Standard_A"), ("i_lad_max_a", "Charge_MaxConstant_A"),
                 ("i_entl_std_a", "Discharge_Standard_A"), ("i_entl_max_a", "Discharge_MaxConstant_A")):
        x = g(r, k)
        if zahl(x):
            cur[f] = rd(x)
    # Auffällige Ladeströme (wohl Abschaltstrom statt Ladestrom)
    if "i_lad_std_a" in cur and zahl(cap) and cur["i_lad_std_a"] < 0.05 * cap:
        hin.append("Standardladestrom laut Tabelle nur %s A (%s C) – wohl Abschaltstrom statt Ladestrom; weggelassen." % (fz(cur["i_lad_std_a"]), fz(cur["i_lad_std_a"] / cap, 2)))
        warn.append((idx, kid, "Standardladestrom %s A < 0,05 C – weggelassen (wohl Abschaltstrom)" % fz(cur.pop("i_lad_std_a"))))
    for s, m in (("i_lad_std_a", "i_lad_max_a"), ("i_entl_std_a", "i_entl_max_a")):
        if s in cur and m in cur and cur[s] > cur[m] * 1.0001:
            warn.append((idx, kid, "%s %s A > %s %s A – Standardwert weggelassen" % (s, fz(cur[s]), m, fz(cur[m]))))
            hin.append("Tabelle: Standardstrom %s A größer als Höchststrom %s A – Standardwert weggelassen." % (fz(cur[s]), fz(cur[m])))
            cur.pop(s)
    v.update(cur)
    if zahl(cap):
        if "i_lad_max_a" in cur and cur["i_lad_max_a"] > 10 * cap:
            warn.append((idx, kid, "Ladestrom höchstens %s A = %s C (> 10 C)" % (fz(cur["i_lad_max_a"]), fz(cur["i_lad_max_a"] / cap, 1))))
        lmax = cur.get("i_lad_max_a", cur.get("i_lad_std_a"))
        emax = cur.get("i_entl_max_a", cur.get("i_entl_std_a"))
        if lmax and emax and lmax > emax * 1.0001:
            warn.append((idx, kid, "Ladestrom %s A > Entladestrom %s A" % (fz(lmax), fz(emax))))
    v["u_ladeschluss_v"] = uls
    if zahl(ucut):
        v["u_entladeschluss_v"] = rd(ucut)
        if ucut > v["u_nenn_v"]:
            warn.append((idx, kid, "Entladeschluß über Nennspannung")); del v["u_entladeschluss_v"]
    zy = g(r, "CycleLife")
    if isinstance(zy, int) and zy > 0:
        v["zyklen"] = zy
        tz = []
        rest = g(r, "LastCycle_ResidualCapacity_%")
        if zahl(rest):
            tz.append("bis %s %% Restkapazität" % fz(rest))
        cl, cd = g(r, "Crate_Charge_cyclelife"), g(r, "Crate_Discharge_cyclelife")
        if zahl(cl) or zahl(cd):
            tz.append("%sC laden / %sC entladen" % (fz(cl, 2) if zahl(cl) else "?", fz(cd, 2) if zahl(cd) else "?"))
        dod = g(r, "t_cycle_DOD")
        if zahl(dod):
            tz.append("%s %% DoD" % fz(dod * 100 if dod <= 1 else dod, 0))
        if tz:
            v["zyklen_bedingung"] = "%d Zyklen %s" % (zy, ", ".join(tz))
    w = g(r, "Weight_gr")
    if zahl(w):
        v["masse_g"] = rd(w, 1)
    if lfp and bf in ("Prismatisch", "Pouch") and zahl(cap) and cap >= 20:
        v["einsatz"] = EINSATZ_LFP
    v["quelle"] = "%s#%s" % (DOI, idx)
    if quellen:
        v["quellen"] = quellen
    v["stand"] = "2026-12-25"; v["sicherheit"] = "datenbank"; v["lizenz"] = "CC BY 4.0"; v["namensnennung"] = NENNUNG
    # Hinweistext
    doc = g(r, "DocumentID_Date"); jahr = g(r, "Year"); notiz = g(r, "Notes")
    t = "Werte aus der ISI/TUM Battery Cell Database v01 (Zeile %s" % idx
    if doc:
        t += ", Dokument %s" % str(doc).strip()
    if isinstance(jahr, int):
        t += ", Datenblatt %d" % jahr
    t += "); die Tabelle enthält keine Datenblatt-URL."
    if notiz and notiz not in ("TUM", "Batemo", "SDL", "Paper") and not re.match(r"^SDL[-_ ]?\d+$", notiz):
        t += " Anmerkung der Tabelle: „%s“." % notiz
    elif notiz == "Paper":
        t += " Werte laut Tabelle aus einer Veröffentlichung, nicht aus dem Datenblatt."
    meth = g(r, "Charging Methode")
    cv = g(r, "Crate_CV_cutoff")
    if meth:
        t += " %s%s." % (meth, (", Abschaltstrom %sC" % fz(cv, 3)) if zahl(cv) else "")
    if zahl(ocv) and "u_ladeschluss_v" not in quellen:
        t += " Ladeschluß = Spalte „OCV_Volt“ (%s V)." % fz(ocv)
    L, H, W, D = g(r, "Length_mm"), g(r, "Thickness_Height_mm"), g(r, "Width_mm"), g(r, "Diameter_mm")
    if zahl(D) and zahl(H):
        t += " Maße Ø %s × %s mm." % (fz(D, 2), fz(H, 2))
    elif zahl(L) and zahl(H) and zahl(W):
        t += " Maße %s × %s × %s mm." % (fz(L, 2), fz(H, 2), fz(W, 2))
    if lto:
        t += " Temperaturbereiche nicht in der Tabelle – Datenblatt prüfen."
    else:
        t += " Temperaturbereiche nicht in der Tabelle – %s grundsätzlich nicht unter 0 °C laden." % ("LFP" if lfp else "Li-Ion")
    if hin:
        t += " " + " ".join(hin)
    if idx in ("ISI-032a",):
        t += " Die Tabelle führt dieselbe Zelle zusätzlich mit 1C- und 0,5C-Prüfverfahren (ISI-032b/c)."
    if idx == "ISI-160a":
        t += " Zweiter Datensatz ISI-160b nennt 3950 mAh (wohl Mindestkapazität)."
        v["c_min_mah"] = 3950
    if idx == "SDL-25565":
        t += " Doppelt in der Tabelle (auch ISI-080 mit 0,96 A Standardladung, 3,4 A max.)."
    if idx == "ISI-061":
        t += " Achtung: Modellname nennt 30 Ah, die Tabelle 25 Ah – Datenblatt prüfen."
    if idx == "ISI-055":
        t += " Achtung: Tabelle 17,5 Ah, Masse 850 g doppelt so hoch wie bei der 17,5-Ah-Schwester CE175 – Kapazität (Modell „CE250“ = 25 Ah?) prüfen."
    if firma0.startswith("Wuhan Lisun"):
        t += " Ströme der Lisun-Zeilen in der Tabelle teils auffällig niedrig (1 A bei 4–6,5 Ah) – Datenblatt prüfen."
    if firma0 in ("CATL",) and "LiFePO4" in prod:
        t += " Kein Typenschild-Modellname in der Tabelle (nur „%s“)." % prod
    if idx == "ISI-077a":
        t += " Die Tabelle nennt dieselbe Zelle auch mit 15000 Zyklen bei 100 % DoD (ISI-077b)."
    if lfp and zahl(cap) and cap >= 20 and bf != "Pouch":
        t += " Einzelzelle für Heimspeicher/Wohnmobil – im Verbund nur mit BMS; am Ladegerät nur innerhalb der Gerätegrenzen (wenige Ampere), eine Vollladung dauert sehr lange."
    elif zahl(cap) and cap >= 20:
        t += " Großzelle (Fahrzeug/Industrie); im Heimbereich allenfalls als Second-Life-Zelle mit BMS, am Ladegerät nur innerhalb der Gerätegrenzen."
    if bf == "Pouch" and zahl(cap) and cap >= 10:
        t += " Pouchzelle braucht mechanische Verspannung."
    if isinstance(jahr, int) and jahr <= 2012:
        t += " Datenblatt von %d – Zelle evtl. nicht mehr lieferbar." % jahr
    v["hinweis"] = t
    vorlagen.append((idx, v))
    STATS[typ] += 1


# ------------------------------------------------------------------ TOML schreiben
def tw(x):
    """Python-Wert als TOML-Wert (bool, Zahl, Inline-Tabelle, Text mit \\ und " maskiert).
    EN: Python value as a TOML value (bool, number, inline table, text with \\ and " escaped)."""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        return repr(x)
    if isinstance(x, dict):
        return "{ " + ", ".join("%s = %s" % (k, tw(w)) for k, w in x.items()) + " }"
    # Mac-App 0.9.2: auch Zeilenumbrüche, Tabulatoren und andere Steuerzeichen maskieren (sonst ungültiges TOML)
    # Mac app 0.9.2: also escape line breaks, tabs and other control characters (otherwise invalid TOML)
    s = str(x).replace("\\", "\\\\").replace('"', '\\"')
    s = s.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    s = "".join(c if (ord(c) >= 0x20 and ord(c) != 0x7F) else "\\u%04X" % ord(c) for c in s)
    return '"' + s + '"'

LI = ("liion", "lipo", "li435")
GRUPPEN = [("Li-Ion-Rundzellen (Li-4.2/Li-4.1/Li-4.35)", lambda v: v["akkutyp"] in LI and v["bauform"] not in ("Prismatisch", "Pouch")),
           ("Li-Ion-Pouch- und prismatische Zellen", lambda v: v["akkutyp"] in LI and v["bauform"] in ("Prismatisch", "Pouch")),
           ("LiFePO4-Rundzellen", lambda v: v["akkutyp"] == "lifepo4" and v["bauform"] not in ("Prismatisch", "Pouch")),
           ("LiFePO4-Pouch- und prismatische Zellen (Heimspeicher/Wohnmobil)", lambda v: v["akkutyp"] == "lifepo4" and v["bauform"] in ("Prismatisch", "Pouch")),
           ("LTO-Zellen (Lithiumtitanat – kein ALC-Gerät lädt sie)", lambda v: v["akkutyp"] == "lto")]
z = ["# " + "=" * 93,
     "#  Akkuvorlagen für „Mathias Akku-Werkzeug“ – Ergänzung aus der ISI/TUM Battery Cell Database",
     "#  Battery templates – supplement from the ISI/TUM Battery Cell Database",
     "#",
     "#  Urheber: Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM (TU München): Battery Cell Database, Zenodo,",
     "#  Fassung v01 (19.02.2024), https://doi.org/10.5281/zenodo.10679242 (alle Fassungen: 10.5281/zenodo.10604027).",
     "#  Lizenz der Daten: CC BY 4.0 – https://creativecommons.org/licenses/by/4.0/ . Geändert: Auswahl für den",
     "#  Heimbereich, Einheiten umgerechnet (Ah → mAh), Akkutyp zugeordnet, Dubletten entfernt, Hinweise ergänzt.",
     "#  Die Datenbank übernimmt keine Gewähr; Werte nicht direkt vom Datenblatt (sicherheit = \"datenbank\").",
     "#  quelle = DOI der Fassung + „#Zeile“ (Spalte Index der Tabelle); Datenblatt-URLs enthält die Tabelle nicht.",
     "#  Temperaturbereiche fehlen in der Tabelle. Keine Dubletten zu mitgeliefert.toml (Stand 25.12.2026).",
     "#  Erzeugt mit werkzeuge/isi_erzeugen.py (Mac-App 3.5); akkutyp nach Ladeschluß (OCV_Volt), im Zweifel der",
     "#  niedrigere. LTO-Zellen (2,7–2,8 V) haben den Typ \"lto\" – kein ALC-Gerät lädt sie, sie erscheinen grau.",
     "#  %d Vorlagen: %s." % (len(vorlagen), ", ".join("%s %d" % kv for kv in sorted(STATS.items()))),
     "# " + "=" * 93,
     'format = "akku-werkzeug-akkuvorlagen"', "formatversion = 1",
     'sammlung = "ISI/TUM Zelldatenbank – Heimbereich"', 'stand = "2026-12-25"', 'lizenz = "CC BY 4.0"',
     'namensnennung = "Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM, Battery Cell Database v01, Zenodo 10.5281/zenodo.10679242; Auswahl: Mathias Akku-Werkzeug"',
     'lizenz_link = "https://creativecommons.org/licenses/by/4.0/deed.de"', ""]
for titel, fn in GRUPPEN:
    teil = [v for _, v in vorlagen if fn(v)]
    teil.sort(key=lambda v: (v["bauform"], v["hersteller"].lower(), v.get("c_typ_mah", 0)))
    z.append("# " + "-" * 80 + " " + titel + " (%d)" % len(teil))
    for v in teil:
        z.append("[[vorlage]]")
        for k, w in v.items():
            z.append("%s = %s" % (k, tw(w)))
        z.append("")
open(ZIEL, "w").write("\n".join(z))

json.dump(dict(uebernommen=[(i, v["id"], v["akkutyp"], v["bauform"]) for i, v in vorlagen], weg=weg, warn=warn,
               nicht_abb=nicht_abb, stats=STATS), open(BERICHT, "w"), ensure_ascii=False, indent=1)
print(len(vorlagen), STATS, "weg", len(weg), "nicht abbildbar", len(nicht_abb))
