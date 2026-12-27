# Mac-App 0.4.0: Programmfenster erst beim Aufruf laden, damit der Dienst ohne Bildschirm (pyalc7t.dienst) auch ohne
# Qt importierbar ist. / load the window only when called, so the headless service works without Qt.


def main():
   from .pyalc7tmain import main as _main
   return _main()
