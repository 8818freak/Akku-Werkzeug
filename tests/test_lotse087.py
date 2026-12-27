# -*- coding: utf-8 -*-
# Mac-App 0.8.7: Mängel aus Mathias' Handytest – keine doppelten Lotse-Pläne (409, Aufräumen), Planzustand als klare
# Wartebedingung, Gerätename · Kanal statt „g1 K1“, „frei“ nur bei verbundenem Gerät. Ohne Fenster, ohne Geräte,
# HTTP nur 127.0.0.1 mit freiem Port.
# 0.8.7: defects from Mathias' phone test – no duplicate pilot plans (409, clean-up), plan state as a clear waiting
# condition, device name · channel instead of "g1 K1", "free" only with a connected device. No window, no devices,
# HTTP on 127.0.0.1 with a free port only.
import json, os, sys, threading, time, types, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-087-abcdef"


def akku_anlegen(nr, typ=AKKU_TYP_NIMH, zellen=1, cnenn=2.0):
   from pyalc7t import akkudb
   name = "T-%s" % nr
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


def bild(laeuft=False, verbunden=True, statuscode=None, akku="", name="ALC 7000 Expert"):
   k = dict(nr=1, laeuft=laeuft, fertig=False, fehler=False, akku=akku,
            statuscode=(2 if laeuft else 1) if statuscode is None else statuscode)
   return dict(geraete=[dict(id="g1", name=name, modell="ALC 7000", verbunden=verbunden, kanaele=[k])])


