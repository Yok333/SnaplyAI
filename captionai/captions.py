"""Photographer-mode writing: light, atmosphere and style instead of a list of objects.

These texts power the demo engine (no API key needed) and also give the UI the
photographer's read of a photo.
"""

from __future__ import annotations

import hashlib
import random

from .hashtags import light_key
from .image_meta import PhotoInfo

LIGHT: dict[str, dict[str, list[str]]] = {
    "es": {
        "night": ["la ciudad a oscuras, solo con las luces que se quedan encendidas", "la noche medida en reflejos"],
        "golden": ["la luz dorada que dura pocos minutos", "esa última luz que alarga las sombras"],
        "low": ["una luz escasa que obliga a decidir rápido", "la penumbra justa antes de perder el detalle"],
        "bright": ["la luz ancha del mediodía", "una luz alta que no perdona"],
        "daylight": ["una luz plana que deja hablar a la escena", "la luz de un día sin drama"],
    },
    "sv": {
        "night": ["staden i mörker, bara ljuset som lämnats på", "natten mätt i reflektioner"],
        "golden": ["det gyllene ljuset som bara varar några minuter", "det sista ljuset som drar ut skuggorna"],
        "low": ["ett knappt ljus som tvingar fram ett snabbt beslut", "skymningen precis innan detaljerna försvinner"],
        "bright": ["middagens breda ljus", "ett högt ljus utan förlåtelse"],
        "daylight": ["ett platt ljus som låter scenen tala", "dagsljus utan dramatik"],
    },
    "en": {
        "night": ["the city after dark, lit only by what stays switched on", "the night measured in reflections"],
        "golden": ["the golden light that lasts a few minutes", "that last light that stretches the shadows"],
        "low": ["thin light that forces a quick decision", "the dim minute before detail disappears"],
        "bright": ["the wide light of midday", "high light that forgives nothing"],
        "daylight": ["flat light that lets the scene speak", "daylight without drama"],
    },
}

MOOD: dict[str, dict[str, list[str]]] = {
    "es": {
        "contrast": ["las sombras hacen la mitad del trabajo", "todo se sostiene en el contraste"],
        "soft": ["un tono bajo, casi un susurro", "nada grita, y aun así se nota"],
        "mono": ["sin color y sin ruido", "el blanco y negro ordena la escena"],
        "warm": ["el aire tibio se nota en la imagen", "hay calma en la temperatura"],
        "cool": ["una temperatura fría que separa los planos", "el aire frío deja la escena limpia"],
    },
    "sv": {
        "contrast": ["skuggorna gör halva jobbet", "allt hänger på kontrasten"],
        "soft": ["en låg ton, nästan en viskning", "inget skriker, ändå märks det"],
        "mono": ["utan färg och utan brus", "svartvitt sorterar scenen"],
        "warm": ["den varma luften känns i bilden", "det finns lugn i temperaturen"],
        "cool": ["en kall temperatur som delar planen", "kall luft lämnar scenen ren"],
    },
    "en": {
        "contrast": ["the shadows do half the work", "everything rests on the contrast"],
        "soft": ["a low tone, almost a whisper", "nothing shouts, and it still lands"],
        "mono": ["no colour, no noise", "black and white sorts the scene"],
        "warm": ["the warm air shows in the frame", "there is calm in the temperature"],
        "cool": ["cold tones that split the planes", "cold air leaves the scene clean"],
    },
}

