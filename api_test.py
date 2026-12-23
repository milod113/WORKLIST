"""API de TEST : sert les patients fictifs de patients_100.csv. Ne pas utiliser avec de vrais patients."""
import csv
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FICHIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patients_100.csv")
ADRESSE, PORT, JETON = "127.0.0.1", 8000, "test123"


class Api(BaseHTTPRequestHandler):
    def repondre(self, code, contenu):
        corps = json.dumps(contenu, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if self.path != "/api/worklist":
            return self.repondre(404, {"erreur": "adresse inconnue, utilisez /api/worklist"})
        if self.headers.get("Authorization") != "Bearer " + JETON:
            return self.repondre(401, {"erreur": "jeton incorrect"})
        # relu à chaque demande : une ligne ajoutée apparaît aussitôt
        with open(FICHIER, encoding="utf-8-sig", newline="") as f:
            self.repondre(200, list(csv.DictReader(f, delimiter=";")))


if __name__ == "__main__":
    print(f"API de test : http://{ADRESSE}:{PORT}/api/worklist   (jeton : {JETON})")
    print("Ctrl+C pour arrêter.")
    ThreadingHTTPServer((ADRESSE, PORT), Api).serve_forever()
