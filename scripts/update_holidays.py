import json,re,datetime,pathlib,urllib.request
from bs4 import BeautifulSoup
ROOT=pathlib.Path(__file__).resolve().parents[1]
FILE=ROOT/'holidays.json'
URL='https://bahrainbourse.com/en/Corporate%20Profile/AboutUs/Pages/Official-Holidays.aspx'

def parse(html,old):
    soup=BeautifulSoup(html,'html.parser'); result=[]
    for tr in soup.select('tr'):
        cells=tr.find_all('td',recursive=False)
        if len(cells)!=2: continue
        name=cells[0].get_text(' ',strip=True)
        dates=re.findall(r'\b\d{1,2}\s+[A-Za-z]+\s+20\d{2}\b',cells[1].get_text(' ',strip=True))
        if not dates: continue
        days=sorted(set(datetime.datetime.strptime(d,'%d %B %Y').date().isoformat() for d in dates))
        tentative='*' in name; name=re.sub(r'\s*-\s*14\d{2}\s*','',name.replace('*','')).strip()
        ar=next((h.get('ar','') for h in old if h['en'].casefold()==name.casefold()),'')
        result.append(dict(en=name,ar=ar,d=days[0],end=days[-1],tentative=tentative))
    if len(result)<5 or not any('national day' in h['en'].lower() for h in result): raise ValueError('Incomplete or missing holiday table; retaining previous calendar')
    return sorted(result,key=lambda h:h['d'])

if __name__=='__main__':
    old=json.loads(FILE.read_text()); req=urllib.request.Request(URL,headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(req,timeout=40) as response: html=response.read()
    new=parse(html,old['holidays']); years={h['d'][:4] for h in new}
    merged=sorted([h for h in old['holidays'] if h['d'][:4] not in years]+new,key=lambda h:h['d'])
    FILE.write_text(json.dumps(dict(source=URL,holidays=merged),ensure_ascii=False,indent=2)+'\n')
