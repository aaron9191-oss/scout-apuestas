"""
notificador.py
--------------
Avisos OPCIONALES por Telegram cuando aparece una selección nueva o se resuelve una anterior.

Necesita dos secretos en GitHub (ver README): TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID.
Sin ellos no hace nada. Nunca escribe el token en los logs.
"""
import html
import os

import requests

MAX_MENSAJES = 6


class Telegram:
    def __init__(self, cfg, log):
        self.log = log
        self.token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
        self.chat = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
        self.activo = bool(self.token and self.chat) and bool(cfg.get("telegram", {}).get("activo", True))
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        self.url_pagina = ("https://{}.github.io/{}/".format(*repo.split("/", 1)).lower() if "/" in repo else "")

    def _enviar(self, texto):
        try:
            r = requests.post(f"https://api.telegram.org/bot{self.token}/sendMessage", timeout=(6, 15),
                              json={"chat_id": self.chat, "text": texto[:4000], "parse_mode": "HTML",
                                    "disable_web_page_preview": True})
            if r.status_code != 200:
                self.log.warning("Telegram respondió HTTP %s (revisa el token y el chat id)", r.status_code)
                return False
            return True
        except requests.RequestException:
            self.log.warning("Telegram: no se pudo enviar el mensaje (error de red)")
            return False

    def avisar_nuevas(self, fichas):
        if not self.activo or not fichas:
            return 0
        enviados = 0
        for f in fichas[:MAX_MENSAJES]:
            razones = [c["nombre"] for c in f.get("contextos_activados", []) if c.get("a_favor")][:3]
            texto = (f"<b>Nueva selección</b>\n{html.escape(f['local'])} vs {html.escape(f['visitante'])}\n"
                     f"{html.escape(f['liga'])} · {html.escape(f['fecha_hora_local'])}\n\n"
                     f"<b>{html.escape(f['mercado_sugerido'])}</b>\n"
                     f"Cuota justa {f['cuota_justa']:.2f} · edge {f['edge_pp']:+.1f} pp · EV {f['ev_pct']:+.1f}%\n"
                     f"A favor: {html.escape(', '.join(razones)) or '—'}\n"
                     + (f"\n{self.url_pagina}" if self.url_pagina else ""))
            enviados += 1 if self._enviar(texto) else 0
        resto = len(fichas) - MAX_MENSAJES
        if resto > 0:
            self._enviar(f"Hay {resto} selecciones nuevas más. Míralas en la página." + (f"\n{self.url_pagina}" if self.url_pagina else ""))
        return enviados

    def avisar_resueltas(self, alertas):
        if not self.activo or not alertas:
            return False
        iconos = {"ganada": "✅", "perdida": "❌", "anulada": "➖", "revisar": "⚠️"}
        lineas = [f"{iconos.get(a['estado'], '•')} {html.escape(a['local'])} {html.escape(str(a['marcador'] or '?'))} {html.escape(a['visitante'])}"
                  f" — {html.escape(a['mercado'])} → {a['estado']}" for a in alertas[:15]]
        return self._enviar("<b>Resultados de selecciones</b>\n" + "\n".join(lineas) + (f"\n\n{self.url_pagina}" if self.url_pagina else ""))
