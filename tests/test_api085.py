# -*- coding: utf-8 -*-
# Mac-App 0.8.5: Schnittstelle für die Android-App – Akkuliste, Long-Poll der Meldungen, Scan von Gastnummern,
# englische Texte, Lotse-Hinweis „einstellen“, Benutzeranmeldung im Desktop-Programm.
# Eigenes HOME, offscreen, keine echte Schnittstelle, nur 127.0.0.1.
# 0.8.5: interface for the Android app – battery list, long poll, guest-number scan, English texts, pilot hint
# "einstellen", user sign-in in the desktop program. Own HOME, offscreen, no real port, loopback only.
import json, os, sys, threading, time, types, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-085-abcdef"


def akku_anlegen(nr, typ, zellen, cnenn, name, gast=0, besitzer=""):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform,hersteller) "
                "VALUES(?,?,?,?,?,?,?,?)", (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "AA", "Panasonic"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum, gast, besitzer, bezeichnung) "
                "VALUES(?,?,date('now'),?,?,?)", (nr, vid, gast, besitzer, "Test " + nr))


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
      akku_anlegen("12", AKKU_TYP_NIMH, 1, 2.0, "Eneloop AA 2000")
      akku_anlegen("A0123", AKKU_TYP_NIMH, 4, 2.5, "Pack 4,8 V")
      akku_anlegen("L7", AKKU_TYP_LIION if "AKKU_TYP_LIION" in globals() else AKKU_TYP_NIMH, 2, 3.0, "Li 2S")
      akku_anlegen("G-001", AKKU_TYP_NIMH, 1, 2.0, "Gast: Eneloop", gast=1, besitzer="Tobi")

   def server(self, einrichtung=None, steuern=False):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=steuern, webseite=True, drucken=False), einrichtung)
      srv.starten()
      self.addCleanup(srv.stoppen)
      return srv, z

   def hole(self, srv, pfad, daten=None, schl=TOKEN, kopf=None, frist=10):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                                 method="POST" if body is not None else "GET")
      if schl:
         r.add_header("Authorization", "Bearer " + schl)
      for k, v in (kopf or {}).items():
         r.add_header(k, v)
      try:
         with urllib.request.urlopen(r, timeout=frist) as a:
            return a.status, json.loads(a.read())
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")


class Akkuliste(Basis):
   def test_liste_filter_rechte(self):
      srv, _ = self.server()
      self.assertEqual(self.hole(srv, "/api/v1/akkus", schl="falsch-falsch-falsch")[0], 401)
      c, d = self.hole(srv, "/api/v1/akkus")
      self.assertEqual(c, 200, d)
      nrn = [a["nummer"] for a in d["akkus"]]
      self.assertIn("12", nrn); self.assertIn("A0123", nrn)
      self.assertNotIn("G-001", nrn)                                   # Gäste nur auf Wunsch / guests on request
      self.assertLess(nrn.index("12"), nrn.index("A0123"))             # Zahlen zuerst / numbers first
      a = next(x for x in d["akkus"] if x["nummer"] == "A0123")
      self.assertEqual((a["zellen"], a["cnenn_ah"], a["vorlage"], a["gast"]), (4, 2.5, "Pack 4,8 V", False))
      self.assertIn("gesundheit", a); self.assertIn("letzte_nutzung", a)
      self.assertEqual(d["gesamt"], len(d["akkus"]))
      nrn = [a["nummer"] for a in self.hole(srv, "/api/v1/akkus?gast=1")[1]["akkus"]]
      self.assertIn("G-001", nrn); self.assertIn("12", nrn)
      d = self.hole(srv, "/api/v1/akkus?gast=nur")[1]
      self.assertEqual([a["nummer"] for a in d["akkus"]], ["G-001"])
      self.assertEqual(d["akkus"][0]["besitzer"], "Tobi")
      d = self.hole(srv, "/api/v1/akkus?suche=pack%204")[1]
      self.assertEqual([a["nummer"] for a in d["akkus"]], ["A0123"])
      d = self.hole(srv, "/api/v1/akkus?suche=tobi&gast=1")[1]
      self.assertEqual([a["nummer"] for a in d["akkus"]], ["G-001"])
      d = self.hole(srv, "/api/v1/akkus?typ=%d&grenze=1&gesundheit=0" % AKKU_TYP_NIMH)[1]
      self.assertEqual(len(d["akkus"]), 1); self.assertGreaterEqual(d["gesamt"], 2)
      self.assertNotIn("gesundheit", d["akkus"][0])
      self.assertEqual(self.hole(srv, "/api/v1/akkus?grenze=x")[0], 400)

   def test_rechte_mit_benutzern(self):
      import tempfile
      from pyalc7t import konto as K
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      k.benutzer_anlegen("gast", "gast-gast-gast", "betrachter")
      srv, _ = self.server(K.AppAnmeldung(k))
      c, d = self.hole(srv, "/api/v1/anmelden", dict(benutzer="gast", passwort="gast-gast-gast"), schl=None)
      self.assertEqual(c, 200, d)
      self.assertEqual(self.hole(srv, "/api/v1/akkus", schl=d["schluessel"])[0], 200)   # Betrachter darf lesen