STYLE: dict[str, list[str]] = {
    "es": {
        "portrait": ["un retrato sin poses", "un encuadre vertical que se acerca sin invadir"],
        "minimal": ["un encuadre que quita antes de añadir", "composición mínima, intención máxima"],
        "wide": ["una mirada amplia que deja respirar la escena", "gran angular para decir más con menos"],
        "tele": ["un encuadre apretado que aísla lo importante", "telefoto para separar el ruido del fondo"],
        "documentary": ["registro directo, sin adornos", "la escena tal como estaba"],
    },
    "sv": {
        "portrait": ["ett porträtt utan poser", "en vertikal ram som kommer nära utan att tränga sig"],
        "minimal": ["ett utsnitt som tar bort innan det lägger till", "minimal komposition, maximal avsikt"],
        "wide": ["en vid blick som låter scenen andas", "vidvinkel för att säga mer med mindre"],
        "tele": ["ett trångt utsnitt som isolerar det viktiga", "telefoto för att skilja motivet från bakgrunden"],
        "documentary": ["direkt registrering, utan dekoration", "scenen precis som den var"],
    },
    "en": {
        "portrait": ["a portrait without poses", "a vertical frame that steps close without intruding"],
        "minimal": ["a frame that removes before it adds", "minimal composition, maximum intent"],
        "wide": ["a wide look that lets the scene breathe", "wide angle to say more with less"],
        "tele": ["a tight frame that isolates what matters", "telephoto to separate the noise from the subject"],
        "documentary": ["direct recording, no decoration", "the scene exactly as it stood"],
    },
}

TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "professional": [
            "{Style_cap}, con {light}. Composición limpia y una intención clara: mostrar, no decorar.",
            "Fotografía profesional: {light}, {mood}. El resultado habla del lugar sin explicarlo.",
            "{Light_cap}. {Mood_cap}. Un trabajo pensado para durar más que la publicación.",
        ],
        "artistic": [
            "{Light_cap}. {Mood_cap}, y lo demás es lo que queda fuera del encuadre.",
            "No es lo que se ve: es {light} y {style}.",
            "{Style_cap}. La foto empieza donde termina la descripción.",
        ],
        "emotional": [
            "Hay días que se quedan en {light}. Este es uno de ellos.",
            "{Mood_cap}. A veces una imagen dice lo que no supimos decir.",
            "Volveré a esta foto cuando necesite recordar cómo se sentía {light}.",
        ],
        "documentary": [
            "{Light_cap}, tal como estaba. Sin montaje y sin segunda toma.",
            "Registro de un momento: {mood}. Lo que había delante, sin más.",
            "{Style_cap}. La escena no necesitaba intervención.",
        ],
        "funny": [
            "{Light_cap} y aquí estoy, intentando que parezca fácil.",
            "La foto salió bien. El resto del día, ya veremos.",
            "{Mood_cap}. Sí, lo planeé. (No, no lo planeé.)",
        ],
    },
    "sv": {
        "professional": [
            "{Style_cap}, i {light}. Ren komposition och en tydlig avsikt: visa, inte dekorera.",
            "Professionellt foto: {light}, {mood}. Bilden talar om platsen utan att förklara den.",
            "{Light_cap}. {Mood_cap}. Ett arbete gjort för att hålla längre än inlägget.",
        ],
        "artistic": [
            "{Light_cap}. {Mood_cap}, och resten är det som lämnats utanför bilden.",
            "Det är inte det man ser: det är {light} och {style}.",
            "{Style_cap}. Fotot börjar där beskrivningen slutar.",
        ],
        "emotional": [
            "Vissa dagar stannar i {light}. Det här är en av dem.",
            "{Mood_cap}. Ibland säger en bild det vi inte kunde säga.",
            "Jag kommer tillbaka till den här bilden när jag behöver minnas hur {light} kändes.",
        ],
        "documentary": [
            "{Light_cap}, precis som det var. Inget arrangerat, ingen andra tagning.",
            "En registrering av ett ögonblick: {mood}. Det som fanns framför kameran.",
            "{Style_cap}. Scenen behövde ingen hjälp.",
        ],
        "funny": [
            "{Light_cap} och här står jag och låtsas att det var enkelt.",
            "Bilden blev bra. Resten av dagen får vi se.",
            "{Mood_cap}. Ja, jag planerade det. (Nej, det gjorde jag inte.)",
        ],
    },
    "en": {
        "professional": [
            "{Style_cap}, in {light}. Clean composition and one clear intent: show, do not decorate.",
            "Professional photography: {light}, {mood}. The frame speaks about the place without explaining it.",
            "{Light_cap}. {Mood_cap}. Work made to last longer than the post.",
        ],
        "artistic": [
            "{Light_cap}. {Mood_cap}, and the rest is what stayed outside the frame.",
            "It is not what you see: it is {light} and {style}.",
            "{Style_cap}. The photograph starts where the description ends.",
        ],
        "emotional": [
            "Some days stay in {light}. This is one of them.",
            "{Mood_cap}. Sometimes an image says what we could not.",
            "I will come back to this photo when I need to remember how {light} felt.",
        ],
        "documentary": [
            "{Light_cap}, exactly as it stood. Nothing staged, no second take.",
            "A record of one moment: {mood}. What was in front of the camera.",
            "{Style_cap}. The scene needed no help.",
        ],
        "funny": [
            "{Light_cap} and here I am, pretending it was easy.",
            "The photo worked. The rest of the day, we will see.",
            "{Mood_cap}. Yes, I planned it. (No, I did not.)",
        ],
    },
}


