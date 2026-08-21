"""Pure stat-math functions: no I/O, no DB, no network. Shared by scraper and web layer."""

MIRROR_POSITIONS = {
    "LW": ["RB", "LB"],
    "RW": ["RB", "LB"],
    "ST": ["CB"],
    "FW": ["CB"],
    "CM": ["CM", "DM"],
    "AM": ["CM", "DM"],
}


def per90(total, minutes):
    if not minutes:
        return None
    return total / minutes * 90


def rolling_avg(values, window=5):
    recent = [v for v in values[:window] if v is not None]
    if not recent:
        return None
    return sum(recent) / len(recent)


def mirror_positions(position):
    return MIRROR_POSITIONS.get(position)
