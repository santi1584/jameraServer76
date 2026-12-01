# Town areas for music

Run `python3 tools/export-town-areas.py` from the repository root to print a JSON
object with a `towns` array. Every town in the map supplies its numeric `id`,
Latin-1 `name` converted to Unicode, `temple` position (`x`, `y`, `z`) and an
`areas` array. Each area covers the inclusive rectangle `x1`, `y1`, `x2`, `y2`
on one floor `z`.

To generate the flat array consumed by otclient-web's music player, run
`python3 tools/export-town-areas.py --client-zones > jamera-zones.json`.
Each entry carries the town name, `mood` set to `town`, inclusive X and Y
bounds and identical `z1` and `z2` floor values. The client can edit this
file when choosing its music. Generation happens offline.

The export includes house and protection-zone tiles on floors 0 through 7.
House ownership comes from the town ID in the map's house XML. Other
protection-zone tiles go to the nearest temple in squared horizontal distance,
with equal distances resolved by the lower town ID. This is a music-area
convention. It can assign remote protection zones to a town. Areas contain
exactly the selected tiles, including gaps between buildings.

Supply a different OTBM path as the positional argument. The map supplies the
house filename by default. Override it with `--houses` and pass the server's
effective item catalog with `--items` for custom worlds. An unknown house
town prevents export.
