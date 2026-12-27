from sources import *
from collections import Counter
if __name__=='__main__':
 get(('CN.zip','https://download.geonames.org/export/dump/CN.zip'))
 with zipfile.ZipFile(raw/'CN.zip') as z:
  c=Counter(r.split(b'\t')[7] for r in z.open('CN.txt'))
 print(c.most_common(60))
