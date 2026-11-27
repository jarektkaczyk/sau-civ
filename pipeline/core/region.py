"""The one place that says which part of the world the map draws.

Everything else (projection, source windows, grid) reads these constants.
"""

NAME = "Saudi Arabia"
SLUG = "saciv"

# Map window (lon/lat): the kingdom plus a margin of its neighbours, the Red Sea and the Gulf.
LON = (33.0, 57.0)
LAT = (15.0, 33.0)
# The part of that window the map draws (the sources keep the wider window so every hex has data).
VIEW_LON = (33.9, 56.5)
VIEW_LAT = (15.5, 32.9)
# The drawn rectangle in Albers km (x0, y0, x1, y1; y up): the kingdom's bounding box (Empty Quarter and Red Sea coast)
# plus a margin, inside the largest rectangle that the source window covers.
VIEW_BOX = (-1050.0, -900.0, 1120.0, 995.0)
# Spherical Albers equal-area; the centre sits near the middle of the kingdom.
ALBERS = {"lat1": 17.0, "lat2": 31.0, "lat0": 24.0, "lon0": 45.0}
HEX_RADIUS_KM = 12.0
