"""The four intent-score bands. Mirrored in apps/web/src/lib/definitions.ts."""

RESOLUTION_FLOOR = 20
HIGH_INTENT = 40
DEEP_SIGNAL = 60
DISPLAY_STRONG = 70

INTENT_BANDS: dict[str, tuple[int, str]] = {
    "RESOLUTION_FLOOR": (
        RESOLUTION_FLOOR,
        "Minimum intent before Beam may try to identify a visitor (waivers apply)",
    ),
    "HIGH_INTENT": (HIGH_INTENT, "The qualified / hot visitor bar"),
    "DEEP_SIGNAL": (DEEP_SIGNAL, "Gate for social and content lookups"),
    "DISPLAY_STRONG": (DISPLAY_STRONG, "Strongest dashboard colour band"),
}