class Scan(Basis):
   def test_gast_und_etikett(self):
      from pyalc7t import scan
      for t in ("G-001", "AW:G001", "AW:G-001", "g001", "G1", "AW:g-1"):
         r = scan.aufloesen(t)
         self.assertEqual((r["art"], r["nummer"]), ("akku", "G-001"), t)
      for t in ("AW:12", "12", "012", "AW: 12"):
         self.assertEqual(scan.aufloesen(t)["nummer"], "12", t)
      self.assertEqual(scan.aufloesen("AW:G002")["art"], "neu")

   def test_exakte_schreibweise_geht_vor(self):
      akku_anlegen("G1", AKKU_TYP_NIMH, 1, 2.0, "Eigener G1")
      try:
         from pyalc7t import scan
         self.assertEqual(scan.aufloesen("AW:G1")["nummer"], "G1")
         self.assertEqual(scan.aufloesen("AW:G001")["nummer"], "G-001")
      finally:
         from pyalc7t import akkudb
         with akkudb.db() as c:
            c.execute("DELETE FROM akkus WHERE nummer='G1'")


class LongPoll(Basis):
   def test_warten_und_wecken(self):
      from pyalc7t import meldungen as MZ
      srv, _ = self.server()
      letzte = self.hole(srv, "/api/v1/meldungen?seit=0")[1]["letzte"]
      t0 = time.monotonic()
      c, d = self.hole(srv, "/api/v1/meldungen?seit=%d&warten=1" % letzte)
      self.assertEqual((c, d["meldungen"]), (200, []))
      self.assertGreater(time.monotonic() - t0, 0.8)
      threading.Timer(0.5, lambda: MZ.eingang_schreiben(dict(art="fertig", text="Lang gewartet"), [])).start()
      t0 = time.monotonic()
      c, d = self.hole(srv, "/api/v1/meldungen?seit=%d&warten=20" % letzte, frist=30)
      self.assertEqual(c, 200)
      self.assertEqual([m["text"] for m in d["meldungen"]], ["Lang gewartet"])
      self.assertLess(time.monotonic() - t0, 5)

   def test_grenze_und_beenden(self):
      from pyalc7t import meldungen as MZ
      self.assertEqual(MZ.WARTEN_MAX_S, 55)
      srv, _ = self.server()
      letzte = self.hole(srv, "/api/v1/meldungen")[1]["letzte"]
      erg = {}

      def lauf():
         erg["t"] = time.monotonic()
         try:
            erg["c"] = self.hole(srv, "/api/v1/meldungen?seit=%d&warten=999" % letzte, frist=70)[0]
         except Exception as e:
            erg["c"] = repr(e)
         erg["dauer"] = time.monotonic() - erg["t"]
      t = threading.Thread(target=lauf); t.start()
      time.sleep(1.0)
      self.assertTrue(t.is_alive())                                   # wartet noch / still waiting
      srv.stoppen()
      t.join(10)
      self.assertFalse(t.is_alive())
      self.assertLess(erg["dauer"], 8)                                # beim Beenden sofort zurück / returns on stop
      # Grenze: 999 → 55 (direkt geprüft, ohne 55 s zu warten) / limit checked directly
      ende = threading.Event(); ende.set()
      t0 = time.monotonic()
      MZ.eingang_warten(None, 10 ** 9, "", 999, ende)
      self.assertLess(time.monotonic() - t0, 2)


