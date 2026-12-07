#!/usr/bin/env python3
# Rotina diaria Yamys: le os ultimos 3 dias (ate ontem, horario de Brasilia) no GA4, Vnda, Google Ads e Meta
# e grava na planilha YAMYS - Dados. Imprime so "OK" ou uma linha "ERRO: ...". Uso: python3 rotina.py [--dry-run]
import os,sys,json,base64,time,subprocess,tempfile,urllib.request,urllib.parse,collections
from datetime import date,datetime,timedelta,timezone
SHEET='1R3fIJHCbtNn1D9gwLFinl4G587MG5l1TsFRyKisQdRw'; GA4='482634584'; MCC='4167830880'; CID='7887681642'; ACT='act_996215044436751'
MES=['Jan','Fev','Mar','Abr','Mai','Jun','Jul','Ago','Set','Out','Nov','Dez']
ROTULOS={6:'Sessões (GA4)',8:'Pedidos (VNDA)',10:'Faturamento (VNDA)',14:'Direto',15:'Orgânico',16:'E-Mail',17:'Referral/Social',
 24:'Direto',25:'Orgânico',26:'E-Mail',27:'Referral/Social',44:'Sessoes',46:'Cliques',48:'Investimento',49:'Receita Painel',
 50:'Receita GA4',56:'Sessoes',58:'Cliques',60:'Investimento',61:'Receita Painel',62:'Receita GA4'}
TESTE='--teste' in sys.argv or '--dry-run' in sys.argv
def erro(m): print('ERRO: '+' '.join(str(m).split())[:300]); sys.exit(1)
def req(url,data=None,h=None,method=None,tries=3):
  for i in range(tries):
    try:
      r=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,headers=dict(h or {},**({'Content-Type':'application/json'} if data is not None else {})),method=method)
      return json.load(urllib.request.urlopen(r,timeout=120))
    except Exception as e:
      body=getattr(e,'read',lambda:b'')()[:200]
      if i==tries-1: raise RuntimeError(f'{url.split("?")[0][:80]}: {e} {body!r}')
      time.sleep(30*(i+1))
_tok={}
def token(scope):
  if scope in _tok: return _tok[scope]
  SA=json.loads(base64.b64decode(os.environ['GA4_SERVICE_ACCOUNT_JSON_B64']))
  b=lambda x: base64.urlsafe_b64encode(x).rstrip(b'='); n=int(time.time())
  hc=b(json.dumps({'alg':'RS256','typ':'JWT'}).encode())+b'.'+b(json.dumps({'iss':SA['client_email'],'scope':scope,'aud':'https://oauth2.googleapis.com/token','iat':n,'exp':n+3600}).encode())
  fd,k=tempfile.mkstemp(suffix='.pem')
  try:
    with os.fdopen(fd,'w') as f: f.write(SA['private_key'])
    sig=subprocess.run(['openssl','dgst','-sha256','-sign',k],input=hc,capture_output=True,check=True).stdout
  finally: os.remove(k)
  r=urllib.request.Request('https://oauth2.googleapis.com/token',data=urllib.parse.urlencode({'grant_type':'urn:ietf:params:oauth:grant-type:jwt-bearer','assertion':(hc+b'.'+b(sig)).decode()}).encode())
  _tok[scope]=json.load(urllib.request.urlopen(r,timeout=60))['access_token']; return _tok[scope]
def ga(body):
  j=req(f'https://analyticsdata.googleapis.com/v1beta/properties/{GA4}:runReport',body,{'Authorization':'Bearer '+token('https://www.googleapis.com/auth/analytics.readonly')})
  return [[v['value'] for v in r.get('dimensionValues',[])]+[v['value'] for v in r['metricValues']] for r in j.get('rows',[])]
def vnda(a,b):
  out=[];p=1
  while True:
    j=req(f'https://api.vnda.com.br/api/v2/orders?start={a}&finish={b}&per_page=100&page={p}',h={'Accept':'application/json'})
    out+=j; p+=1
    if len(j)<100: return out
def gads(D):
  j=req(f'https://googleads.googleapis.com/v24/customers/{CID}/googleAds:searchStream',{'query':f"SELECT metrics.clicks, metrics.cost_micros, metrics.conversions_value FROM customer WHERE segments.date = '{D}'"},
        {'Authorization':'Bearer '+token('https://www.googleapis.com/auth/adwords'),'login-customer-id':MCC})
  m=([x for ch in j for x in ch.get('results',[])] or [{}])[0].get('metrics',{})
  return int(m.get('clicks',0)),round(int(m.get('costMicros',0))/1e6,2),round(float(m.get('conversionsValue',0)),2)
def meta(D):
  q=urllib.parse.urlencode({'level':'account','time_range':json.dumps({'since':D,'until':D}),'fields':'spend,inline_link_clicks,action_values'})
  r=(req(f'https://graph.facebook.com/v24.0/{ACT}/insights?{q}').get('data') or [{}])[0]
  return int(r.get('inline_link_clicks',0)),round(float(r.get('spend',0)),2),round(sum(float(a['value']) for a in r.get('action_values',[]) if a['action_type']=='omni_purchase'),2)
