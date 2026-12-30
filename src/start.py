#!/usr/bin/python3
# -*- coding: utf-8 -*-
#
# Helper script to start pyalc7t from package directory
#
import sys
import os
# Mac-App 0.4.0: „--dienst“ startet den Betrieb ohne Bildschirm (ohne Qt) / "--dienst" starts the headless service
if "--dienst" in sys.argv[1:]:
    os.environ.setdefault("AKKUWERKZEUG_OHNE_QT", "1")
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    from pyalc7t import dienst
    sys.exit(dienst.main())
from pyalc7t.alccore import PYTHON_REQUIRED_MAJOR, PYTHON_REQUIRED_MINOR

if sys.version_info < ( PYTHON_REQUIRED_MAJOR, PYTHON_REQUIRED_MINOR):
    # python too old, kill the script
    # Mac-App 0.9.3.1: Text aus dem Katalog / text from the catalogue
    from pyalc7t import texte as T
    sys.exit(T.t("c_start.python_zu_alt", version="%d.%d" % (PYTHON_REQUIRED_MAJOR, PYTHON_REQUIRED_MINOR)))
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from pyalc7t import main
main()
