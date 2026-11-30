"""Leitura (somente) da API de Marketing da Meta, conta act_996215044436751 (Yamys), v24.0.
A autenticação é injetada pelo proxy do ambiente: as chamadas vão sem access_token."""
import json,urllib.request,urllib.parse,sys
ACT='act_996215044436751'
def dia(D):
  """Totais da conta no dia D (AAAA-MM-DD): cliques no link, gasto (R$), valor das compras (omni_purchase)."""
  q=urllib.parse.urlencode({'level':'account','time_range':json.dumps({'since':D,'until':D}),
     'fields':'spend,inline_link_clicks,action_values'})
  j=json.load(urllib.request.urlopen(f'https://graph.facebook.com/v24.0/{ACT}/insights?{q}',timeout=90))
  r=(j.get('data') or [{}])[0]
  v=sum(float(a['value']) for a in r.get('action_values',[]) if a['action_type']=='omni_purchase')
  return int(r.get('inline_link_clicks',0)), round(float(r.get('spend',0)),2), round(v,2)
if __name__=='__main__': print(dia(sys.argv[1]))