def _pick(options: list[str], rng: random.Random) -> str:
    return options[rng.randrange(len(options))]


def _seed(info: PhotoInfo) -> str:
    return hashlib.sha256(info.path.encode()).hexdigest()


def describe_light(info: PhotoInfo, language: str, rng: random.Random | None = None) -> str:
    rng = rng or random.Random(_seed(info))
    table = LIGHT.get(language, LIGHT["es"])
    return _pick(table.get(light_key(info), table["daylight"]), rng)


def describe_mood(info: PhotoInfo, language: str, rng: random.Random | None = None) -> str:
    rng = rng or random.Random(_seed(info) + "mood")
    table = MOOD.get(language, MOOD["es"])
    if info.monochrome:
        key = "mono"
    elif info.contrast > 0.6:
        key = "contrast"
    elif info.warmth > 0.12:
        key = "warm"
    elif info.warmth < -0.12:
        key = "cool"
    else:
        key = "soft"
    return _pick(table[key], rng)


def describe_style(info: PhotoInfo, language: str, rng: random.Random | None = None) -> str:
    rng = rng or random.Random(_seed(info) + "style")
    table = STYLE.get(language, STYLE["es"])
    if info.saturation < 0.18 and not info.monochrome:
        key = "minimal"
    elif info.orientation == "portrait":
        key = "portrait"
    elif info.focal_class in ("ultra_wide", "wide"):
        key = "wide"
    elif info.focal_class in ("short_tele", "tele"):
        key = "tele"
    else:
        key = "documentary"
    return _pick(table[key], rng)


def _caps(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def photographer_note(info: PhotoInfo, language: str) -> str:
    """A short read of the photo as a visual work, not as a list of objects."""
    rng = random.Random(_seed(info) + "note")
    light = describe_light(info, language, rng)
    mood = describe_mood(info, language, rng)
    style = describe_style(info, language, rng)
    return f"{_caps(light)}. {_caps(mood)}. {_caps(style)}."


def demo_captions(
    info: PhotoInfo,
    tone: str = "artistic",
    language: str = "es",
    count: int = 3,
    seed: int | str | None = None,
) -> list[str]:
    """Write captions from measurable traits, stable per photo, varied per tone."""
    rng = random.Random(hashlib.sha256(f"{seed or info.path}|{tone}|{language}".encode()).hexdigest())
    table = TEMPLATES.get(language, TEMPLATES["es"])
    templates = list(table.get(tone, table["artistic"]))
    rng.shuffle(templates)
    captions: list[str] = []
    for template in templates:
        light = describe_light(info, language, rng)
        mood = describe_mood(info, language, rng)
        style = describe_style(info, language, rng)
        text = template.format(
            light=light,
            light_cap=_caps(light),
            Light_cap=_caps(light),
            mood=mood,
            mood_cap=_caps(mood),
            Mood_cap=_caps(mood),
            style=style,
            Style_cap=_caps(style),
            color=(info.palette[0] if info.palette else "#808080"),
            camera=info.camera or "",
            focal=(f"{info.focal_length:g} mm" if info.focal_length else ""),
        )
        captions.append(text.strip())
        if len(captions) >= count:
            break
    return captions
