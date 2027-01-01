# -*- coding: utf-8 -*-
# Mac-App 0.8.0: Auswertung (Läufe, Zweipunkt, Statistik, CSV/Bild, Trend, Vorlagen), Zustellung von Meldungen
# (global, je Benutzer, an den Starter, Ruhezeit, Handy-Eingang), Temperaturfühler, Datenmonitor (Positivliste).
# Eigenes HOME, offscreen, keine echte Schnittstelle, kein Netz (Attrappen für MQTT/AGFEO/Webhook).
# 0.8.0: analysis, notification delivery, temperature sensors, data monitor. Own HOME, offscreen, no network.
import datetime, json, os, shutil, sys, tempfile, time, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-1234567890"
AMW = os.path.join(HIER, "daten", "alt_kanal2.amw")


def amw_schreiben(pfad, cap_ah=1.0, temp=True):
   """Kleine Entladekurve 1 A, Dauer nach Kapazität. / small 1 A discharge curve."""
   z = ["# Messdatendatei des Programms pyalc7t angelegt 01-02-2025 10:00:00", "#",
        "# Kanal:              1         Programm:     Entladen", "# Zellenzahl:         4         Akkutyp:      NiCd/NiMH",
        "# Nennkapazität:  2.000 Ah    Entladestrom: 1.000 A", "# Messwerte", "# Zeit [Sek] Spannung [V] Strom [A]"]
   n = int(cap_ah * 3600 / 60)
   for k in range(n + 1):
      z.append("  %06d        %.3f      1.000" % (k * 60, 5.2 - 1.0 * k / n))
      if temp and k % 5 == 0:
         z.append("# Temperatur: %06d Akku %.1f Trafo - Kühlkörper -" % (k * 60, 25 + k * 0.2))
   with open(pfad, "w") as f:
      f.write("\n".join(z) + "\n")


class Basis(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      from pyalc7t import akkudb, plattform
      cls.ordner = os.path.join(plattform.daten_ordner(), "t080")
      os.makedirs(cls.ordner, exist_ok=True)
      with akkudb.db() as c:
         c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform) VALUES(?,?,?,?,?,?,?)",
                   ("T080", AKKU_TYP_NIMH, 4, 2.0, 1.0, 1.0, "AA"))
         vid = c.execute("SELECT id FROM vorlagen WHERE name='T080'").fetchone()[0]
         c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES('A80', ?, date('now'))", (vid,))
         c.execute("DELETE FROM vorgaenge WHERE nummer='A80'")
         heute = datetime.date.today()
         for k, ah in enumerate((2.0, 1.95, 1.9, 0.4, 1.8, 1.75)):          # 0.4 = Ausreißer / outlier
            p = os.path.join(cls.ordner, "lauf%d.amw" % k)
            amw_schreiben(p, ah)
            d = (heute - datetime.timedelta(days=60 * (6 - k))).strftime("%Y-%m-%d 12:00")
            c.execute("INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis,messdatei) "
                      "VALUES('A80',1,'Entladen',?,?,0,?,'beendet',?)", (d, d, ah, p))


