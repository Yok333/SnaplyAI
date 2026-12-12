"""Hashtags built from what the photo actually shows, without repeats."""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata

from .image_meta import PhotoInfo

MAX_TAG_LENGTH = 30

BRANDS = (
    "sony", "canon", "nikon", "fujifilm", "leica", "panasonic", "olympus",
    "om digital", "pentax", "ricoh", "hasselblad", "apple", "samsung", "google", "dji",
)

SPECIFIC = {
    "es": {
        "night": ["Nocturna", "LucesDeNoche", "CiudadDeNoche"],
        "golden": ["HoraDorada", "LuzCalida", "UltimaLuz"],
        "low": ["PocaLuz", "Penumbra", "LuzTenue"],
        "bright": ["LuzNatural", "DiaClaro", "LuzDeMediodia"],
        "daylight": ["LuzDeDia", "FotografiaDiaria"],
        "mono": ["BlancoYNegro", "Monocromo", "SinColor"],
        "minimal": ["Minimalismo", "MenosEsMas"],
        "contrast": ["AltoContraste", "SombrasProfundas"],
        "warm": ["TonosCalidos", "LuzTibia", "Ambar"],
        "cool": ["TonosFrios", "TemperaturaFria"],
        "wide": ["GranAngular", "CampoAmplio"],
        "tele": ["Telefoto", "EncuadreApretado"],
        "portrait": ["FormatoVertical", "Retrato"],
        "landscape": ["FormatoHorizontal", "Paisaje"],
        "square": ["FormatoCuadrado", "InstagramGrid"],
    },
    "sv": {
        "night": ["Nattfoto", "Nattljus", "StadOmNatten"],
        "golden": ["GylleneTimmen", "Varmtljus", "Sistaljuset"],
        "low": ["Svagtljus", "Dunkel", "Skymning"],
        "bright": ["Naturligtljus", "Ljusdag", "Middagsljus"],
        "daylight": ["Dagsljus", "Vardagsfoto"],
        "mono": ["Svartvitt", "Monokrom", "UtanFarg"],
        "minimal": ["Minimalism", "MindreArMer"],
        "contrast": ["HogKontrast", "Djupaskuggor"],
        "warm": ["Varmatoner", "VarmtLjus", "BarensLjus"],
        "cool": ["Kallatoner", "KalltLjus"],
        "wide": ["Vidvinkel", "Storutsikt"],
        "tele": ["Telefoto", "Trangtutsnitt"],
        "portrait": ["Vertikalformat", "Portratt"],
        "landscape": ["Horisontelltformat", "Landskap"],
        "square": ["Kvadratiskt", "Instagramflode"],
    },
    "en": {
        "night": ["NightPhotography", "NightLights", "CityAfterDark"],
        "golden": ["GoldenHour", "WarmLight", "LastLight"],
        "low": ["LowLight", "DimLight", "AfterDusk"],
        "bright": ["NaturalLight", "BrightDay", "MiddayLight"],
        "daylight": ["Daylight", "EverydayPhotography"],
        "mono": ["BlackAndWhite", "Monochrome", "NoColour"],
        "minimal": ["MinimalPhotography", "LessIsMore"],
        "contrast": ["HighContrast", "DeepShadows"],
        "warm": ["WarmTones", "AmberLight", "SoftGlow"],
        "cool": ["CoolTones", "CoolTemperature"],
        "wide": ["WideAngle", "RoomToBreathe"],
        "tele": ["Telephoto", "TightFraming"],
        "portrait": ["VerticalFormat", "PortraitOrientation"],
        "landscape": ["HorizontalFormat", "LandscapeFormat"],
        "square": ["SquareFormat", "InstagramGrid"],
    },
}

TONE_TAGS = {
    "es": {
        "professional": ["FotografiaProfesional", "TrabajoEditorial"],
        "artistic": ["FotografiaArtistica", "MiradaPropia"],
        "emotional": ["FotografiaEmocional", "NarrativaVisual"],
        "documentary": ["Fotoperiodismo", "MiradaDocumental"],
        "funny": ["HumorFotografico", "SinFiltro"],
    },
    "sv": {
        "professional": ["ProfessionellFotografi", "Redaktionellt"],
        "artistic": ["KonstnarligFotografi", "EgenBlick"],
        "emotional": ["KanslofylldFotografi", "VisuelltBerattande"],
        "documentary": ["Reportagefoto", "Dokumentart"],
        "funny": ["Fotohumor", "UtanFilter"],
    },
    "en": {
        "professional": ["ProfessionalPhotography", "EditorialWork"],
        "artistic": ["ArtisticPhotography", "PersonalVision"],
        "emotional": ["EmotionalPhotography", "VisualStorytelling"],
        "documentary": ["DocumentaryPhotography", "Reportage"],
        "funny": ["PhotoHumor", "NoFilter"],
    },
}

