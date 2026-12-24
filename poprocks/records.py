"""What is on record about a real building's own electricity. A record belongs to a spot on the map and not to a
building's number, so it survives a rebuild of the buildings."""


def spot(lon: float, lat: float) -> str:
    """A building's middle to about a meter, the way a link to its page says it."""
    return f"{lon:.5f},{lat:.5f}"
