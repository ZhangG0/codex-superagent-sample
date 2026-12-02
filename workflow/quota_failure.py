"""Classify an explicit host quota error, never a business task failure."""
import datetime,re,json
from zoneinfo import ZoneInfo

def classify(message,zone='UTC',now=None):
    if not isinstance(message,str) or not re.search(r"(?:hit your usage limit|usage limit reached)",message,re.I):return None
    current=now or datetime.datetime.now(ZoneInfo(zone));retry=current+datetime.timedelta(minutes=30)
    match=re.search(r'try again at\s+(\d{1,2}):(\d{2})\s*(AM|PM)?',message,re.I)
    if match:
        h,m=int(match[1]),int(match[2]);ampm=(match[3] or '').upper()
        if ampm:h=h%12+(12 if ampm=='PM' else 0)
        if 0<=h<24 and 0<=m<60:
            candidate=current.replace(hour=h,minute=m,second=0,microsecond=0)
            retry=candidate if candidate>current else current+datetime.timedelta(minutes=1)
    return {'kind':'quota','retry_at':int(retry.timestamp()*1000)}

def from_turn(reader,tid,turn_id,message,zone='UTC'):
    result=classify(message,zone)
    if result:return result
    if not turn_id:return None
    try:
        from pathlib import Path
        path=reader.call('thread/read',{'threadId':tid,'includeTurns':False})['thread']['path'];current=None
        for line in Path(path).open():
            try:r=json.loads(line)
            except ValueError:continue
            p=r.get('payload') or {}
            if r.get('type')=='event_msg' and p.get('type')=='task_started':current=p.get('turn_id')
            if r.get('type')=='event_msg' and p.get('type')=='error' and (p.get('turn_id') or current)==turn_id:
                error=p.get('error') or {};text=p.get('message') or (error.get('message') if isinstance(error,dict) else error)
                result=classify(text,zone)
                if result:return result
    except Exception:pass
    return None