class Englisch(Basis):
   def test_fehler_status_meldungen(self):
      from pyalc7t import meldungen as MZ, api_texte as AT
      srv, _ = self.server()
      c, d = self.hole(srv, "/api/v1/status?lang=en", schl="falsch-falsch-falsch")
      self.assertEqual((c, d["fehler"]), (401, "Token missing or wrong"))
      c, d = self.hole(srv, "/api/v1/status", schl="falsch-falsch-falsch")
      self.assertEqual(d["fehler"], "Token fehlt oder falsch")
      c, d = self.hole(srv, "/api/v1/status", schl="falsch-falsch-falsch", kopf={"Accept-Language": "en-GB,en;q=0.9"})
      self.assertEqual(d["fehler"], "Token missing or wrong")
      c, d = self.hole(srv, "/api/v1/status", schl="falsch-falsch-falsch",
                       kopf={"Accept-Language": "de-DE,de;q=0.9,en;q=0.5"})
      self.assertEqual(d["fehler"], "Token fehlt oder falsch")
      n = MZ.eingang_schreiben(dict(art="fertig", text="ALC 7000 K1: fertig – Akku 12, 1900 mAh"), [])
      d = self.hole(srv, "/api/v1/meldungen?seit=%d&lang=en" % (n - 1))[1]
      self.assertEqual(d["meldungen"][0]["text"], "ALC 7000 K1: finished – battery 12, 1900 mAh")
      self.assertEqual(d["meldungen"][0]["art_text"], "Process finished")
      self.assertEqual(d["arten"]["fehler"], "Process failed / error")
      n = MZ.eingang_schreiben(dict(art="fehler", text="X: fehlgeschlagen", text_en="X: failed (stored)"), [])
      d = self.hole(srv, "/api/v1/meldungen?seit=%d&lang=en" % (n - 1))[1]
      self.assertEqual(d["meldungen"][0]["text"], "X: failed (stored)")
      d = self.hole(srv, "/api/v1/meldungen?seit=%d" % (n - 1))[1]
      self.assertEqual(d["meldungen"][0]["text"], "X: fehlgeschlagen")
      d = self.hole(srv, "/api/v1/lotse/einstellungen?lang=en")[1]
      self.assertEqual((d["name"], d["zwecke"]["voll"]), ("Charging pilot", "Charge full"))
      d = self.hole(srv, "/api/v1/lotse/einstellungen")[1]
      self.assertEqual((d["name"], d["zwecke"]["voll"], d["zwecke_en"]["voll"]),
                       ("Ladelotse", "Voll machen", "Charge full"))
      d = self.hole(srv, "/api/v1/scan?text=AW:99&lang=en")[1]
      self.assertEqual(d["meldung"], "Battery 99 is not registered")
      d = self.hole(srv, "/api/v1/info?lang=en")[1]
      self.assertEqual((d["meldungen_warten_max_s"], d["sprachen"]), (55, ["de", "en"]))
      self.assertEqual(AT.en("Ladelotse: Akku 12 – Schritt mit Fehler beendet, keine Folgeschritte."),
                       "Charging pilot: battery 12 – step ended with an error, no further steps.")
      self.assertEqual(AT.en("Irgendein neuer Text"), "Irgendein neuer Text")

   def test_statustext(self):
      from pyalc7t import zustand as Z
      srv, z = self.server()
      z.setzen([dict(id="g1", nr=1, name="Emu", modell="ALC 7000", verbunden=True, schreiben_freigegeben=False,
                     kanaele=[dict(id="k1", nr=1, statuscode=2, status=Z.STATUSCODES[2], programm="Laden")])], {})
      d = self.hole(srv, "/api/v1/status")[1]
      k = d["geraete"][0]["kanaele"][0]
      self.assertEqual((k["status"], k["status_en"]), (Z.STATUSCODES[2], "charging"))
      k = self.hole(srv, "/api/v1/status?lang=en")[1]["geraete"][0]["kanaele"][0]
      self.assertEqual((k["status"], k["programm"]), ("charging", "Charge"))


