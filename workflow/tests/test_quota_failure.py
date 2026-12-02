import sys,unittest,datetime
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from quota_failure import classify
class Quota(unittest.TestCase):
 def test_specific_quota_and_time(self):
  now=datetime.datetime(2026,11,24,20,0,tzinfo=ZoneInfo('Asia/Shanghai'))
  result=classify("You’ve hit your usage limit. try again at 9:51 PM.",'Asia/Shanghai',now)
  self.assertEqual(datetime.datetime.fromtimestamp(result['retry_at']/1000,now.tzinfo).hour,21)
  self.assertIsNone(classify('business validation failed','Asia/Shanghai',now))
 def test_explicit_recovery_time_already_reached_retries_soon(self):
  now=datetime.datetime(2026,11,26,16,50,37,tzinfo=ZoneInfo('Asia/Shanghai'))
  result=classify('You have hit your usage limit. try again at 4:50 PM.','Asia/Shanghai',now)
  self.assertEqual(result['retry_at'],int((now+datetime.timedelta(minutes=1)).timestamp()*1000))
