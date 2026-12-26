# renima-maps

Offline map packages for the Renima app (one file per province of Iraq).

- Source: OpenStreetMap via Geofabrik (`iraq-latest.osm.pbf`). Data © OpenStreetMap contributors, ODbL.
- Each `<province>-<version>.zip` holds `tiles.pmtiles` (map, OpenMapTiles schema, zoom 0–14), `cells/roads_*.json`
  and `cells/names_*.json` (roads and names for offline search and directions), `hazards.json` (bumps, checkpoints)
  and `info.json`.
- `manifest.json` (in the latest release) lists each file's version, size, date, SHA-256, download address and the
  previous file (for going back).
- `.github/workflows/build.yml` builds everything on the 3rd of every month; it can be started by hand with chosen
  provinces (`halabja,erbil`).