class Auswertung(Basis):
   def test_lauf_zweipunkt_statistik_csv(self):
      from pyalc7t import auswertung as AW
      l = AW.lauf_lesen(os.path.join(self.ordner, "lauf0.amw"))
      self.assertIsNotNone(l)
      self.assertEqual(l["zellen"], 4)
      self.assertAlmostEqual(l["punkte"][-1][3], 2000.0, delta=1)          # 2 Ah bei 1 A / 2 Ah at 1 A
      self.assertLess(l["punkte"][0][2], 0)                                   # Entladen: Strom negativ
      self.assertTrue(any(p[4] is not None for p in l["punkte"]))           # Temperatur zugeordnet
      self.assertEqual(len(AW.reihe(l, "ladung", "u")), len(l["punkte"]))
      self.assertAlmostEqual(AW.reihe(l, "zeit", "u", je_zelle=True)[0][1], 5.2 / 4, places=3)
      m = AW.zweipunkt(l, 30, 60)                                             # Minuten / minutes
      self.assertAlmostEqual(m["dt_s"], 1800, delta=1)
      self.assertAlmostEqual(m["dc_mah"], 500, delta=2)
      self.assertLess(m["du"], 0)
      self.assertGreater(m["e_wh"], 0); self.assertGreater(m["p_mittel_w"], 3)
      self.assertEqual(AW.zweipunkt(l, 60, 30)["dt_s"], m["dt_s"])          # Reihenfolge egal / order irrelevant
      s = AW.statistik(l)
      self.assertEqual(s["verletzungen"], [])
      self.assertAlmostEqual(s["entl_mah"], 2000, delta=2)
      self.assertAlmostEqual(s["u_max"], 5.2, places=3)
      s = AW.statistik(l, dict(u_max=5.0, i_max=0.5, t_max=30, dauer_max_h=1, u_min=None))
      self.assertEqual(len(s["verletzungen"]), 4, s["verletzungen"])
      csv = AW.csv_text(l)
      self.assertTrue(csv.startswith("zeit_s;spannung_v;strom_a;ladung_mah;temperatur_c\n"))
      self.assertIn("5,200;-1,000", csv)
      self.assertIn("5.200,-1.000", AW.csv_text(l, dezimal=".", trenner=","))
      self.assertIsNone(AW.lauf_lesen(os.path.join(self.ordner, "fehlt.amw")))
      self.assertIsNotNone(AW.lauf_lesen(AMW))

   def test_trend_ausreisser_vorlagen(self):
      from pyalc7t import auswertung as AW, verlauf
      self.assertEqual(AW.ausreisser([2.0, 1.95, 1.9, 0.4, 1.8, 1.75]), {3})
      self.assertEqual(AW.ausreisser([1, 2]), set())
      laeufe = AW.laeufe_fuer("A80")
      self.assertEqual(len(laeufe), 6)
      d = verlauf.daten("A80")
      kap = d["kap"] if d and len(d["kap"]) >= 6 else [
         (datetime.datetime.now() - datetime.timedelta(days=60 * (6 - k)), ah, None)
         for k, ah in enumerate((2.0, 1.95, 1.9, 0.4, 1.8, 1.75))]
      tr = AW.trend(kap, 2.0, 80.0, True)
      self.assertIsNotNone(tr)
      self.assertEqual(len(tr["ausreisser"]), 1)
      self.assertLess(tr["steigung_ah_jahr"], 0)
      self.assertIsNotNone(tr["prognose"])
      self.assertGreater(tr["prognose"], datetime.datetime.now())
      self.assertAlmostEqual(tr["schwelle_ah"], 1.6)
      tr2 = AW.trend(kap, 2.0, 80.0, False)
      self.assertEqual(tr2["ausreisser"], [])
      self.assertLess(tr2["r2"], tr["r2"])                                    # mit Ausreißer schlechter
      self.assertIsNone(AW.trend(kap[:2], 2.0))
      AW.vorlage_speichern("Ladung je Zelle", dict(x="ladung", reihe="u", je_zelle=True))
      self.assertEqual(AW.vorlagen()["Ladung je Zelle"]["x"], "ladung")
      with self.assertRaises(ValueError):
         AW.vorlage_speichern("  ", {})
      AW.vorlage_loeschen("Ladung je Zelle")
      self.assertNotIn("Ladung je Zelle", AW.vorlagen())

   def test_dialog(self):
      from pyalc7t import auswertung_dialog as AD, auswertung as AW
      from PySide6 import QtCore
      d = AD.AuswertungDialog(None, "A80")
      self.assertEqual(d.liste.count(), 6)
      self.assertEqual(len(d.gewaehlte()), 1)
      for i in range(3):
         d.liste.item(i).setCheckState(QtCore.Qt.Checked)
      self.assertEqual(len(d.gewaehlte()), 3)
      self.assertGreaterEqual(len(d.diagramm.chart().series()), 3)
      d.marke_setzen("A", 10.0); d.marke_setzen("B", 40.0)
      self.assertIn("Zwischen A und B", d.messung.text())
      self.assertAlmostEqual(d.letzte_messung["dt_s"], 1800, delta=2)
      d.x.setCurrentIndex(d.x.findData("ladung"))
      d.grenzen["u_max"].setValue(5.0)
      self.assertTrue(d.letzte_statistik["verletzungen"])
      self.assertIn("Grenzwerte überschritten", d.stat.toHtml())
      tmp = tempfile.mkdtemp(dir=os.environ["HOME"])
      p = d.csv_sichern(os.path.join(tmp, "x.csv"))
      self.assertTrue(open(p).read().startswith("zeit_s"))
      p = d.bild_sichern(None, os.path.join(tmp, "x.png"))
      self.assertGreater(os.path.getsize(p), 1000)
      p = d.bild_sichern(None, os.path.join(tmp, "x.pdf"))
      self.assertTrue(open(p, "rb").read(5) == b"%PDF-")
      d.vorlage_speichern("Meine")
      self.assertIn("Meine", AW.vorlagen())
      d.x.setCurrentIndex(0); d.vorlage.setCurrentIndex(d.vorlage.findData("Meine")); d.vorlage_anwenden()
      self.assertEqual(d.x.currentData(), "ladung")
      d.vorlage_loeschen()
      self.assertNotIn("Meine", AW.vorlagen())
      it = d.datei_aufnehmen(AMW)
      self.assertEqual(it.checkState(), QtCore.Qt.Checked)
      d.reiter.setCurrentIndex(1); d.trend_zeigen()
      self.assertTrue(d.trend_text.text())
      d.close()


