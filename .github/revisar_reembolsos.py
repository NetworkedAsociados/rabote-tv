#!/usr/bin/env python3
"""RABOTE: revisa en Google Play qué compras fueron reembolsadas y las marca en el panel.

Corre solo (GitHub Actions) con la llave guardada en el secreto RABOTE_GOOGLE_KEY.
 1. Le pide a Google Play la lista de compras anuladas de los últimos 30 días.
 2. Las busca en el registro de compras del juego (Firebase: compras/<cuenta>/<orden>).
 3. A las que encuentra les pone la marca "rd" (reembolso detectado): el panel las muestra en rojo.
    Las que no encuentra quedan en reembolsos_sueltos (para buscarlas en Play Console).
No quita nada a nadie: eso lo decide el administrador en el panel.
OJO: este repositorio es público, así que aquí NO se imprime ningún nombre, cuenta ni orden.
"""
import json
import os
import sys
import time

PAQUETE = "networkedapp.rabote"
DB = "https://rabote-b09a0-default-rtdb.firebaseio.com"
API = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s/purchases/voidedpurchases" % PAQUETE
PERMISOS = [
    "https://www.googleapis.com/auth/androidpublisher",
    "https://www.googleapis.com/auth/firebase.database",
    "https://www.googleapis.com/auth/userinfo.email",
]


def clave_de(orden, token=""):
    """La misma clave que usa el juego (PanelAdmin.registrar_compra)."""
    c = orden if orden else (token or "")[:40]
    for x in ".#$[]/":
        c = c.replace(x, "_")
    return c


def anuladas(s):
    """Todas las compras anuladas (Google guarda 30 días), página por página."""
    lista, pagina = [], None
    for _ in range(50):
        p = {"maxResults": 1000}
        if pagina:
            p["token"] = pagina
        r = s.get(API, params=p, timeout=30)
        if r.status_code != 200:
            raise RuntimeError("Google Play respondió %d" % r.status_code)
        d = r.json() or {}
        lista += d.get("voidedPurchases", []) or []
        pagina = ((d.get("tokenPagination") or {}).get("nextPageToken"))
        if not pagina:
            break
    return lista


def _fb(s, metodo, camino, dato=None):
    r = s.request(metodo, "%s/%s.json" % (DB, camino), data=None if dato is None else json.dumps(dato), timeout=30)
    if r.status_code != 200:
        raise RuntimeError("Firebase respondió %d" % r.status_code)
    return r.json()


def revisar(s, ahora_ms=None):
    """Devuelve (anuladas, nuevas marcadas, sueltas nuevas)."""
    ahora_ms = ahora_ms or int(time.time() * 1000)
    lista = anuladas(s)
    compras = _fb(s, "GET", "compras") or {}
    sueltos = _fb(s, "GET", "reembolsos_sueltos") or {}
    donde = {}
    for uid, ordenes in compras.items():
        if isinstance(ordenes, dict):
            for clave, d in ordenes.items():
                if isinstance(d, dict):
                    donde[clave] = (uid, d)
    nuevas = sueltas = 0
    for v in lista:
        orden = str(v.get("orderId", "") or "")
        token = str(v.get("purchaseToken", "") or "")
        t = int(v.get("voidedTimeMillis", 0) or 0)
        marca = {"rd": t or ahora_ms, "rm": int(v.get("voidedReason", 0) or 0), "rs": int(v.get("voidedSource", 0) or 0)}
        hallada = None
        for clave in (clave_de(orden), clave_de("", token)):
            if clave and clave in donde:
                hallada = clave
                break
        if hallada:
            uid, d = donde[hallada]
            if not d.get("rd"):
                _fb(s, "PATCH", "compras/%s/%s" % (uid, hallada), marca)
                nuevas += 1
            for clave in (clave_de(orden), clave_de("", token)):
                if clave in sueltos:                      # (antes no se sabía de quién era: ya sí)
                    _fb(s, "DELETE", "reembolsos_sueltos/%s" % clave)
                    sueltos.pop(clave, None)
            continue
        clave = clave_de(orden, token)
        if clave and clave not in sueltos:
            dato = {"o": orden, "t": marca["rd"], "c": int(v.get("purchaseTimeMillis", 0) or 0), "m": marca["rm"], "s": marca["rs"]}
            _fb(s, "PUT", "reembolsos_sueltos/%s" % clave, dato)
            sueltos[clave] = dato
            sueltas += 1
    for clave, d in list(sueltos.items()):                # (limpieza: lo de hace más de 90 días)
        if isinstance(d, dict) and int(d.get("t", ahora_ms) or ahora_ms) < ahora_ms - 90 * 86400000:
            _fb(s, "DELETE", "reembolsos_sueltos/%s" % clave)
    _fb(s, "PUT", "reembolsos_estado", {"u": ahora_ms, "n": len(lista), "nuevos": nuevas, "ok": True})
    return len(lista), nuevas, sueltas


def main():
    llave = os.environ.get("RABOTE_GOOGLE_KEY", "").strip()
    if not llave:
        print("Falta el secreto RABOTE_GOOGLE_KEY: todavía no se ha configurado la llave. No se revisa nada.")
        return 0
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    try:
        info = json.loads(llave)
    except ValueError:
        print("El secreto RABOTE_GOOGLE_KEY no es un archivo de llave válido (debe ser el contenido completo del .json).")
        return 1
    s = AuthorizedSession(service_account.Credentials.from_service_account_info(info, scopes=PERMISOS))
    try:
        total, nuevas, sueltas = revisar(s)
    except Exception as e:                                # noqa: BLE001
        motivo = str(e)[:80]
        print("No se pudo revisar: %s" % motivo)
        try:
            _fb(s, "PUT", "reembolsos_estado", {"u": int(time.time() * 1000), "ok": False, "e": motivo})
        except Exception:                                 # noqa: BLE001
            pass
        return 1
    print("Listo: %d compras anuladas en los últimos 30 días, %d nuevas marcadas en el panel, %d sin jugador identificado." % (total, nuevas, sueltas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
