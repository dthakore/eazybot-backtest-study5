from dataclasses import dataclass


@dataclass(frozen=True)
class Setting:
    name: str
    default: float
    min: float
    max: float
    unit: str
    description: str


def resolve_settings(schema, given):
    """Fill defaults, reject unknown names, and keep every value inside its allowed range."""
    given = dict(given or {})
    known = {s.name: s for s in schema}
    unknown = sorted(set(given) - set(known))
    if unknown:
        raise ValueError("Unknown setting(s): " + ", ".join(unknown) + ". Allowed: " + ", ".join(known))
    out, notes = {}, []
    for s in schema:
        v = given.get(s.name, s.default)
        if isinstance(v, bool):
            v = float(v)
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"Setting {s.name} must be a number, got {v!r}")
        if v < s.min or v > s.max:
            clamped = min(max(v, s.min), s.max)
            notes.append(f"{s.name} {v:g} is outside {s.min:g}-{s.max:g}, so {clamped:g} was used")
            v = clamped
        out[s.name] = v
    return out, notes