class LotseEinstellen(Basis):
   def test_liste_und_text(self):
      from pyalc7t import lotse as L
      from pyalc7t.akkudb import akku
      w = types.SimpleNamespace(AKTyp=AKKU_TYP_NIMH, AnzZellen=1, Progr=PROG_LADEN, CNenn=2.0, ILad=0.5, IEntl=0.2)
      a = akku("A0123")                                   # 4 Zellen, 2,5 Ah / 4 cells
      li = L.einstellen_liste(w, a, PROG_ENTLADEN_LADEN, 1.0, 0.1)
      felder = [x["feld"] for x in li]
      self.assertEqual(felder, ["zellen", "programm", "cnenn", "ientl"])
      self.assertTrue(L.dienst_start_pruefen(w, a, PROG_ENTLADEN_LADEN, 1.0, 0.1).startswith(
         "Bitte am Gerät bzw. im Programm einstellen: Zellen 4, Programm "))
      self.assertIn("Cells 4", L.einstellen_text(li, True))
      w2 = types.SimpleNamespace(AKTyp=AKKU_TYP_NIMH, AnzZellen=4, Progr=PROG_LADEN, CNenn=2.5, ILad=0.5, IEntl=0.2)
      self.assertEqual(L.einstellen_liste(w2, a, PROG_LADEN, 1.0, 0.5), [])
      self.assertEqual(L.dienst_start_pruefen(w2, a, PROG_LADEN, 1.0, 0.5), "")

   def test_dienstquelle_und_vorschlag(self):
      from pyalc7t import lotse_quelle as LQ
      w = types.SimpleNamespace(AKTyp=AKKU_TYP_NIMH, AnzZellen=1, Progr=PROG_LADEN, CNenn=2.0, ILad=0.5, IEntl=0.2)
      dienst = types.SimpleNamespace(faeden=[types.SimpleNamespace(gid="g1", kanaele={1: w})])
      q = LQ.DienstQuelle(dienst)
      self.assertFalse(q.programmiert)
      self.assertEqual([x["feld"] for x in q.einstellen("A0123", "g1", 1, PROG_LADEN, 1.0, 0.5)], ["zellen", "cnenn"])
      self.assertIsNone(q.einstellen("A0123", "g9", 1, PROG_LADEN, 1.0, 0.5))
      self.assertTrue(LQ.AppQuelle.programmiert)

      vorschlag = dict(gid="g1", kanal=1, titel="Emu K1", programm=PROG_LADEN, programm_name="Laden", ilad=1.0,
                       ientl=0.5, belegt=False)

      class Quelle(object):
         programmiert = False

         def bewerten(self, a, zweck):
            return dict(zweck=zweck, zweck_name="Voll machen", vorschlag=dict(vorschlag), belegt_besser=None,
                        alternativen=[], ungeeignet=[], alle=[dict(vorschlag)])

         def einstellen(self, *a):
            return q.einstellen(*a)
      srv, z = self.server()
      z.lotse = Quelle()
      c, d = self.hole(srv, "/api/v1/lotse/vorschlag?akku=A0123&zweck=voll")
      self.assertEqual(c, 200, d)
      self.assertFalse(d["programmiert"])
      self.assertEqual([x["feld"] for x in d["einstellen"]], ["zellen", "cnenn"])
      self.assertEqual(d["vorschlag"]["einstellen"], d["einstellen"])
      self.assertTrue(d["einstellen_hinweis"].startswith("Bitte am Gerät"))
      d = self.hole(srv, "/api/v1/lotse/vorschlag?akku=A0123&zweck=voll&lang=en")[1]
      self.assertEqual(d["einstellen_hinweis"], "Please set on the device or in the program: Cells 4, "
                                                "Nominal capacity 2.500 Ah.")
      self.assertEqual(d["zweck_name"], "Charge full")
      # Gastnummer in Etikettenschreibweise / guest number in label spelling
      self.assertEqual(self.hole(srv, "/api/v1/lotse/vorschlag?akku=AW:G001&zweck=voll")[1]["akku"], "G-001")


