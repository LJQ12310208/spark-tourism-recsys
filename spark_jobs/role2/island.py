from pathlib import Path
import osmium as o,shapely as sh
from shapely.ops import polygonize
data=o.FileProcessor('raw/fujian.osm.pbf').with_locations('sparse_mem_array').with_filter(o.filter.TagFilter(('natural','coastline')))
lines=[]
for x in data:
 if x.is_way():
  pts=[(v.lon,v.lat) for v in x.nodes if v.location.valid()]
  if len(pts)>1 and any(118.05<a<118.084 and 24.42<b<24.47 for a,b in pts):lines.append(sh.LineString(pts))
polys=[p for p in polygonize(lines) if p.contains(sh.Point(118.07,24.447)) and .0001<p.area<.0003]
assert len(polys)==1
Path('work').mkdir(exist_ok=True)
Path('work/gulangyu.wkb').write_bytes(polys[0].wkb)
