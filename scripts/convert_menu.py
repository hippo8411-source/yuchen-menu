"""Convert official Wujie kindergarten PDF to a review-only JSON candidate."""
import argparse, calendar, datetime, json, re, sys
from pathlib import Path
import pdfplumber

HEADER = ['日期','星期','上午點心','午餐',None,None,None,None,'水果','下午點心']
def clean(s):
    return None if s is None else re.sub(r'\s+', '', s)
def split(s):
    return [x for x in s.split('、') if x]
def convert(pdf, expected_month):
    with pdfplumber.open(pdf) as doc:
        if len(doc.pages) != 1: raise ValueError('預期單頁 PDF')
        tables = doc.pages[0].extract_tables()
    if len(tables) != 1: raise ValueError('預期單一表格')
    rows = [[clean(c) for c in r] for r in tables[0]]
    if len(rows)<3 or any(len(r)!=10 for r in rows) or rows[1]!=HEADER: raise ValueError('表格格式不符')
    m = re.fullmatch(r'五結鄉立幼兒園餐點表(\d{3})年(\d{1,2})月利澤分班', rows[0][0] or '')
    if not m: raise ValueError('官方標題不符')
    roc, month = map(int,m.groups()); year=roc+1911
    key=f'{year:04d}-{month:02d}'
    if key != expected_month: raise ValueError(f'年月不符：{key} != {expected_month}')
    days={}; errors=[]; seen=set(); previous=0
    for i,r in enumerate(rows[2:],3):
        try:
            d=int(r[0]); dt=datetime.date(year,month,d)
        except (ValueError,TypeError):
            errors.append(f'第 {i} 列日期不合法：{r[0]}'); continue
        k=dt.isoformat()
        if d in seen: errors.append(f'{k} 日期重複')
        if d<=previous: errors.append(f'{k} 日期順序異常')
        previous=d; seen.add(d)
        if r[1]!='一二三四五六日'[dt.weekday()]: errors.append(f'{k} 星期不符：官方 {r[1]}，實際 {"一二三四五六日"[dt.weekday()]}')
        if r[2:]==['',r[3],None,None,None,None,'',''] and r[3] and re.search('休|紀念日|放假|停課',r[3]):
            entry={'status':'holiday','label':r[3]}
        elif all(r[2:]) and r[8]=='水果' and r[6]=='青菜' and not any(re.search(r'\(cid:|�',c) for c in r[2:]):
            entry={'status':'menu','morning':split(r[2]),'lunch':r[3:8],'fruit':split(r[8]),'afternoon':split(r[9])}
        else:
            errors.append(f'{k} 餐點欄位或休假格式異常'); continue
        days.setdefault(k,entry)
    missing=[str(d) for d in range(1,calendar.monthrange(year,month)[1]+1) if datetime.date(year,month,d).weekday()<5 and d not in seen]
    if missing: errors.append('平日未列資料（需人工確認）：'+ '、'.join(missing))
    if errors: raise ValueError('\n'.join(errors))
    return {'month':key,'source':f'五結鄉立幼兒園利澤分班{roc}年{month}月餐點表','days':days}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('pdf',type=Path); p.add_argument('--month',required=True); p.add_argument('--output',required=True,type=Path); a=p.parse_args()
    try:
        data=convert(a.pdf,a.month)
        if a.output.suffix!='.json': raise ValueError('輸出必須為 JSON')
        with a.output.open('x',encoding='utf-8') as f: json.dump(data,f,ensure_ascii=False,indent=2); f.write('\n')
        print(f'{a.month}: {sum(d["status"]=="menu" for d in data["days"].values())} 供餐日，{sum(d["status"]=="holiday" for d in data["days"].values())} 休假日；待人工核對')
    except Exception as e:
        print(f'停止轉換：{e}',file=sys.stderr); return 1
    return 0
if __name__=='__main__': sys.exit(main())