def col(i):
  s='';i+=1
  while i: i,r=divmod(i-1,26); s=chr(65+r)+s
  return s
SH='https://sheets.googleapis.com/v4/spreadsheets/'+SHEET
def sh_get(rngs,opt):
  q='&'.join('ranges='+urllib.parse.quote(r) for r in rngs)
  return [v.get('values',[]) for v in req(f'{SH}/values:batchGet?{q}&valueRenderOption={opt}',h={'Authorization':'Bearer '+token('https://www.googleapis.com/auth/spreadsheets')})['valueRanges']]
try:
  fim=(datetime.now(timezone.utc)-timedelta(hours=3)).date()-timedelta(1)
  dias=[fim-timedelta(k) for k in (2,1,0)]
  ords=[o for o in vnda(str(dias[0]-timedelta(1)),str(fim+timedelta(2))) if o['status']=='confirmed']
  dados={}; avisos=[]
  for d in dias:
    D=d.isoformat(); dr=[{'startDate':D,'endDate':D}]
    tot=int(ga({'dateRanges':dr,'metrics':[{'name':'sessions'}]})[0][0])
    c=collections.defaultdict(lambda:[0,0.0]); s=collections.defaultdict(lambda:[0,0.0])
    for k,x,y in ga({'dateRanges':dr,'dimensions':[{'name':'sessionDefaultChannelGroup'}],'metrics':[{'name':'sessions'},{'name':'purchaseRevenue'}]}): c[k]=[int(x),float(y)]
    for k,x,y in ga({'dateRanges':dr,'dimensions':[{'name':'sessionSourceMedium'}],'metrics':[{'name':'sessions'},{'name':'purchaseRevenue'}],'limit':1000}): s[k]=[int(x),float(y)]
    v={6:tot,14:c['Direct'][0],15:c['Organic Search'][0]+c['Organic Shopping'][0],16:sum(x[0] for k,x in s.items() if 'mail' in k.split(' / ')[-1].lower()),
       17:c['Referral'][0]+c['Organic Social'][0],24:c['Direct'][1],25:c['Organic Search'][1]+c['Organic Shopping'][1],26:c['Email'][1],
       27:c['Referral'][1]+c['Organic Social'][1],44:s['google / cpc'][0],50:c['Paid Search'][1]+c['Cross-network'][1],
       56:s['facebook / cpc'][0]+s['Instagram / cpc'][0],62:c['Paid Social'][1]}
    od=[o for o in ords if (o.get('received_at') or '')[:10]==D]; v[8]=len(od); v[10]=sum(o['total'] for o in od)
    try: v[46],v[48],v[49]=gads(D)
    except Exception as e: avisos.append(f'Google Ads {D}: {e}')
    try: v[58],v[60],v[61]=meta(D)
    except Exception as e: avisos.append(f'Meta {D}: {e}')
    if c['Unassigned'][0]>150: avisos.append(f'{D}: {c["Unassigned"][0]} sessoes sem origem no GA4')
    dados[d]={k:round(x,2) for k,x in v.items()}
  abas=sorted({f'{MES[d.month-1]}{d.year%100:02d}' for d in dias})
  rot=dict(zip(abas,sh_get([f"'{a}'!C1:C62" for a in abas],'FORMATTED_VALUE')))
  ok_aba={a:all(len(rot[a])>=r and rot[a][r-1] and rot[a][r-1][0].strip()==t for r,t in ROTULOS.items()) for a in abas}
  grava=[]
  for d,v in dados.items():
    a=f'{MES[d.month-1]}{d.year%100:02d}'
    if not ok_aba[a]: avisos.append(f'aba {a} ausente ou fora do layout; {d} nao gravado'); continue
    L=col(22+d.day)
    for r,x in v.items(): grava.append((f"'{a}'!{L}{r}",x))
  fa=f'{MES[fim.month-1]}{fim.year%100:02d}'
  if ok_aba[fa]: grava.append((f"'{fa}'!E4",fim.day))
  if grava:
    form=sh_get([g[0] for g in grava],'FORMULA')
    bad=[g[0] for g,f in zip(grava,form) if f and str(f[0][0]).startswith('=')]
    if bad: erro('celula com formula, nada gravado: '+','.join(bad[:5]))
  if TESTE:
    print(json.dumps({str(d):v for d,v in dados.items()},ensure_ascii=False)); print('avisos:',avisos); print(f'TESTE: {len(grava)} celulas seriam gravadas'); print('OK'); sys.exit(0)
  if grava:
    req(f'{SH}/values:batchUpdate',{'valueInputOption':'RAW','data':[{'range':r,'values':[[x]]} for r,x in grava]},{'Authorization':'Bearer '+token('https://www.googleapis.com/auth/spreadsheets')},'POST')
    back=sh_get([g[0] for g in grava],'UNFORMATTED_VALUE')
    dif=[g[0] for g,b in zip(grava,back) if not b or abs(float(b[0][0])-float(g[1]))>0.005]
    if dif: erro('leitura de volta diferente em: '+','.join(dif[:5]))
  if avisos: erro('; '.join(avisos))
  print('OK')
except SystemExit: raise
except Exception as e: erro(f'{type(e).__name__}: {e}')
