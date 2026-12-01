"""Admit recovered exact FD sources, run the unchanged v2 harness once, capture its small originals."""
from pathlib import Path
import base64,contextlib,hashlib,io,json,os,re,runpy,stat,sys,traceback,zlib
sys.dont_write_bytecode=True
CONTROL=Path('/build-hwen-91bf/hwen-control-recovery-01')
CONTROL_IDENTITY={'st_dev': 113, 'st_ino': 21981681, 'st_mode': 16832, 'st_uid': 0, 'st_gid': 0}
CONTROL_NAMESPACE_ORIGIN={'receipt': {'bytes': 1365, 'sha256': '2aeac59a11b244c5c93358d256bc4b37a78811ccc60ca736376f6f1cc3cf50da'}, 'root_stat_at_creation': {'st_ctime_ns': 1796051398623884410, 'st_dev': 113, 'st_gid': 0, 'st_ino': 21981681, 'st_mode': 16832, 'st_mtime_ns': 1796051398623884410, 'st_nlink': 2, 'st_size': 3, 'st_uid': 0}}
ROOT=CONTROL/'hwen-owned-tree-fd-preparation01'
OUT=Path('/build-hwen-91bf/hwen-owned-tree-fd-selfcheck-02')
KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
PINS={'owned-tree-c704.txt': (7258, '6f1d56385f0022e77e40e4ec6568c4c94ed74b63567a10785888d08404c8ab9d'), 'owned-tree.diff': (12209, 'f8931d4d0b323e2ce9136c8c484ad7a4e1debb219115b753d2b4081e030fecd5'), 'owned_tree.py': (13904, '5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6'), 'prepared-source01.json': (1594, '3fa471a5835d9d6a25dba8003e11a135720f1c9b2f8e8abf315e6e845e9c5593'), 'prepared-tests01.json': (5672, 'f891f59ebff8e9a39314d5877ca64fa7cd2022cea42d98ae5fa14f088b8ee0f6'), 'run_tests.py': (15651, '0ae5a5edc57a63cfde3428404521f5cdf002068549ae3bfb0336be983b8f29bb'), 'run_tests02.py': (17344, 'd0c871a51994d1fba4307cd15efe0b1602a2b18b29dab3bd742233ea7cd5375c'), 'test_owned_tree_fd.py': (20986, 'fe63ea4606fa6647a1cef1c8d458542ff63bae3ff169553ffe81de3e58fdab9f'), 'test_owned_tree_fd02.py': (26505, 'bda301fb7f214781cb1b4f40a13496c53a9220ee3237ac4e2c38aed5be199015')}
PACKAGE_SHA='5135ec272c6a7413e8e56fee0b1082593f5312aba00729003866006f13b6b0d3'

def require(ok,message):
 if not ok:raise ValueError(message)
def stamp(path):
 value=path.lstat();return {key:getattr(value,key) for key in KEYS}
def ordinary(path):
 before=stamp(path)
 require(path.resolve(strict=True)==path and stat.S_ISREG(before['st_mode']) and before['st_nlink']==1
         and before['st_uid']==before['st_gid']==0,'canonical root-owned single-link input required')
 return before
def identity(path,wanted=None,limit=256*1024):
 before=ordinary(path)
 require(0<before['st_size']<=limit,'bounded public metadata/source required')
 raw=path.read_bytes();after=stamp(path)
 require(before==after and len(raw)==before['st_size'],'input changed while reading')
 result={'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stat':after}
 if wanted is not None:require((result['bytes'],result['sha256'])==wanted,'frozen source changed: '+path.name)
 return raw,result
require(os.geteuid()==0 and ROOT.resolve(strict=True)==ROOT and CONTROL.resolve(strict=True)==CONTROL,
        'canonical recovered Linux control namespace required')
control_before=stamp(CONTROL)
require(all(control_before[key]==wanted for key,wanted in CONTROL_IDENTITY.items()),'recovery control directory identity differs')
require(os.environ.get('PYTHONOPTIMIZE')=='0' and sys.flags.optimize==0,'explicit unoptimized harness required')
require(len(sys.argv)==2 and re.fullmatch('[0-9a-f]{64}',sys.argv[1]) is not None,
        'explicit completed recovery receipt SHA required')
recovery_sha=sys.argv[1]
recovery_raw,recovery_id=identity(ROOT/'recovery-result.json')
require(recovery_id['sha256']==recovery_sha,'recovery receipt pin differs')
recovery=json.loads(recovery_raw)
require(recovery.get('schema')=='tb371fc-owned-tree-fd-recovery-v1'
        and recovery.get('complete') is True and recovery.get('passed') is True
        and recovery.get('restored_source_count')==9 and set(recovery['files'])==set(PINS)
        and recovery.get('destination')==str(ROOT) and recovery['package']['sha256']==PACKAGE_SHA
        and recovery.get('source_bytes_modified') is False and recovery.get('tests_executed') is False
        and recovery.get('old_work_recreated') is False and recovery.get('historical_stat_not_used_as_current_stat') is True,
        'completed exact source recovery is required')