# --------------------------------------------------------------------------- Meldungen / notifications
class ClientAttrappe(object):
   def __init__(self):
      self.gesendet = []
      self.abos = []

   def senden(self, t, n, retain=False):
      self.gesendet.append((t, n)); return True


class MqttAttrappe(object):
   def __init__(self):
      self.client = ClientAttrappe()
      self.abos = []

   def abo_dazu(self, t, fn, mit_retain=False):
      self.abos.append((t, fn))


class Antwort(object):
   status = 200

   def __enter__(self):
      return self

   def __exit__(self, *a):
      return False


class Netz(object):
   """Ersetzt urlopen – nichts geht ins Netz. / replaces urlopen – nothing goes out."""
   def __init__(self):
      self.aufrufe = []

   def __call__(self, r, timeout=5):
      self.aufrufe.append((r.full_url, r.data))
      return Antwort()


def warte(f, s=5):
   ende = time.time() + s
   while time.time() < ende:
      if f():
         return True
      time.sleep(0.05)
   return f()


BENUTZER = [
   dict(name="admin", rolle="verwalter", rechte=["lesen", "benutzer"], aktiv=True, telefone=["10"],
        meldungen=dict(fertig=False, fehler=False, system=False), filter={}, ruhe=""),
   dict(name="bert", rolle="bediener", rechte=["lesen"], aktiv=True, telefone=["21"],
        meldungen=dict(fertig=True, fehler=True), filter=dict(nur="alle"), ruhe=""),
   dict(name="carla", rolle="bediener", rechte=["lesen"], aktiv=True, telefone=[],
        meldungen=dict(fertig=True, lotse=True), filter=dict(nur="ohne_gast", geraete=["g1"]), ruhe=""),
   dict(name="dora", rolle="betrachter", rechte=["lesen"], aktiv=False, telefone=["30"],
        meldungen=dict(fertig=True), filter={}, ruhe=""),
]


