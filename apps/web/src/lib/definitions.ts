// Mirror of apps/api/definitions. tests/unit/test_definitions_frontend_drift.py
// parses this file line by line: keep one constant per line, no type annotations.
export const RESOLUTION_FLOOR = 20;
export const HIGH_INTENT = 40;
export const DEEP_SIGNAL = 60;
export const DISPLAY_STRONG = 70;
export const IDENTITY_STATUSES = ["anonymous", "candidate", "identified", "unresolvable", "vpn_filtered", "merged"] as const;
export const RETIRED_IDENTITY_STATUSES = ["verified", "provider_candidate"] as const;
export const RECENTLY_ACTIVE_CONTACT_LABEL = "Recently active contact";
