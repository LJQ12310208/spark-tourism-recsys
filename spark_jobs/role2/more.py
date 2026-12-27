from sources import *
refs={'tour':'jyxhttp/tour123'}
if __name__=='__main__':
 for n,ref in refs.items():
  for method,ext in [('view','json'),('download','zip')]:
   get((n+'.'+ext,'https://api.kaggle.com/v1/datasets/'+method+'/'+ref))
