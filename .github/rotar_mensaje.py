# Cambia el "mensaje para todos" de app.json (nuevo número = el juego vuelve a avisar).
# Lo corre la acción "Mensaje rotativo" 3 veces al día. Se apaga con "rotar": false en mensajes.json.
import json, datetime
cfg = json.load(open(".github/mensajes.json", encoding="utf-8"))
hoy = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()
if not cfg.get("rotar") or str(hoy) > cfg.get("rotar_hasta", "2000-01-01"):
    print("rotación apagada"); raise SystemExit(0)
app = json.load(open("app.json", encoding="utf-8"))
nuevo = int(app.get("mensaje", {}).get("id", 0)) + 1
lista = cfg["mensajes"]
m = lista[nuevo % len(lista)]
app["mensaje"] = {"id": nuevo, "titulo": m["titulo"][:60], "texto": m["texto"][:140],
                  "hasta": str(hoy + datetime.timedelta(days=int(cfg.get("dias_vigencia", 1))))}
with open("app.json", "w", encoding="utf-8") as f:
    json.dump(app, f, ensure_ascii=False, indent=2)
    f.write("\n")
print("mensaje", nuevo, m["titulo"])
