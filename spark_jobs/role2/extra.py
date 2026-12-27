"""Review only the metadata of sources rejected from ingestion."""
from sources import get
from more import refs
checks={'travel':'keit14/travel','lvy':'ygbigking/lvy-dataset','ctrip_check':'lihangzhuo/ctrip-travel-attraction-dataset-2027','ctrip2_check':'lihangzhuo/2027-trip-national-tourist-attraction-dataset','reviews':'thuwangzh/ctrip-tourist-reviews'}
if __name__=='__main__':
 for n,ref in checks.items():get((n+'.json','https://api.kaggle.com/v1/datasets/view/'+ref))