class DesktopAnmeldung(Basis):
   def test_verwaltung_mit_konto(self):
      from pyalc7t import schnittstellen as S, konto as K, zustand as Z
      p = K.app_konto_pfad()
      if os.path.exists(p):
         os.remove(p)
      cfg = S.laden(os.path.join(os.environ["HOME"], "gibtsnicht.toml"))
      self.assertFalse(cfg["http"]["benutzer"])                       # ab Werk aus / off by default
      cfg["einwilligung"] = "2026-12-26"
      cfg["http"].update(an=True, port=0, token=TOKEN, benutzer=True)
      z = Z.Zustand(); z.setzen([], {})
      v = S.Verwaltung(z, cfg)
      m = v.starten()
      self.addCleanup(v.stoppen)
      self.assertTrue(any("noch kein Benutzer" in x for x in m), m)   # ohne Benutzer nur Token / token only
      self.assertIsNone(v.http.einrichtung)
      v.stoppen()
      k = K.Konto(p)
      k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter"); k.einrichtung_abschliessen()
      m = v.starten()
      self.assertTrue(any("Benutzeranmeldung an" in x for x in m), m)
      srv = v.http
      self.assertTrue(getattr(srv.einrichtung, "nur_anmeldung", False))
      c, d = self.hole(srv, "/api/v1/anmelden", dict(benutzer="mathias", passwort="geheim-geheim", dauerhaft=True,
                                                     name="Android Test"), schl=None)
      self.assertEqual(c, 200, d)
      s = d["schluessel"]
      self.assertEqual(self.hole(srv, "/api/v1/ich", schl=s)[1]["name"], "mathias")
      c, d = self.hole(srv, "/api/v1/ich/geraet", dict(id="handy-1", name="Pixel", arten={"fertig": True}), schl=s)
      self.assertEqual(c, 200, d)
      self.assertEqual(self.hole(srv, "/api/v1/status", schl=s)[0], 200)
      self.assertEqual(self.hole(srv, "/api/v1/status")[0], 200)            # Token gilt weiter / token still works
      self.assertEqual(self.hole(srv, "/api/v1/einrichtung/konfig", schl=s)[0], 404)   # keine Browser-Einrichtung
      self.assertEqual(self.hole(srv, "/api/v1/einrichtung/passwort", dict(passwort="x" * 12), schl=None)[0], 403)
      self.assertTrue(self.hole(srv, "/api/v1/einrichtung/stand", schl=None)[1]["passwort_gesetzt"])
      self.assertTrue(self.hole(srv, "/api/v1/info")[1]["benutzer"])
      self.assertIs(v.konto_obj, srv.einrichtung.konto)               # ein Objekt für alle / one shared object
      c, d = self.hole(srv, "/api/v1/benutzer/anlegen", dict(name="tobi", passwort="tobi-tobi-tobi",
                                                             rolle="betrachter"), schl=s)
      self.assertEqual(c, 200, d)
      self.assertIn("tobi", [b["name"] for b in K.Konto(p).benutzer_liste()])          # gespeichert / saved
      self.assertEqual(self.hole(srv, "/api/v1/abmelden", {}, schl=s)[0], 200)
      self.assertEqual(self.hole(srv, "/api/v1/status", schl=s)[0], 401)
      v.stoppen()
      cfg["http"]["benutzer"] = False                                  # wieder aus: nur Token / off again
      v.starten()
      self.assertIsNone(v.http.einrichtung)
      # Mac-App 0.9.3: klare Ablehnung (403, Kennung) statt „Token falsch“ (401) / clear refusal instead of 401
      self.assertEqual(self.hole(v.http, "/api/v1/anmelden", dict(benutzer="mathias", passwort="geheim-geheim"),
                                 schl=None)[0], 403)

   def test_dialog_offscreen(self):
      from pyalc7t import schnittstellendialog as SD
      d = SD.BenutzerDialog(None)
      self.assertIsNone(d.live)
      d.laden()
      d.close()


if __name__ == "__main__":
   unittest.main()
