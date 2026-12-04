"""Où sont les données. RUPTURES_DONNEES permet de les mettre ailleurs (serveur, tests)."""
import os
from pathlib import Path

CODE = Path(__file__).resolve().parent
PAGE = CODE.parent / "page"
RACINE = Path(os.environ.get("RUPTURES_DONNEES") or CODE.parent)
PUBLIC = RACINE / "public"   # le site, prêt à être copié chez un hébergeur