source_before={name:identity(ROOT/name,wanted)[1] for name,wanted in PINS.items()}
for name,current in source_before.items():
 require(recovery['files'][name]['current_copy']==current,'current restored identity differs: '+name)
 historical=recovery['files'][name]['historical_origin']
 if historical is not None:
  require(historical['path']!=current['path'],'historical origin was relabeled as current copy')
require(not os.path.lexists(OUT),'preserve any existing or partial FD02 test attempt')
harness_summary=io.StringIO();body_exit_code=None;body_error=None
saved_argv=sys.argv[:]
try:
 sys.argv=[str(ROOT/'run_tests02.py'),'--work',str(OUT)]
 with contextlib.redirect_stdout(harness_summary):
  try:runpy.run_path(str(ROOT/'run_tests02.py'),run_name='__main__');body_exit_code=0
  except SystemExit as error:
   body_exit_code=0 if error.code is None else error.code
   require(type(body_exit_code) is int,'harness noninteger SystemExit')
except BaseException:
 body_exit_code=1;body_error=traceback.format_exc()
finally:sys.argv=saved_argv
raw_summary=harness_summary.getvalue()
errors=[]
try:
 summary=json.loads(raw_summary)
 require(type(summary) is dict,'harness summary must be a single JSON object')
except BaseException as error:
 summary={'passed':False,'complete':False,'case_count':None,'output':None,'bytes':None,'sha256':None}
 errors.append('harness summary parse: '+repr(error))
source_after={}
for name,wanted in PINS.items():
 try:source_after[name]=identity(ROOT/name,wanted)[1]
 except BaseException as error:source_after[name]={'error':repr(error)}
source_unchanged=source_after==source_before
if not source_unchanged:errors.append('current recovered nine sources changed during test')
try:require(identity(ROOT/'recovery-result.json')[1]==recovery_id,'recovery receipt changed')
except BaseException as error:errors.append(repr(error))
cases=('sequential_churn_rlimit64','exit_is_not_reap_and_live_adoption',
       'missing_handle_and_invalid_fd','scan_error_signal_and_final_close')
files={};total=0
for name in ('result.json','execution-checkpoint.json',*(case+'/'+leaf for case in cases for leaf in ('result.json','case.log'))):
 path=OUT/name
 try:
  before=ordinary(path)
  require(before['st_size']<=2*1024**2,'small fixture file exceeds capture bound')
  with path.open('rb') as stream:raw=stream.read(2*1024**2+1)
  after=stamp(path)
  require(before==after and len(raw)==before['st_size'],'fixture original changed during capture')
  total+=len(raw);require(total<=4*1024**2,'inline fixture capture byte budget exceeded')
  files[name]={'path':str(path),'exists':True,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
               'stat_before':before,'stat_after':after,'stat_stable':True,
               'zlib_base64':base64.b64encode(zlib.compress(raw,9)).decode()}
 except FileNotFoundError:
  files[name]={'path':str(path),'exists':False}
 except BaseException as error:
  files[name]={'path':str(path),'error':repr(error)};errors.append(name+': '+repr(error))
try:
 if body_exit_code==0:
  require(summary.get('passed') is True and summary.get('complete') is True and summary.get('case_count')==4,
          'successful body has no complete four-case summary')
  result=files['result.json']
  require(result.get('exists') is True and summary.get('output')==str(OUT/'result.json')
          and (summary.get('bytes'),summary.get('sha256'))==(result['bytes'],result['sha256']),
          'harness summary differs from its actual result')
  require(all(files[case+'/'+leaf].get('exists') is True for case in cases for leaf in ('result.json','case.log')),
          'successful body omitted an actual case original')
except BaseException as error:errors.append(repr(error))
summary.update(body_exit_code=body_exit_code,harness_summary_raw=raw_summary,
  body_error=body_error,recovery_receipt=recovery_id,control_parent_stat=control_before,current_source_before=source_before,
  current_source_after=source_after,current_sources_unchanged=source_unchanged,
  current_source_stat_fields=9,harness_source_stat_fields=6,
  inline_capture={'schema':'tb371fc-owned-tree-fd-inline-capture-v2','files':files,
                  'actual_uncompressed_bytes':total,'directory_enumeration':False,
                  'no_test_reexecution':True,'raw_bytes_preserved':True},transport_errors=errors,
  kernel_media_or_export_executed=False)
payload=(json.dumps(summary,sort_keys=True,separators=(',',':'))+'\n').encode()
require(len(payload)<=1536*1024,'host single-JSON transport bound exceeded; remote originals retained')
sys.stdout.buffer.write(payload);sys.stdout.buffer.flush()
raise SystemExit(0 if body_exit_code==0 and not body_error and not errors and source_unchanged else 1)
