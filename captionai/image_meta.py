"""Read a photo and measure what can be measured locally: size, EXIF, light, palette."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image, ImageOps, ImageStat

from .languages import t as translate

Image.MAX_IMAGE_PIXELS = None

SUPPORTED_SUFFIXES = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".tif", ".tiff", ".bmp"}

_EXIF = {v: k for k, v in ExifTags.TAGS.items()}

_ASPECTS = [(1.0, "1:1"), (4 / 3, "4:3"), (3 / 2, "3:2"), (16 / 9, "16:9"), (5 / 4, "5:4"), (2 / 3, "2:3")]


@dataclass
class PhotoInfo:
    """Everything CaptionAI knows about a photo before any AI call."""

    path: str
    width: int = 0
    height: int = 0
    megapixels: float = 0.0
    orientation: str = "landscape"
    aspect: str = ""
    camera: str = ""
    lens: str = ""
    iso: int | None = None
    aperture: float | None = None
    shutter: str = ""
    focal_length: float | None = None
    taken_at: str = ""
    rotation: int = 0
    flip: bool = False
    gps_latitude: float | None = None
    gps_longitude: float | None = None
    brightness: float = 0.5
    contrast: float = 0.5
    saturation: float = 0.5
    warmth: float = 0.0
    monochrome: bool = False
    palette: list[str] = field(default_factory=list)

    @property
    def filename(self) -> str:
        return Path(self.path).name

    @property
    def hour(self) -> int | None:
        for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(self.taken_at, fmt).hour
            except (TypeError, ValueError):
                continue
        return None

    def turn(self) -> None:
        """Swap the sides after a 90 degree turn, so the data matches the view."""
        self.width, self.height = self.height, self.width
        self.aspect = _aspect(self.width, self.height)
        if abs(self.width - self.height) <= 0.02 * max(self.width, self.height, 1):
            self.orientation = "square"
        elif self.height > self.width:
            self.orientation = "portrait"
        else:
            self.orientation = "landscape"

    @property
    def exposure_text(self) -> str:
        """Return "f/2.8 · 1/125s · ISO 100" from the parts that exist."""
        parts = []
        if self.aperture:
            parts.append(f"f/{self.aperture:g}")
        if self.shutter:
            parts.append(self.shutter)
        if self.iso:
            parts.append(f"ISO {self.iso}")
        return " · ".join(parts)

    @property
    def gps_position(self) -> str:
        """Return "latitude, longitude" in decimal degrees, or an empty string."""
        if self.gps_latitude is None or self.gps_longitude is None:
            return ""
        return f"{self.gps_latitude:.6f}, {self.gps_longitude:.6f}"

    @property
    def focal_class(self) -> str:
        if not self.focal_length:
            return ""
        if self.focal_length <= 24:
            return "ultra_wide"
        if self.focal_length <= 40:
            return "wide"
        if self.focal_length <= 70:
            return "normal"
        if self.focal_length <= 135:
            return "short_tele"
        return "tele"


def apply_orientation(
    image: Image.Image, rotation: int = 0, flip: bool = False
) -> Image.Image:
    """Return the photo as the user sees it: EXIF turn, mirror and manual turn."""
    image = ImageOps.exif_transpose(image)
    if flip:
        image = ImageOps.mirror(image)
    if rotation % 360:
        image = image.rotate(-rotation % 360, expand=True)
    return image


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().strip("\x00")
    return text


def _camera_name(make: str, model: str) -> str:
    make, model = _clean(make), _clean(model)
    if not model:
        return make
    if make and model.lower().startswith(make.split()[0].lower()):
        return model
    return f"{make} {model}".strip()


def _gps_coordinates(gps) -> tuple[float | None, float | None]:
    """Turn the GPS EXIF block into decimal degrees, with S and W negative."""
    def degrees(values) -> float | None:
        try:
            deg, minutes, seconds = (float(value) for value in values)
        except (TypeError, ValueError):
            return None
        return deg + minutes / 60 + seconds / 3600

    if not gps:
        return None, None
    latitude = degrees(gps.get(2))
    longitude = degrees(gps.get(4))
    if latitude is None or longitude is None:
        return None, None
    def reference(value, default: str) -> str:
        if isinstance(value, bytes):
            value = value.decode("ascii", "replace")
        return str(value or default).strip().upper()[:1]

    if reference(gps.get(1), "N") == "S":
        latitude = -latitude
    if reference(gps.get(3), "E") == "W":
        longitude = -longitude
    return round(latitude, 6), round(longitude, 6)


def _shutter(value) -> str:
    try:
        exposure = float(value)
    except (TypeError, ValueError):
        return ""
    if exposure <= 0:
        return ""
    if exposure >= 1:
        return f"{exposure:g}s"
    return f"1/{round(1 / exposure)}s"


def _aspect(width: int, height: int) -> str:
    if not width or not height:
        return ""
    ratio = width / height
    label = min(_ASPECTS, key=lambda item: abs(item[0] - ratio))[1]
    return label


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def analyze_photo(path: str | Path) -> PhotoInfo:
    """Open a photo and return its measurable properties. Raises OSError/ValueError."""
    file = Path(path)
    if not file.exists():
        raise FileNotFoundError(f"File not found: {file}")
    if file.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported format: {file.suffix}")

    with Image.open(file) as img:
        img.load()
        try:
            exif = img.getexif()
        except Exception:  # broken EXIF must never stop the analysis
            exif = {}

        def tag(name: str):
            return exif.get(_EXIF[name]) if name in _EXIF else None

        width, height = img.size
        # A phone stores the pixels sideways and marks the turn in EXIF.
        turned = int(_to_float(tag("Orientation")) or 1) in (5, 6, 7, 8)
        if turned:
            width, height = height, width
        info = PhotoInfo(
            path=str(file),
            width=width,
            height=height,
            megapixels=round(width * height / 1_000_000, 1),
            aspect=_aspect(width, height),
        )
        info.orientation = (
            "square" if abs(width - height) <= 0.02 * max(width, height, 1)
            else "portrait" if height > width
            else "landscape"
        )

        info.camera = _camera_name(tag("Make"), tag("Model"))
        info.taken_at = _clean(tag("DateTimeOriginal") or tag("DateTime"))
        iso = _to_float(tag("ISOSpeedRatings") or tag("PhotographicSensitivity"))
        info.iso = int(iso) if iso else None
        info.aperture = _to_float(tag("FNumber"))
        info.shutter = _shutter(tag("ExposureTime"))
        info.focal_length = _to_float(tag("FocalLength"))
        info.lens = _clean(tag("LensModel"))
        try:
            gps_block = exif.get_ifd(0x8825)
        except Exception:
            gps_block = {}
        info.gps_latitude, info.gps_longitude = _gps_coordinates(gps_block)

        rgb = img.convert("RGB")
        if max(rgb.size) > 320:
            rgb.thumbnail((320, 320))

        means = ImageStat.Stat(rgb).mean
        red, green, blue = means[0], means[1], means[2]
        info.brightness = round(
            min(1.0, max(0.0, (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255)), 3
        )
        luma = rgb.convert("L")
        info.contrast = round(min(1.0, ImageStat.Stat(luma).stddev[0] / 70.0), 3)
        info.warmth = round((red - blue) / 255.0, 3)

        try:
            quantized = rgb.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
            palette = quantized.getpalette() or []
            counts = sorted(quantized.getcolors(maxcolors=1 << 20) or [], reverse=True)
        except Exception:
            counts, palette = [], []
        total = sum(count for count, _ in counts) or 1
        colors: list[tuple[tuple[int, int, int], int]] = []
        for count, index in counts[:5]:
            chunk = palette[index * 3 : index * 3 + 3]
            if len(chunk) == 3:
                colors.append(((chunk[0], chunk[1], chunk[2]), count))
        if colors:
            info.palette = [f"#{r:02x}{g:02x}{b:02x}" for (r, g, b), _ in colors]
            saturation = 0.0
            for (r, g, b), count in colors:
                hue_sat = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[1]
                saturation += hue_sat * (count / total)
            info.saturation = round(min(1.0, saturation), 3)
            info.monochrome = info.saturation < 0.09

    return info


def metadata_text(
    info: PhotoInfo, language: str = "en", include_gps: bool = True
) -> str:
    """Camera, lens and settings as plain lines, ready to paste."""
    lines: list[str] = []
    if info.camera:
        lines.append(f"{translate(language, 'camera')}: {info.camera}")
    if info.lens:
        lines.append(f"{translate(language, 'lens')}: {info.lens}")
    exposure = info.exposure_text
    if exposure:
        lines.append(f"{translate(language, 'exposure')}: {exposure}")
    if info.focal_length:
        lines.append(f"{translate(language, 'focal')}: {info.focal_length:g} mm")
    if info.taken_at:
        lines.append(f"{translate(language, 'taken')}: {info.taken_at}")
    if include_gps and info.gps_position:
        lines.append(f"{translate(language, 'gps')}: {info.gps_position}")
    if info.palette:
        lines.append(f"{translate(language, 'palette')}: {' '.join(info.palette[:5])}")
    return "\n".join(lines)