class A_Plaene(unittest.TestCase):
   def setUp(self):
      from pyalc7t import lotse as L
      self.L = L
      L._NAMEN.clear()
      L.namen_merken(bild()["geraete"])
      for p in L.plaene():
         L.plan_entfernen(p["nummer"])

   def test_kein_zweiter_plan(self):
      """Doppeltipp bzw. zweites Gerät: derselbe Plan noch einmal → PlanVorhanden (gleich), anderer Kanal ebenso."""
      L = self.L
      akku_anlegen("55")
      L.warten_anlegen("55", "voll", "g1", 1)
      with self.assertRaises(L.PlanVorhanden) as x:
         L.warten_anlegen("55", "voll", "g1", 1)
      self.assertIn("gibt es diesen Plan schon", x.exception.text)
      self.assertIn("wartet, bis ALC 7000 Expert · Kanal 1 frei ist", x.exception.text)
      self.assertIn("waiting until ALC 7000 Expert · channel 1 is free", x.exception.text_en)
      with self.assertRaises(L.PlanVorhanden) as x:
         L.warten_anlegen("55", "voll", "g1", 2)
      self.assertIn("zuerst abbrechen", x.exception.text)
      self.assertEqual(len([p for p in L.plaene() if p["nummer"] == "55"]), 1)
      # ein offener „nächster Schritt“ darf einen Warte-Eintrag bekommen (Umstecken) / a next step may wait
      akku_anlegen("56")
      L.plan_anlegen("56", "voll", "g1", 1)
      with L._LOCK:
         d = L._lesen(); d["plaene"][-1]["zustand"] = "naechster"; L._schreiben(d)
      L.warten_anlegen("56", "voll", "g1", 1)
      self.assertEqual(sorted(p["zustand"] for p in L.plaene() if p["nummer"] == "56"), ["naechster", "wartet"])

   def test_doppelte_aufraeumen(self):
      """Altbestand aus 0.8.6: zwei gleiche Pläne „Akku 55 · voll · g1 K1“ → beim Laden bleibt einer."""
      L = self.L
      p = dict(nummer="55", zweck="voll", schritte=["voll"], schritt=0, gid="g1", kanal=1, zustand="frei_gemeldet",
               start="2026-12-26T08:00:00")
      with L._LOCK:
         d = L._lesen(); d["plaene"] = [dict(p), dict(p, start="2026-12-26T08:01:00"),
                                        dict(p, nummer="57", zustand="wartet")]; L._schreiben(d)
      pl = L.plaene()
      self.assertEqual([(x["nummer"], x["start"]) for x in pl], [("55", "2026-12-26T08:01:00"), ("57", p["start"])])
      with open(L._datei(), encoding="utf-8") as f:
         self.assertEqual(len(json.load(f)["plaene"]), 2)                    # auch in der Datei / also on disk
      # läuft geht vor frei gemeldet / running wins over reported free
      with L._LOCK:
         d = L._lesen(); d["plaene"] = [dict(p, zustand="laeuft"), dict(p)]; L._schreiben(d)
      self.assertEqual([x["zustand"] for x in L.plaene()], ["laeuft"])

   def test_frei_nur_wenn_verbunden(self):
      """Ursache der falschen „frei“-Meldung: nicht verbundenes Gerät (Zustand 0) galt als frei."""
      L = self.L
      akku_anlegen("58")
      L.warten_anlegen("58", "voll", "g1", 1)
      L.beobachten(bild(laeuft=False, verbunden=False, statuscode=0))
      self.assertEqual(L.offener_plan("58")["zustand"], "wartet")
      L.beobachten(bild(laeuft=False, verbunden=True, statuscode=0))
      self.assertEqual(L.offener_plan("58")["zustand"], "wartet")
      L.beobachten(bild(laeuft=True))
      self.assertEqual(L.offener_plan("58")["zustand"], "wartet")
      L.beobachten(bild(laeuft=False))
      p = L.offener_plan("58")
      self.assertEqual((p["zustand"], p["gemeldet"]), ("frei_gemeldet", "frei"))
      self.assertEqual(L.meldungen(1)[0]["text"],
                       "Ladelotse: ALC 7000 Expert · Kanal 1 ist frei – Akku 58 kann jetzt eingelegt werden.")
      # wieder belegt mit einem anderen Akku → weiter warten / busy again with another battery → keep waiting
      L.beobachten(bild(laeuft=True, akku="99"))
      self.assertEqual(L.offener_plan("58")["zustand"], "wartet")
      self.assertIn("ist wieder belegt – Akku 58 wartet weiter", L.meldungen(1)[0]["text"])
      # frei, dann von Hand mit diesem Akku gestartet → der Plan läuft / started by hand with this battery → runs
      L.beobachten(bild(laeuft=False))
      L.beobachten(bild(laeuft=True, akku="58"))
      self.assertEqual(L.offener_plan("58")["zustand"], "laeuft")

   def test_laufender_plan_nicht_fertig_bei_trennung(self):
      L = self.L
      akku_anlegen("59")
      L.plan_anlegen("59", "voll", "g1", 1)
      L.beobachten(bild(laeuft=True))
      L.beobachten(bild(laeuft=False, verbunden=False, statuscode=0))       # z. B. Programmneustart / restart
      self.assertEqual(L.offener_plan("59")["zustand"], "laeuft")
      L.beobachten(bild(laeuft=True))
      self.assertEqual(L.offener_plan("59")["zustand"], "laeuft")

   def test_status_texte_und_namen(self):
      L = self.L
      p = dict(nummer="55", zweck="voll", schritte=["voll"], schritt=0, gid="g1", kanal=1)
      self.assertEqual(L.plan_status(dict(p, zustand="wartet")), "wartet, bis ALC 7000 Expert · Kanal 1 frei ist")
      self.assertEqual(L.plan_status(dict(p, zustand="wartet"), True),
                       "waiting until ALC 7000 Expert · channel 1 is free")
      self.assertEqual(L.plan_status(dict(p, zustand="laeuft")), "läuft auf ALC 7000 Expert · Kanal 1")
      self.assertEqual(L.plan_status(dict(p, zustand="wartet_verbindung", geraet_name="Schrank")),
                       "wartet auf Einschalten und Verbinden von Schrank")
      self.assertEqual(L.plan_status(dict(p, zustand="frei_gemeldet", gemeldet="frei")),
                       "ALC 7000 Expert · Kanal 1 ist frei – Akku einlegen und „Leg los“")
      self.assertIn("ist verbunden", L.plan_status(dict(p, zustand="frei_gemeldet", gemeldet="verbunden")))
      self.assertTrue(L.plan_status(dict(p, zustand="naechster")).startswith("nächster Schritt Voll machen"))
      a = L.plan_api(dict(p, zustand="wartet"))
      self.assertEqual((a["kanal_text"], a["kanal_text_en"], a["zweck_name"], a["geraet_anzeige"]),
                       ("ALC 7000 Expert · Kanal 1", "ALC 7000 Expert · channel 1", "Voll machen", "ALC 7000 Expert"))
      self.assertNotIn("g1", a["status_text"])
      # unbekanntes Gerät: „Gerät 3“ statt „g3“ / unknown device: "Gerät 3" instead of "g3"
      self.assertEqual(L.kanal_text("g3", 2), "Gerät 3 · Kanal 2")
      # Meldungen ohne interne Kennung / notes without the internal id
      akku_anlegen("60")
      L.warten_anlegen("60", "voll", "g1", 1)
      t = L.meldungen(1)[0]["text"]
      self.assertEqual(t, "Ladelotse: Akku 60 wartet, bis ALC 7000 Expert · Kanal 1 frei ist (Meldung, sobald frei)")
      L.plan_entfernen("60")
      L.plan_anlegen("60", "voll", "g1", 1)
      self.assertEqual(L.meldungen(1)[0]["text"], "Ladelotse: Voll machen gestartet (ALC 7000 Expert · Kanal 1)")

   def test_englisch(self):
      from pyalc7t import api_texte as AT
      self.assertEqual(AT.en("ALC 7000 Expert · Kanal 1: fertig – Akku 55, 800 mAh"),
                       "ALC 7000 Expert · channel 1: finished – battery 55, 800 mAh")
      self.assertEqual(AT.en("ALC 7000 K1: fertig – Akku 12, 1900 mAh"), "ALC 7000 K1: finished – battery 12, 1900 mAh")
      self.assertEqual(AT.en("Ladelotse: Voll machen gestartet (ALC 7000 Expert · Kanal 1)"),
                       "Charging pilot: Charge full started (ALC 7000 Expert · channel 1)")
      self.assertEqual(AT.en("Ladelotse: ALC 7000 Expert · Kanal 2 ist wieder belegt – Akku 5 wartet weiter."),
                       "Charging pilot: ALC 7000 Expert · channel 2 is busy again – battery 5 keeps waiting.")
      self.assertEqual(AT.en("Ladelotse: Akku 5 wartet, bis A · Kanal 1 frei ist (Meldung, sobald frei)"),
                       "Charging pilot: battery 5 waits until A · channel 1 is free (notification when free)")