GENERAL = {
    "es": ["Fotografia", "FotografiaCreativa", "LuzYComposicion", "MiradaFotografica", "CapturaDelDia"],
    "sv": ["Fotografi", "KreativFotografi", "LjusOchKomposition", "FotografensBlick", "DagensBild"],
    "en": ["Photography", "CreativePhotography", "LightAndComposition", "ThroughTheLens", "ShotOfTheDay"],
}

SHARED = ["VisualStorytelling", "MomentInTime", "Composition", "PhotoOfTheDay", "LightMatters"]


def normalize_tag(text: str) -> str:
    """Turn free text or '#Some Tag' into a clean hashtag body without '#'."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^0-9A-Za-z]", "", text)
    return text[:MAX_TAG_LENGTH]


def format_tags(tags: list[str]) -> str:
    return " ".join(f"#{tag}" for tag in tags)


def unique(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for tag in tags:
        body = normalize_tag(tag)
        if not body:
            continue
        key = body.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(body)
    return out


def light_key(info: PhotoInfo) -> str:
    hour = info.hour
    if hour is not None:
        if info.brightness < 0.3:
            return "night"
        if 5 <= hour < 8:
            return "golden"
        if 17 <= hour < 21:
            return "golden"
        if hour >= 21 or hour < 5:
            return "night"
        return "daylight"
    if info.brightness < 0.28:
        return "night"
    if info.brightness < 0.45:
        return "low"
    if info.brightness > 0.78:
        return "bright"
    if info.warmth > 0.10:
        return "golden"
    return "daylight"


def brand_tag(info: PhotoInfo) -> str:
    camera = info.camera.lower()
    for brand in BRANDS:
        if brand in camera:
            name = "OMSystem" if brand.startswith("om") else brand.title().replace(" ", "")
            return f"ShotOn{name}"
    return ""


def specific_tags(info: PhotoInfo, language: str) -> list[str]:
    table = SPECIFIC.get(language, SPECIFIC["es"])
    tags: list[str] = []
    tags += table.get(light_key(info), [])
    if info.monochrome:
        tags += table["mono"]
    if info.orientation in table:
        tags += table[info.orientation]
    if info.saturation < 0.18 and not info.monochrome:
        tags += table["minimal"]
    if info.contrast > 0.62:
        tags += table["contrast"]
    if info.warmth > 0.12:
        tags += table["warm"]
    elif info.warmth < -0.12:
        tags += table["cool"]
    focal = info.focal_class
    if focal in ("ultra_wide", "wide"):
        tags += table["wide"]
    elif focal in ("short_tele", "tele"):
        tags += table["tele"]
    brand = brand_tag(info)
    if brand:
        tags.append(brand)
    return tags


def build_hashtags(
    info: PhotoInfo,
    tone: str = "artistic",
    language: str = "es",
    limit: int = 12,
    extra: list[str] | None = None,
    seed: int | str | None = None,
) -> list[str]:
    """Return up to `limit` unique hashtags: specific first, then general."""
    if seed is None:
        seed = info.path
    rng = random.Random(hashlib.sha256(str(seed).encode()).hexdigest())

    specific = [normalize_tag(t) for t in specific_tags(info, language)]
    specific = [t for t in specific if t]
    rng.shuffle(specific)

    tone_tags = [normalize_tag(t) for t in TONE_TAGS.get(language, TONE_TAGS["es"]).get(tone, [])]
    general = [normalize_tag(t) for t in GENERAL.get(language, GENERAL["es"]) + SHARED]
    rng.shuffle(general)

    provided = [normalize_tag(t) for t in (extra or [])]
    ordered = provided + specific[: max(4, limit // 2)] + tone_tags + general
    tags = unique(ordered)[: max(1, limit)]
    return tags
