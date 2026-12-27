from sources import *
from bs4 import BeautifulSoup
official={
 'taiwan.zip':'https://media.taiwan.net.tw/XMLReleaseAll_public/v2.0/Zh_tw/Attraction-json.zip',
 'museum.xlsx':'https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/bwgcx/202211/P020260805405502997775.xlsx',
 'new_fz.html':'https://www.fuzhou.gov.cn/zwgk/tzgg/202601/t20260108_5268279.htm',
 'fzlist.html':'https://wlj.fuzhou.gov.cn/zwgk/ztzl/fzlyzn/wlml/202111/t20211103_4228716.htm',
 'qzmuseum.html':'https://www.quanzhou.gov.cn/zfb/xxgk/ztxxgk/ggwhty/whssml/201811/t20181109_788393.htm',
 'twinfo.html':'https://data.gov.tw/dataset/7777',
 'fjlist.html':'https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/bwgcx/',
 'qys.html':'https://quanzhou.gov.cn/zfb/xxgk/zfxxgkzl/ztzl/qys/zwxx/202507/t20250710_3188458.htm'}
if __name__=='__main__':
 with cf.ThreadPoolExecutor(3) as pool:list(pool.map(get,official.items()))
