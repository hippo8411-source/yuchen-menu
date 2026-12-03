"""Discover official menus; create review artifacts only, never modify live data."""
import argparse, datetime as dt, json, re, shutil, tempfile, time
from pathlib import Path
from urllib.parse import urljoin, urlsplit, parse_qs
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup
from convert_menu import convert

ROOT=Path(__file__).resolve().parents[1]
HOST='ilwct.e-land.gov.tw'
DOWNLOAD_HOST='www-ws.e-land.gov.tw'
LIST=f'https://{HOST}/News.aspx?n=13502&sms=13339'
LIMIT=20*1024*1024

def official(url):
    p=urlsplit(url)
    if p.scheme!='https' or (p.hostname not in (HOST, DOWNLOAD_HOST) or (p.hostname == DOWNLOAD_HOST and p.path.lower() != '/download.ashx')) or p.username or p.password or p.port not in (None,443):
        raise ValueError('非允許的官方 HTTPS 網址: '+url)
    return url

def fetch(session,url):
    for _ in range(6):
        official(url)
        is_attachment=urlsplit(url).hostname==DOWNLOAD_HOST
        attempts=3 if is_attachment else 2
        for attempt in range(1, attempts+1):
            try:
                print(f'連線 {urlsplit(url).hostname}：第 {attempt}/{attempts} 次', flush=True)
                with session.get(url,timeout=(60 if is_attachment else 15,45),stream=True,allow_redirects=False) as r:
                    if r.is_redirect:
                        url=urljoin(url,r.headers['Location']); break
                    r.raise_for_status(); chunks=[]; size=0
                    for chunk in r.iter_content(65536):
                        size+=len(chunk)
                        if size>LIMIT: raise ValueError('下載超過大小限制')
                        chunks.append(chunk)
                    return b''.join(chunks),url
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, requests.exceptions.ChunkedEncodingError) as exc:
                print(f'網路連線失敗：{type(exc).__name__}', flush=True)
                if attempt==attempts: raise
                time.sleep(5*attempt)
            except requests.exceptions.HTTPError as exc:
                if exc.response is None or exc.response.status_code not in (429,500,502,503,504) or attempt==attempts: raise
                print(f'伺服器暫時錯誤：HTTP {exc.response.status_code}', flush=True)
                time.sleep(5*attempt)
    raise ValueError('轉址次數過多')

def title(month):
    y,m=map(int,month.split('-')); return f'{y-1911}年{m}月餐點表'

def normalize(s): return re.sub(r'\s+','',s)

def discover(html,base,month):
    pattern=re.compile(r'(?<!\d)'+re.escape(title(month))+r'(?!\d)')
    found=set()
    for a in BeautifulSoup(html,'html.parser').find_all('a',href=True):
        label=normalize(a.get_text(' ',strip=True)+' '+a.get('title',''))
        u=urljoin(base,a['href']); p=urlsplit(u)
        if pattern.search(label) and p.path.lower().endswith('/news_content.aspx') and parse_qs(p.query).get('s'):
            found.add(official(u))
    if len(found)>1: raise ValueError('同月份多筆公告，需要人工確認')
    return next(iter(found),None)

def pdf_links(html,base):
    result=set()
    for a in BeautifulSoup(html,'html.parser').find_all('a',href=True):
        u=urljoin(base,a['href']); p=urlsplit(u)
        label=normalize(a.get_text(' ',strip=True)+' '+a.get('title',''))
        if p.hostname in (HOST, DOWNLOAD_HOST) and ('.pdf' in u.lower() or 'pdf' in label.lower() or 'download.ashx' in p.path.lower()):
            result.add(official(u))
    return sorted(result)

def months_now():
    now=dt.datetime.now(ZoneInfo('Asia/Taipei')).date().replace(day=1)
    nxt=(now+dt.timedelta(days=32)).replace(day=1)
    return [x.strftime('%Y-%m') for x in (now,nxt)]

def write_candidate(out,month,pdf,data,months,detail,link):
    dest=out/month; dest.mkdir(parents=True,exist_ok=False)
    (dest/'data').mkdir(); (dest/'source').mkdir()
    (dest/'data'/f'{month}.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (dest/'data'/'index.json').write_text(json.dumps(sorted(set(months+[month])))+'\n',encoding='utf-8')
    shutil.copyfile(pdf,dest/'source'/(title(month)+'.pdf'))
    (dest/'REVIEW.txt').write_text(f'待人工核對，不可直接覆蓋既有月份\n公告：{detail}\nPDF：{link}\n年月：{month}\n供餐日：{sum(d["status"]=="menu" for d in data["days"].values())}\n休假日：{sum(d["status"]=="holiday" for d in data["days"].values())}\n',encoding='utf-8')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--month'); p.add_argument('--detail-url'); p.add_argument('--local-pdf',type=Path); p.add_argument('--output',type=Path,default=ROOT/'review-output'); a=p.parse_args()
    if (a.detail_url or a.local_pdf) and not a.month: p.error('指定來源必須指定年月')
    if a.detail_url and a.local_pdf: p.error('只能指定一種來源')
    if a.month and not re.fullmatch(r'20\d\d-(0[1-9]|1[0-2])',a.month): p.error('年月格式 YYYY-MM')
    months=json.loads((ROOT/'data/index.json').read_text(encoding='utf-8'))
    a.output.mkdir(parents=True,exist_ok=True)
    session=requests.Session(); session.headers['User-Agent']='WujieMenuReview/1.1.2 (monthly public menu check)'
    listing=None
    for month in [a.month] if a.month else months_now():
        if not a.month and month in months:
            print(month,'已有菜單，略過'); continue
        if a.local_pdf:
            data=convert(a.local_pdf,month); detail=link='本機官方 PDF 測試'; pdf=a.local_pdf
            write_candidate(a.output,month,pdf,data,months,detail,link); print(month,'本機測試成功'); continue
        if a.detail_url: detail=official(a.detail_url)
        else:
            if listing is None: listing=fetch(session,LIST)
            detail=discover(*listing,month)
            if detail is None:
                if a.month: raise ValueError('指定年月未找到公告，請核對網站或提供公告網址')
                print(month,'尚未找到公告（也可能公告格式變更）'); continue
        html,base=fetch(session,detail); links=pdf_links(html,base)
        if not links or len(links)>12: raise ValueError('公告 PDF 附件無法唯一辨識，請人工檢查')
        candidates=[]; errors=[]
        with tempfile.TemporaryDirectory() as td:
            for i,link in enumerate(links):
                try:
                    content,_=fetch(session,link)
                    if not content.startswith(b'%PDF-'): raise ValueError('不是 PDF')
                    pdf=Path(td)/f'{i}.pdf'; pdf.write_bytes(content)
                    data=convert(pdf,month); candidates.append((link,pdf,data))
                except Exception as e: errors.append(f'{link}: {e}')
            if len(candidates)!=1: raise ValueError(f'有效 PDF 數量 {len(candidates)}，停止：'+ '\n'.join(errors))
            link,pdf,data=candidates[0]; write_candidate(a.output,month,pdf,data,months,detail,link)
            print(month,'待審核資料已產生')
    print('檢查結束；沒有修改正式菜單。')

if __name__=='__main__': main()