class Meldungen(Basis):
   def test_empfaenger_regeln(self):
      from pyalc7t import meldungen as MZ
      e = dict(MZ.empfaenger(dict(art="fertig", geraet="g1"), BENUTZER))
      self.assertEqual(set(e), {"bert", "carla"})                        # dora inaktiv, admin abgewählt
      self.assertEqual(e["bert"], {"telefon", "handy"}); self.assertEqual(e["carla"], {"handy"})
      e = dict(MZ.empfaenger(dict(art="fertig", geraet="g2"), BENUTZER))
      self.assertEqual(set(e), {"bert"})                                  # carla nur g1
      e = dict(MZ.empfaenger(dict(art="fertig", geraet="g1", gast=True), BENUTZER))
      self.assertEqual(set(e), {"bert"})                                  # carla ohne Gastakkus
      e = dict(MZ.empfaenger(dict(art="fehler"), BENUTZER))
      self.assertEqual(set(e), {"admin", "bert"})                         # Verwalter immer
      e = dict(MZ.empfaenger(dict(art="system"), BENUTZER))
      self.assertEqual(set(e), {"admin"})
      st = dict(benutzer="bert", meldung_an="telefon")
      e = dict(MZ.empfaenger(dict(art="fertig", geraet="g1", starter=st), BENUTZER))
      self.assertEqual(e, {"bert": {"telefon"}})                          # nur der Starter
      e = dict(MZ.empfaenger(dict(art="fertig", starter=dict(benutzer="bert", meldung_an="niemand")), BENUTZER))
      self.assertEqual(e, {})
      e = dict(MZ.empfaenger(dict(art="fertig", starter=dict(benutzer="bert", meldung_an="person", ziel="Carla")),
                             BENUTZER))
      self.assertEqual(e, {"carla": {"handy"}})
      e = dict(MZ.empfaenger(dict(art="fehler", starter=dict(benutzer="carla", meldung_an="handys")), BENUTZER))
      self.assertEqual(set(e), {"carla", "admin"})                        # Fehler: Starter + Verwalter
      self.assertTrue(MZ.ruhe_gilt("22:00-07:00", datetime.datetime(2026, 1, 1, 23, 0)))
      self.assertTrue(MZ.ruhe_gilt("22:00-07:00", datetime.datetime(2026, 1, 1, 6, 59)))
      self.assertFalse(MZ.ruhe_gilt("22:00-07:00", datetime.datetime(2026, 1, 1, 12, 0)))
      self.assertTrue(MZ.ruhe_gilt("12:00-13:00", datetime.datetime(2026, 1, 1, 12, 30)))
      self.assertFalse(MZ.ruhe_gilt("", None))
      self.assertTrue(MZ.ruhe_pruefen("22 Uhr"))
      self.assertEqual(MZ.ruhe_pruefen("22:00-07:00"), "")

   def _zustand(self, code, akku="A80"):
      from pyalc7t import zustand as Z
      k = Z.kanal_aus_werten(1, True, 0, 0, 0, 0, 0, 4, 2.0, 5.0, 1.0, 1.5, akku=akku)
      k["statuscode"] = code; k["laeuft"] = code in (2, 3, 4); k["fertig"] = code == 5; k["fehler"] = code == 6
      return [dict(id="g1", name="ALC", kanaele=[k])]

   def test_zustellung_global_und_benutzer(self):
      from pyalc7t import meldungen as MZ, zustand as Z, konto as K
      kp = os.path.join(os.environ["HOME"], "k080.json")
      if os.path.exists(kp):
         os.remove(kp)
      konto = K.Konto(kp)
      konto.benutzer_anlegen("admin", "geheim-geheim-1", "verwalter")
      konto.benutzer_anlegen("bert", "geheim-geheim-2", "bediener")
      p = konto.profil_setzen("bert", telefone=["21"], filter=dict(nur="alle", geraete=[]), ruhe="")
      self.assertEqual(p["meldungen"]["warnung"], False)                  # neue Vorgabe nur fertig/fehler
      self.assertTrue(p["meldungen"]["fertig"])
      with self.assertRaises(ValueError):
         konto.profil_setzen("bert", ruhe="abends")
      with self.assertRaises(ValueError):
         konto.profil_setzen("bert", filter=dict(nur="quatsch"))
      z = Z.Zustand(); z.setzen(self._zustand(1))
      mq, netz = MqttAttrappe(), Netz()
      cfg = dict(meldungen=dict(MZ.STANDARD, an=True, webhook="http://127.0.0.1:9/hook",
                                agfeo_sensoren=dict(fertig=7), telefon_dauer_s=1),
                 mqtt=dict(praefix="akkuwerkzeug"), agfeo_http=dict(anlage="192.0.2.1"))
      zs = MZ.Zustellung(z, cfg, mq, konto, oeffnen=netz)
      vorher = MZ.eingang(None)["letzte"]
      zs.starten()
      try:
         z.starter_setzen("g1", 1, "bert", "profil")
         z.setzen(self._zustand(2))
         z.setzen(self._zustand(5))
         t = [x for x, _ in mq.client.gesendet]
         self.assertIn("akkuwerkzeug/meldungen/fertig", t)
         j = json.loads(dict(mq.client.gesendet)["akkuwerkzeug/meldungen/fertig"])
         self.assertIn("fertig", j["text"]); self.assertEqual(j["akku"], "A80")
         self.assertIn(("akkuwerkzeug/meldungen/telefon/21/fertig", "1"), mq.client.gesendet)
         self.assertTrue(warte(lambda: ("akkuwerkzeug/meldungen/telefon/21/fertig", "0") in mq.client.gesendet, 4))
         self.assertTrue(warte(lambda: any("hook" in u for u, _ in netz.aufrufe)))
         self.assertTrue(warte(lambda: any("httpsensor.7" in u and "value=1" in u for u, _ in netz.aufrufe)))
         self.assertTrue(warte(lambda: any("httpsensor.7" in u and "value=0" in u for u, _ in netz.aufrufe), 4))
         e = MZ.eingang("bert", vorher)
         self.assertEqual(len(e["meldungen"]), 1)
         self.assertEqual(MZ.eingang("admin", vorher)["meldungen"], [])           # fertig mit Starter nur an bert
         self.assertEqual(MZ.eingang("bert", seit=e["letzte"])["meldungen"], [])
         # Fehler ohne Starter: Verwalter immer / error without starter: admins always
         z.setzen(self._zustand(2)); z.setzen(self._zustand(6))
         self.assertTrue(any(x["art"] == "fehler" for x in MZ.eingang("admin")["meldungen"]))
         # von außen (Lotse/Fühler) / from outside
         MZ.melden("warnung", "Testwarnung")
         self.assertIn("akkuwerkzeug/meldungen/warnung", [x for x, _ in mq.client.gesendet])
         from pyalc7t import lotse
         lotse.melden("Bitte umstecken", "A80")
         self.assertIn("akkuwerkzeug/meldungen/lotse", [x for x, _ in mq.client.gesendet])
         # Handy-Einstellungen / phone settings
         g = MZ.geraet_setzen("bert", "pixel-1", "Pixel", dict(fertig=False))
         self.assertFalse(g["arten"]["fertig"])
         self.assertEqual([x for x in MZ.eingang("bert", 0, "pixel-1")["meldungen"] if x["art"] == "fertig"], [])
         self.assertEqual(len(MZ.geraete("bert")), 1)
         with self.assertRaises(ValueError):
            MZ.geraet_setzen("bert", "pixel-1", ruhe="nachts")
         self.assertTrue(MZ.geraet_entfernen("bert", "pixel-1"))
      finally:
         zs.stoppen()
      self.assertNotIn(zs, MZ._AKTIV)
      n = len(mq.client.gesendet)
      MZ.melden("warnung", "nach dem Stoppen")
      self.assertEqual(len(mq.client.gesendet), n)

   def test_ruhezeit_und_alter_starter(self):
      from pyalc7t import meldungen as MZ, zustand as Z
      class KontoAttrappe(object):
         def benutzer_liste(self):
            return [dict(BENUTZER[1], ruhe="00:00-23:59")]
      z = Z.Zustand(); z.setzen(self._zustand(1))
      mq = MqttAttrappe()
      zs = MZ.Zustellung(z, dict(meldungen=dict(MZ.STANDARD, an=True), mqtt={}, agfeo_http={}), mq, KontoAttrappe())
      zs.starten()
      try:
         z.setzen(self._zustand(2)); z.setzen(self._zustand(5))
         self.assertFalse([t for t, _ in mq.client.gesendet if "/telefon/" in t])      # Ruhezeit: kein Telefon
         self.assertTrue(MZ.eingang("bert")["meldungen"][-1]["still"])
         # alter Starter (vor 1 h gesetzt) gilt nicht für einen neuen Lauf / old starter ignored
         z.starter_setzen("g1", 1, "niemand-da", "niemand")
         z.starter[("g1", 1)]["zeit"] = (datetime.datetime.now() - datetime.timedelta(hours=1)).isoformat()
         z.setzen(self._zustand(1)); z.setzen(self._zustand(2))
         self.assertIsNone(zs.vorgang.get(("g1", 1)))
      finally:
         zs.stoppen()

   def test_pruefen_und_verwaltung(self):
      from pyalc7t import meldungen as MZ, schnittstellen as S, zustand as Z
      c = S.laden()
      self.assertFalse(c["meldungen"]["an"]); self.assertFalse(c["fuehler"]["an"])     # ab Werk aus
      c["meldungen"].update(an=True, webhook="ftp://x", telefon_weg="fax")
      self.assertEqual(len(MZ.pruefen(c)), 2)
      c["meldungen"].update(webhook="", telefon_weg="mqtt")
      c["einwilligung"] = "2026-12-26"
      v = S.Verwaltung(Z.Zustand(), c)
      m = v.starten()
      try:
         self.assertIsNotNone(v.zustellung, m)
         self.assertIn(v.zustellung, MZ._AKTIV)
      finally:
         v.stoppen()
      self.assertNotIn(v.zustellung, MZ._AKTIV)
      c["einwilligung"] = ""
      v = S.Verwaltung(Z.Zustand(), c); v.starten()
      self.assertIsNone(v.zustellung)                                       # ohne Einwilligung nichts
      v.stoppen()
      # Speichern/Laden der neuen Abschnitte / save/load
      p = os.path.join(os.environ["HOME"], "s080.toml")
      c["meldungen"]["nebenstellen_sensoren"] = {"21": 11}
      c["fuehler"]["zuordnung"] = {"ds18b20:28-1": "g1/k2"}
      S.speichern(c, p)
      d = S.laden(p)
      self.assertEqual(d["meldungen"]["nebenstellen_sensoren"], {"21": 11})
      self.assertEqual(d["fuehler"]["zuordnung"], {"ds18b20:28-1": "g1/k2"})