class B_Http(unittest.TestCase):
   def setUp(self):
      from pyalc7t import lotse as L
      self.L = L
      for p in L.plaene():
         L.plan_entfernen(p["nummer"])

   def server(self, steuern=False, starten=None):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      k = Z.kanal_leer(1)
      k.update(statuscode=1, status="bereit")
      z.setzen([dict(id="g1", nr=1, name="ALC 7000 Expert", modell="ALC 7000", treiber="alc7000", kennung="",
                     verbunden=True, schreiben_freigegeben=True, kanaele=[k])], {})
      z.lotse = types.SimpleNamespace(programmiert=True, starten=starten or (lambda *a: (True, "gestartet")))
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=steuern, webseite=True, drucken=False), None)
      srv.starten()
      self.addCleanup(srv.stoppen)
      return srv

   def hole(self, srv, pfad, daten=None, kopf=None):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                                 method="POST" if body is not None else "GET")
      r.add_header("Authorization", "Bearer " + TOKEN)
      for k, v in (kopf or {}).items():
         r.add_header(k, v)
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, json.loads(a.read())
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def test_warten_409_und_plaene(self):
      akku_anlegen("55")
      srv = self.server()
      c, d = self.hole(srv, "/api/v1/lotse/warten", dict(akku="55", zweck="voll", geraet="g1", kanal=1))
      self.assertEqual(c, 200, d)
      self.assertEqual(d["plan"]["status_text"], "wartet, bis ALC 7000 Expert · Kanal 1 frei ist")
      c, d = self.hole(srv, "/api/v1/lotse/warten", dict(akku="55", zweck="voll", geraet="g1", kanal=1))
      self.assertEqual(c, 409, d)
      self.assertIn("gibt es diesen Plan schon", d["meldung"])
      c, d = self.hole(srv, "/api/v1/lotse/warten", dict(akku="55", zweck="voll", geraet="g1", kanal=1),
                       kopf={"Accept-Language": "en"})
      self.assertEqual(c, 409, d)
      self.assertTrue(d["meldung"].startswith("This plan already exists for battery 55"), d)
      c, d = self.hole(srv, "/api/v1/lotse/plaene")
      self.assertEqual(len(d["plaene"]), 1)
      p = d["plaene"][0]
      self.assertEqual((p["kanal_text"], p["zweck_name"], p["status_text"]),
                       ("ALC 7000 Expert · Kanal 1", "Voll machen", "wartet, bis ALC 7000 Expert · Kanal 1 frei ist"))
      c, d = self.hole(srv, "/api/v1/lotse/plaene?lang=en")
      p = d["plaene"][0]
      self.assertEqual((p["kanal_text"], p["zweck_name"], p["status_text"]),
                       ("ALC 7000 Expert · channel 1", "Charge full", "waiting until ALC 7000 Expert · channel 1 is free"))

   def test_start_doppeltipp(self):
      akku_anlegen("61")
      erster = threading.Event()

      def langsam(*a):
         erster.set(); time.sleep(1.0); return True, "gestartet"
      srv = self.server(steuern=True, starten=langsam)
      erg = []
      t = threading.Thread(target=lambda: erg.append(self.hole(srv, "/api/v1/lotse/start", dict(
         akku="61", zweck="voll", geraet="g1", kanal=1, bestaetigt=True))))
      t.start()
      erster.wait(5)
      c, d = self.hole(srv, "/api/v1/lotse/start", dict(akku="61", zweck="voll", geraet="g1", kanal=1, bestaetigt=True))
      self.assertEqual(c, 409, d)
      self.assertIn("läuft gerade schon ein Start", d["meldung"])
      t.join(10)
      self.assertEqual(erg[0][0], 200, erg)
      # läuft schon ein Plan für den Akku → 409 / plan already running for the battery → 409
      self.L.plan_anlegen("61", "voll", "g1", 1)
      c, d = self.hole(srv, "/api/v1/lotse/start", dict(akku="61", zweck="voll", geraet="g1", kanal=1, bestaetigt=True))
      self.assertEqual(c, 409, d)
      self.assertIn("läuft auf ALC 7000 Expert · Kanal 1", d["meldung"])


if __name__ == "__main__":
   unittest.main()
