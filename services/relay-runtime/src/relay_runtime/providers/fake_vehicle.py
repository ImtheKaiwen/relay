"""Vehicle phrases for the scripted TEST provider.

A fixed rule list for the documented Turkish test sentences, so the real tool, policy,
protocol and 3D vehicle can be exercised without paid traffic. It is not language
understanding and says nothing about how a real model would interpret a sentence.
"""

from __future__ import annotations

import re
from typing import Any

_NUMBERS = {
    "sıfır": 0,
    "on": 10,
    "yirmi": 20,
    "otuz": 30,
    "kırk": 40,
    "elli": 50,
    "altmış": 60,
    "yetmiş": 70,
    "seksen": 80,
    "doksan": 90,
    "yüz": 100,
}
_VIEWS = (
    ("önden", "front", "önden"),
    ("arkadan", "rear", "arkadan"),
    ("soldan", "left", "soldan"),
    ("sağdan", "right", "sağdan"),
    ("genel", "overview", "genel açıdan"),
)
WHICH_DOOR = "Hangi kapı: sürücü kapısı mı, yolcu kapısı mı, yoksa ikisi de mi?"


def _lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _percent(clause: str) -> int | None:
    if match := re.search(r"(?:yüzde|%)\s*(\d{1,3})", clause):
        return int(match.group(1))
    if match := re.search(r"yüzde\s+([a-zçğıöşü]+)", clause):
        return _NUMBERS.get(match.group(1))
    if "yarıya" in clause or "yarısına" in clause:
        return 50
    return None


def _verb(clause: str) -> str | None:
    words = re.findall(r"[a-zçğıöşü]+", clause)
    for stem, meaning in (
        ("kapat", "off"),
        ("söndür", "off"),
        ("aç", "on"),
        ("yak", "on"),
        ("indir", "on"),
        ("göster", "show"),
    ):
        if any(word.startswith(stem) for word in words):
            return meaning
    return None


def _door(clause: str) -> str | None:
    if "sürücü" in clause:
        return "door.driver"
    if "yolcu" in clause:
        return "door.passenger"
    if re.search(r"\b(iki|tüm|bütün)\b", clause) or "kapıları" in clause:
        return "door.all"
    if re.search(r"\bsağ\b", clause):
        return "door.front_right"
    if re.search(r"\bsol\b", clause):
        return "door.front_left"
    return None


def parse(text: str) -> list[dict[str, Any]] | str | None:
    """Commands, a short question when ambiguous, or None when it is not about the vehicle."""
    sentence = _lower(text).strip(" .!?")
    if "eski haline" in sentence or "başlangıç" in sentence:
        return [{"type": "reset"}]
    commands: list[dict[str, Any]] = []
    for clause in filter(None, re.split(r",|\bve\b|\bardından\b|(?<=ken)\s", sentence)):
        verb = _verb(clause)
        view = next((v for word, v, _ in _VIEWS if word in clause), None)
        if view and verb == "show":
            commands.append({"type": "set_view", "view": view})
            continue
        if verb not in {"on", "off"}:
            continue
        light = None
        if "dörtlü" in clause:
            light = "hazard"
        elif "sinyal" in clause:
            light = "indicator.right" if re.search(r"\bsağ\b", clause) else "indicator.left"
        elif "uzun" in clause and "far" in clause:
            light = "headlights.high"
        elif "far" in clause:
            light = "headlights.low"
        elif "iç" in clause.split() and "ışı" in clause:
            light = "interior"
        if light:
            commands.append({"type": "set_light", "light": light, "on": verb == "on"})
            continue
        target = None
        if "cam" in clause:
            target = "window.all"
        elif "bagaj" in clause:
            target = "trunk"
        elif "ön kapa" in clause or "kaput" in clause:
            target = "hood"
        elif "tavan" in clause:
            target = "roof"
        elif "kapı" in clause:
            target = _door(clause)
            if target is None:
                return WHICH_DOOR
        if target:
            asked = _percent(clause)
            percent = asked if asked is not None else (100 if verb == "on" else 0)
            commands.append({"type": "set_opening", "target": target, "percent": min(percent, 100)})
    return commands or None


_NAMES = {
    "door.driver": "sürücü kapısı",
    "door.passenger": "yolcu kapısı",
    "door.all": "kapılar",
    "door.front_left": "sol kapı",
    "door.front_right": "sağ kapı",
    "window.all": "camlar",
    "hood": "ön kapak",
    "trunk": "bagaj",
    "roof": "açılır tavan",
    "headlights.low": "farlar",
    "headlights.high": "uzun far",
    "indicator.left": "sol sinyal",
    "indicator.right": "sağ sinyal",
    "hazard": "dörtlüler",
    "interior": "iç aydınlatma",
}


def _phrase(result: dict[str, Any]) -> str:
    command = result["command"]
    kind = command["type"]
    if kind == "reset":
        return "araç başlangıç durumuna dönüyor" if result["changed"] else "araç zaten başlangıçta"
    if kind == "set_view":
        shown = next(label for _, view, label in _VIEWS if view == command["view"])
        return f"araç {shown} gösteriliyor"
    name = _NAMES.get(command.get("target") or command.get("light"), "parça")
    if kind == "set_light":
        return f"{name} {'açık' if command['on'] else 'kapalı'}"
    if not result["changed"]:
        return f"{name} zaten istenen konumda"
    percent = command["percent"]
    if percent == 0:
        return f"{name} kapanıyor"
    return f"{name} açılıyor" if percent == 100 else f"{name} yüzde {percent} konumuna geliyor"


def describe(output: dict[str, Any]) -> str:
    """The scripted reply, built only from what the tool result says."""
    code = output.get("error_code")
    if "results" not in output:
        if code == "VEHICLE_BUSY":
            return "Önce ekrandaki onayı yanıtlayın; araçta hiçbir şey değişmedi."
        if code == "VEHICLE_TIMEOUT":
            return "Araç görünümünden yanıt alamadım; değişip değişmediğini bilmiyorum."
        if output.get("ok"):
            return "Araç durumunu okudum."
        return "Araç komutunu uygulayamadım."
    done = [_phrase(r) for r in output["results"] if r["ok"]]
    refused = []
    for result in output["results"]:
        if result["ok"]:
            continue
        command = result["command"]
        name = _NAMES.get(command.get("target") or command.get("light"), "bu parça")
        if result.get("error") == "unsupported":
            refused.append(f"{name} bu modelde desteklenmiyor")
        elif result.get("error") == "not_ready":
            refused.append("araç modeli yüklü değil")
        else:
            refused.append(f"{name} için komut geçersiz")
    sentence = "; ".join(dict.fromkeys(done + refused))
    return sentence[:1].replace("i", "İ").upper() + sentence[1:] + "."