# --------------------------------------------------------------------------- Fühler / sensors
class Fuehler(Basis):
   def test_quellen_und_grenze(self):
      from pyalc7t import fuehler as F, meldungen as MZ, zustand as Z
      w1 = tempfile.mkdtemp(dir=os.environ["HOME"])
      for sid, inhalt in (("28-000001", "72 01 4b 46 7f ff 0e 10 57 : crc=57 YES\n72 01 4b 46 7f ff 0e 10 57 t=23125\n"),
                          ("28-000002", "aa : crc=00 NO\naa t=99999\n"),
                          ("28-000003", "x : crc=1 YES\nx t=85000\n")):
         os.makedirs(os.path.join(w1, sid))
         open(os.path.join(w1, sid, "w1_slave"), "w").write(inhalt)
      os.makedirs(os.path.join(w1, "28-000004")); open(os.path.join(w1, "28-000004", "temperature"), "w").write("47500\n")
      os.makedirs(os.path.join(w1, "10-000005"))                            # andere Familie / other family
      self.assertEqual(F.ds18b20_lesen(w1), {"ds18b20:28-000001": 23.125, "ds18b20:28-000004": 47.5})
      self.assertAlmostEqual(F.temper_deuten(bytes((0x80, 0x02, 0x17, 0x40, 0, 0, 0, 0))), 23.25)
      self.assertAlmostEqual(F.temper_deuten(bytes((0x80, 0x02, 0xFF, 0x00))), -1.0)
      self.assertIsNone(F.temper_deuten(b"\x00"))
      self.assertEqual(F.mqtt_deuten(b"21,5"), 21.5)
      self.assertEqual(F.mqtt_deuten(b'{"temperature": 19.25, "humidity": 40}'), 19.25)
      self.assertIsNone(F.mqtt_deuten(b"warm"))
      alt = F.W1_PFAD
      F.W1_PFAD = w1
      z = Z.Zustand(); mq = MqttAttrappe()
      zs = MZ.Zustellung(z, dict(meldungen=dict(MZ.STANDARD, an=True), mqtt={}, agfeo_http={}), mq, None)
      zs.starten()
      a = F.Abfrage(dict(an=True, ds18b20=True, temper=False, mqtt_topic="haus/temp", grenze_c=45.0,
                         zuordnung={"ds18b20:28-000004": "g1/k2"}), mq)
      try:
         a.einmal()
         self.assertEqual(F.fuer_kanal("g1", 2), 47.5)
         self.assertIsNone(F.fuer_kanal("g1", 1))
         warn = [n for t, n in mq.client.gesendet if t.endswith("/meldungen/warnung")]
         self.assertEqual(len(warn), 1, mq.client.gesendet)
         self.assertIn("g1/k2", json.loads(warn[0])["text"])
         a.einmal()                                                          # bleibt drüber: keine zweite Meldung
         self.assertEqual(len([t for t, _ in mq.client.gesendet if t.endswith("/warnung")]), 1)
         a.wert("ds18b20:28-000004", 42.0, "DS18B20")                       # unter Grenze − 2 K
         a.wert("ds18b20:28-000004", 46.0, "DS18B20")
         self.assertEqual(len([t for t, _ in mq.client.gesendet if t.endswith("/warnung")]), 2)
         a.starten()
         self.assertEqual(mq.abos[0][0], "haus/temp")
         mq.abos[0][1](b'{"temp": 30.5}')
         self.assertTrue(any(x["id"] == "mqtt:haus/temp" and x["temperatur_c"] == 30.5 for x in F.liste()))
         self.assertTrue(F.api_liste()["an"])
      finally:
         a.stoppen(); zs.stoppen(); F.W1_PFAD = alt
      self.assertFalse(F.api_liste()["an"])


