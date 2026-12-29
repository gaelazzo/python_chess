"""Who is calling: the Lichess account of the token the page sends.

The page sends the token of the user's Lichess sign-in (Authorization: Bearer).
The service asks Lichess whose it is (GET /api/account) and keeps the answer a
few minutes, under a fingerprint of the token: the token itself is never
stored nor written anywhere.
"""
import hashlib
import threading
import time

import requests


class NonRaggiungibile(RuntimeError):
    """Lichess did not answer: nobody can be recognized now."""


class Identita:
    def __init__(self, lichess="https://lichess.org", sessione=None, durata=600, orologio=time.monotonic):
        """
        Args:
            lichess: the address of Lichess
            sessione: what makes the calls (requests, or a fake in the tests)
            durata: seconds an answer is kept
            orologio: the clock (a fake in the tests)
        """
        self.lichess = lichess.rstrip("/")
        self.sessione = sessione or requests.Session()
        self.durata = durata
        self.orologio = orologio
        self._ricordati = {}
        self._lock = threading.Lock()

    def chi(self, token: str):
        """The Lichess account of a token.

        Returns:
            {"id": "gaelazzo", "nome": "GaeLazzo"}, or None when Lichess says
            the token is not valid
        Raises:
            NonRaggiungibile: Lichess did not answer or answered with an error
        """
        if not token:
            return None
        impronta = hashlib.sha256(token.encode("utf-8")).hexdigest()
        adesso = self.orologio()
        with self._lock:
            visto = self._ricordati.get(impronta)
            if visto and visto[0] > adesso:
                return visto[1]
        try:
            r = self.sessione.get(f"{self.lichess}/api/account", timeout=10,
                                  headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        except requests.RequestException as e:
            raise NonRaggiungibile(str(e)) from e
        if r.status_code == 401:
            return None
        if r.status_code != 200:
            raise NonRaggiungibile(f"Lichess answered {r.status_code}")
        dati = r.json()
        if not dati.get("id"):
            return None
        chi = {"id": str(dati["id"]).lower(), "nome": str(dati.get("username") or dati["id"])}
        with self._lock:
            self._ricordati = {k: v for k, v in self._ricordati.items() if v[0] > adesso}
            self._ricordati[impronta] = (adesso + self.durata, chi)
        return chi
