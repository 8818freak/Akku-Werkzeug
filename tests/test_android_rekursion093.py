# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Wächter gegen einen Fehler, der die Android-App 0.9.3 auf dem Pixel abstürzen ließ:
#   Api.oeffnen(URL) rief als erste Anweisung sich selbst auf (StackOverflowError). Geprüft wird der ganze
#   Android-Quelltext: Keine Methode darf als erste Anweisung sich selbst mit gleich vielen Argumenten aufrufen
#   (Überladungen mit anderer Argumentzahl sind erlaubt). Dazu: Api öffnet Verbindungen nur an einer Stelle
#   (oeffnen), und dort mit openConnection(); alle anderen Wege laufen über oeffnen (sonst fehlt der Pin).
#   Der Laufzeittest dazu steht in android/test/java/…/VerbindungTest.java (kern_test.sh).
# Mac app 0.9.3: guard against the bug that crashed the Android app 0.9.3 on the Pixel (Api.oeffnen called itself as
#   its first statement). No method in the Android sources may call itself with the same number of arguments as its
#   first statement; Api opens connections in exactly one place (oeffnen, via openConnection()), all other paths go
#   through oeffnen (otherwise the pin is missing). Runtime test: VerbindungTest.java (kern_test.sh).
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import glob, os, re, unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDROID = os.path.join(WURZEL, "android", "src")

_METHODE = re.compile(r"(?:(?:public|private|protected|static|final|synchronized|abstract)\s+)*"
                      r"[\w<>\[\],.?\s]+?\s+(\w+)\s*\(([^()]*)\)\s*(?:throws\s+[\w.,\s]+)?\{")
_SCHLUESSEL = {"if", "for", "while", "switch", "catch", "synchronized", "return", "new", "else", "try", "do"}


def _ohne_kommentare(q):
   """Kommentare und Zeichenketten in einem Durchgang entfernen (sonst gilt „//“ in „http://…“ als Kommentar).
   strip comments and string literals in one pass (otherwise "//" in "http://…" counts as a comment)."""
   muster = re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\])\'', re.S)

   def ersatz(m):
      t = m.group(0)
      return '""' if t.startswith('"') else ("''" if t.startswith("'") else " ")
   return muster.sub(ersatz, q)


def _argumente(text):
   """Zahl der Argumente auf oberster Ebene. / number of top-level arguments."""
   if not text.strip():
      return 0
   tiefe, n = 0, 1
   for ch in text:
      if ch in "([{<":
         tiefe += 1
      elif ch in ")]}>":
         tiefe -= 1
      elif ch == "," and tiefe == 0:
         n += 1
   return n


def _erste_anweisung(q, start):
   """Text der ersten Anweisung nach „{“ bis zum ersten „;“ auf oberster Ebene. / first statement after "{"."""
   tiefe, i = 0, start
   while i < len(q):
      ch = q[i]
      if ch in "({[":
         tiefe += 1
      elif ch in ")}]":
         if tiefe == 0:
            return q[start:i]
         tiefe -= 1
      elif ch == ";" and tiefe == 0:
         return q[start:i]
      i += 1
   return q[start:]


def selbstaufrufe(quelltext):
   """[(name, anweisung)] für Methoden, deren erste Anweisung sie selbst mit gleicher Argumentzahl aufruft.
   [(name, statement)] for methods whose first statement calls themselves with the same number of arguments."""
   q = _ohne_kommentare(quelltext)
   funde = []
   for m in _METHODE.finditer(q):
      name, params = m.group(1), m.group(2)
      if name in _SCHLUESSEL:
         continue
      erste = _erste_anweisung(q, m.end())
      # bedingte Rekursion (if/while/for/switch, ?:) ist gewollt / conditional recursion is intended
      if re.match(r"\s*(if|while|for|switch|do|try|synchronized)\b", erste) or "?" in erste:
         continue
      for c in re.finditer(r"(?<![\w.])(?:this\.)?" + re.escape(name) + r"\s*\(", erste):
         # Argumente des Aufrufs / arguments of the call
         tiefe, j = 1, c.end()
         while j < len(erste) and tiefe:
            tiefe += {"(": 1, ")": -1}.get(erste[j], 0)
            j += 1
         if _argumente(erste[c.end():j - 1]) == _argumente(params):
            funde.append((name, erste.strip()))
   return funde


class Selbstaufruf(unittest.TestCase):
   def test_erkennt_den_fehler_von_0_9_3(self):
      alt = """private HttpURLConnection oeffnen(URL u) throws IOException {
         HttpURLConnection c = oeffnen(u);
         Pinning.anwenden(c, pin);
         return c; }"""
      self.assertEqual([f[0] for f in selbstaufrufe(alt)], ["oeffnen"])
      gut = """private HttpURLConnection oeffnen(URL u) throws IOException {
         HttpURLConnection c = (HttpURLConnection) u.openConnection(); return c; }
         public Fehler x(int code, String text) { return x(code, text, ""); }
         public void pin(String p) { pin = p == null ? "" : p; }
         void a(int n) { if (n > 0) a(n - 1); }"""
      self.assertEqual(selbstaufrufe(gut), [])

   def test_android_quelltext_ohne_selbstaufruf(self):
      dateien = glob.glob(os.path.join(ANDROID, "**", "*.java"), recursive=True)
      self.assertGreater(len(dateien), 10)
      funde = {}
      for d in dateien:
         with open(d, encoding="utf-8") as f:
            x = selbstaufrufe(f.read())
         if x:
            funde[os.path.relpath(d, ANDROID)] = x
      self.assertEqual(funde, {})

   def test_api_oeffnet_nur_ueber_oeffnen(self):
      with open(os.path.join(ANDROID, "de", "herbers", "akkuwerkzeug", "kern", "Api.java"), encoding="utf-8") as f:
         q = _ohne_kommentare(f.read())
      self.assertEqual(q.count("openConnection()"), 1)
      i = q.index("HttpURLConnection oeffnen(URL u)")
      self.assertIn("u.openConnection()", _erste_anweisung(q, q.index("{", i) + 1))
      # JSON-Anfragen, Binärdaten und Textkatalog laufen über oeffnen / JSON, binary and catalogue go via oeffnen
      self.assertGreaterEqual(len(re.findall(r"=\s*oeffnen\(", q)), 3)
      self.assertIn("Pinning.anwenden(c, pin)", q)


if __name__ == "__main__":
   unittest.main()
