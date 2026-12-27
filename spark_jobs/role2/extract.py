import osmium as o,json,sys,collections,time
from pathlib import Path
from shapely.geometry import Polygon
from shapely import to_wkb
from statistics import mean
kinds={
 'tourism':'attraction museum gallery theme_park zoo aquarium viewpoint artwork alpine_hut camp_site picnic_site yes',
 'historic':'archaeological_site castle fort ruins memorial monument monastery temple city_gate citywalls building battlefield manor palace tomb shrine tower wreck wayside_shrine',
 'leisure':'park garden nature_reserve water_park amusement_arcade resort beach_resort hot_spring',
 'amenity':'place_of_worship arts_centre planetarium',
 'natural':'peak volcano cave_entrance beach hot_spring arch rock stone cliff bay cape lake',
 'landuse':'recreation_ground village_green',
 'waterway':'waterfall','geological':'palaeontological_site',
 'water':'lake','man_made':'lighthouse tower','boundary':'national_park protected_area','place':'island islet',
 'building':'temple pagoda shrine monastery cathedral palace castle museum',
 'attraction':'roller_coaster animal train water_slide carousel big_wheel'}
pairs=[(k,v) for k,s in kinds.items() for v in s.split()]
def extract(region):
 src=Path('raw')/(region+'.osm.pbf')
 dest=Path('work');dest.mkdir(exist_ok=True)
 out=dest/(region+'.jsonl')
 counts=collections.Counter()
 with out.with_suffix('.tmp').open('w',encoding='utf8') as f:
  data=o.FileProcessor(str(src),o.osm.NODE|o.osm.WAY).with_locations('sparse_mem_array').with_filter(o.filter.KeyFilter('name','name:zh','name:zh-Hans')).with_filter(o.filter.TagFilter(*pairs))
  for obj in data:
   t=dict(obj.tags);name=t.get('name:zh-Hans') or t.get('name:zh') or t.get('name')
   typ=next(k for k,v in kinds.items() if t.get(k) and t[k] in v.split())
   kind=typ+'='+t[typ]
   if kind=='man_made=tower' and t.get('tower:type') not in ('observation','pagoda','bell_tower','watchtower'):continue
   area=''
   if obj.is_node(): x,y=obj.location.lon,obj.location.lat
   else:
    pts=[(p.lon,p.lat) for p in obj.nodes if p.location.valid()]
    if not pts:continue
    if len(pts)>3 and pts[0]==pts[-1]:
     poly=Polygon(pts)
     if poly.is_empty:continue
     pt=poly.representative_point();x,y=pt.x,pt.y
     if poly.area>0.0000003 and poly.is_valid:area=to_wkb(poly.simplify(.00002),hex=True)
    else:x,y=pts[len(pts)//2]
   counts[kind]+=1
   keep={k:v for k,v in t.items() if k in ('access','addr:full','addr:city','addr:district','addr:province','fee','description','description:zh','opening_hours','wikidata','wikipedia','website','alt_name','operator','religion','tourism','historic','heritage','leisure','natural','amenity','building','name','name:zh')}
   f.write(json.dumps([obj.type_str()+str(obj.id),name,kind,x,y,keep,area],ensure_ascii=False)+'\n')
 out.with_suffix('.tmp').replace(out)
 print(region,sum(counts.values()),counts.most_common(22))
if __name__=='__main__':extract(sys.argv[1])