# --------------------------------------------------------------------------- Datenmonitor / data monitor
class Datenmonitor(Basis):
   def test_positivliste(self):
      from pyalc7t import datenmonitor as DM, alcrs232
      self.assertTrue(DM.erlaubt("read_Mess"))
      for n in ("write_Progr", "write_KanAktivieren", "firmware_update", "kalibrierung_reset", "_senden", "read_x",
                "senden_roh", ""):
         self.assertFalse(DM.erlaubt(n), n)

      class T(object):
         aufrufe = []
         def read_ident(self): return "ALC 7000"
         def read_Mess(self, k): self.aufrufe.append(k); return (5.0, 1.0, 0.1)
         def write_Progr(self, k, p): raise AssertionError("darf nie gerufen werden")
         def senden(self, b): raise AssertionError("darf nie gerufen werden")
      t = T()
      self.assertEqual([n for n, _t, _k in DM.befehle(t)], ["read_ident", "read_Mess"])
      ok, txt = DM.ausfuehren(t, "read_Mess", 2)
      self.assertTrue(ok); self.assertIn("K2", txt); self.assertEqual(t.aufrufe, [2])
      self.assertFalse(DM.ausfuehren(t, "write_Progr", 1)[0])
      self.assertFalse(DM.ausfuehren(t, "senden", 1)[0])
      self.assertFalse(DM.ausfuehren(t, "read_KanStatus", 1)[0])            # hat der Treiber nicht
      # MC3000: der Treiber selbst hat keine Lesefunktion, die 0x88/0x66 sendet / no read function sends 0x88/0x66
      from pyalc7t import treiber_skyrc
      self.assertIn(("usb", 0x88), treiber_skyrc.GESPERRT); self.assertIn(("ble", 0x66), treiber_skyrc.GESPERRT)
      m = DM.Mitschnitt(groesse=3)
      m.starten()
      try:
         for k in range(5):
            alcrs232._rohlog("12:00:0%d K1 m par=0 -> ok  [tx 02 | rx 03] 0.01s" % k)
         m.angehalten = True
         alcrs232._rohlog("verworfen")
         m.angehalten = False
      finally:
         m.stoppen()
      alcrs232._rohlog("nach dem Stoppen")
      self.assertEqual(m.zaehler, 5)
      self.assertEqual(len(m.text().splitlines()), 3)
      self.assertIn("12:00:04", m.text()); self.assertEqual(m.text("12:00:03").count("\n"), 0)

   def test_dialog_mit_emulator_ohne_verbindung(self):
      from pyalc7t import datenmonitor_dialog as DD

      class G(object):
         nr = 1; name = "Testgerät"; commthread = None
         class info: kanaele = 4
         class commobject(object):
            @staticmethod
            def read_ident(): return "x"
            @staticmethod
            def read_Mess(k): return (1, 2, 3)

      class Alc(object):
         geraete = [G()]
         ui = None
      d = DD.DatenmonitorDialog(Alc())
      self.assertEqual(d.befehl.count(), 2)
      self.assertFalse(d.senden_knopf.isEnabled())                          # nicht verbunden
      self.assertFalse(d.senden())
      d.mit.eintrag("Zeile eins"); self.app.processEvents()
      self.assertIn("Zeile eins", d.text.toPlainText())
      p = d.sichern(os.path.join(os.environ["HOME"], "dm.txt"))
      self.assertIn("Zeile eins", open(p).read())
      d.done(0)
      from pyalc7t import alcrs232
      self.assertNotIn(d.mit._neu, alcrs232.MITHOERER)


# --------------------------------------------------------------------------- Schnittstellen-Dialog, API, Webseite
class Oberflaeche(Basis):
   def test_schnittstellendialog_tabs(self):
      from pyalc7t import schnittstellendialog as SD

      class Schn(object):
         def text(self): return "aus"
      class Alc(object):
         schnittstellen = Schn(); geraete = []; kanaele = {}
      d = SD.SchnittstellenDialog(Alc())
      tabs = d.findChild(__import__("PySide6.QtWidgets", fromlist=["QTabWidget"]).QTabWidget)
      namen = [tabs.tabText(i) for i in range(tabs.count())]
      self.assertIn("Meldungen", namen); self.assertIn("Temperaturfühler", namen)
      d.mz_an.setChecked(True); d.mz_nst.setText("21=11, 22 = 12, kaputt, 23=x")
      d.fu_zu.setText("ds18b20:28-1=g1/k2")
      c = d._sammeln()
      self.assertTrue(c["meldungen"]["an"])
      self.assertEqual(c["meldungen"]["nebenstellen_sensoren"], {"21": 11, "22": 12})
      self.assertEqual(c["fuehler"]["zuordnung"], {"ds18b20:28-1": "g1/k2"})
      d.close()

   def test_api_und_seite(self):
      from pyalc7t import zustand as Z, httpdienst as H, meldungen as MZ, auswertung as AW
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False))
      srv.starten()
      basis = "http://127.0.0.1:%d" % srv.port()

      def hole(pfad, daten=None):
         r = urllib.request.Request(basis + pfad, data=json.dumps(daten).encode() if daten is not None else None,
                                    method="POST" if daten is not None else "GET")
         r.add_header("Authorization", "Bearer " + TOKEN); r.add_header("Content-Type", "application/json")
         try:
            with urllib.request.urlopen(r, timeout=5) as a:
               return a.status, a.read()
         except urllib.error.HTTPError as e:
            return e.code, e.read()
      try:
         c, html = hole("/auswertung")
         self.assertEqual(c, 200)
         for t in ("Läufe zeigen".encode(), "Kapazitätsverlauf und Trend".encode(), b"auswertung/csv", b"<svg"):
            self.assertIn(t, html)
         self.assertNotIn(TOKEN.encode(), html)
         c, d = hole("/api/v1/auswertung/laeufe?akku=A80")
         d = json.loads(d)
         self.assertEqual((c, len(d["laeufe"])), (200, 6))
         vid = d["laeufe"][0]["vorgang"]
         c, d = hole("/api/v1/auswertung/lauf?vorgang=%d&x=ladung&y=u&u_max=5" % vid)
         d = json.loads(d)
         self.assertEqual(c, 200)
         self.assertTrue(d["statistik"]["verletzungen"])
         self.assertLessEqual(len(d["reihe"]), 1200)
         c, roh = hole("/api/v1/auswertung/csv?vorgang=%d" % vid)
         self.assertEqual(c, 200); self.assertTrue(roh.startswith(b"zeit_s;"))
         c, d = hole("/api/v1/auswertung/zweipunkt?vorgang=%d&x1=0&x2=30" % vid)
         self.assertAlmostEqual(json.loads(d)["messung"]["dt_s"], 1800, delta=2)
         c, d = hole("/api/v1/auswertung/trend?akku=A80")
         self.assertEqual(c, 200, d)
         self.assertIn("kapazitaeten", json.loads(d))
         self.assertEqual(hole("/api/v1/auswertung/lauf?vorgang=999999")[0], 404)
         self.assertEqual(hole("/api/v1/auswertung/lauf", {})[0], 405)
         MZ.eingang_schreiben(dict(art="fertig", text="API-Test"), [])
         c, d = hole("/api/v1/meldungen?seit=0")
         d = json.loads(d)
         self.assertEqual(c, 200); self.assertIn("API-Test", [x["text"] for x in d["meldungen"]])
         self.assertEqual(json.loads(hole("/api/v1/meldungen?seit=%d" % d["letzte"])[1])["meldungen"], [])
         c, d = hole("/api/v1/fuehler")
         self.assertEqual(c, 200); self.assertIn("fuehler", json.loads(d))
         c, d = hole("/api/v1/info")
         self.assertIn("auswertung/…", json.loads(d)["endpunkte"])
         c, d = hole("/api/v1/ich/geraete")
         self.assertIn(c, (403, 404))                                        # Token ist kein Benutzer
      finally:
         srv.stoppen()

   def test_konto_seite(self):
      from pyalc7t import webseiten
      # Mac-App 0.9.3.1: Texte setzt ausliefern() aus dem Katalog / texts are filled by ausliefern() from the catalogue
      seite = webseiten.ausliefern(webseiten.KONTO, "de").decode("utf-8")
      for t in ("p_ruhe", "p_nur", "ich/geraete", "ich/geraet_entfernen", "Meine Handys"):
         self.assertIn(t, seite)


if __name__ == "__main__":
   unittest.main()
