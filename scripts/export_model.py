"""Export an inspectable model from a dated kitchen CSV; never a field accuracy claim."""
import argparse,csv,json,hashlib,sys
from pathlib import Path
from types import SimpleNamespace
from datetime import date,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import joblib
from sklearn.metrics import r2_score
from desurplus.forecast import predict,features,model,FEATURES

def main():
 p=argparse.ArgumentParser();p.add_argument('--csv',required=True);p.add_argument('--out',required=True);a=p.parse_args()
 source=Path(a.csv);history=[]
 for r in csv.DictReader(source.open()):
  history.append(SimpleNamespace(day=date.fromisoformat(r['day']).isoformat(),prepared=int(r['prepared']),consumed=int(r['consumed']),footfall=int(r['footfall']),rain_mm=float(r['rain_mm']),event_scale=float(r['event_scale']),holiday=bool(int(r['holiday'])),synthetic=True))
 history.sort(key=lambda h:h.day)
 target=(date.fromisoformat(history[-1].day)+timedelta(days=1)).isoformat()
 last=history[-1];report=predict(history,target,last.prepared,last.footfall,last.rain_mm,last.event_scale,last.holiday)
 if not report['available']:raise SystemExit(report['reason'])
 rows=report['test_rows']
 report['r_squared_consumption']=r2_score([r['actual_consumed'] for r in rows],[r['predicted_consumed'] for r in rows])
 report['r_squared_surplus']=r2_score([r['actual_surplus'] for r in rows],[r['predicted_surplus'] for r in rows])
 report['source_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
 report['notice']='Generated example CSV; not real kitchen performance. R2 uses rounded saved test predictions. This export is separate from the 91-record walkthrough.'
 estimator=None
 if report['model']=='Gradient boosting':
  estimator=model();estimator.fit([features(h.day,h.prepared,h.footfall,h.rain_mm,h.event_scale,h.holiday,history[:i]) for i,h in enumerate(history)],[h.consumed for h in history])
 out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
 bundle=dict(estimator=estimator,features=FEATURES,selected_model=report['model'],report=report,history=[vars(h) for h in history])
 path=out/'kitchen-model.joblib';joblib.dump(bundle,path)
 loaded=joblib.load(path)
 assert loaded['features']==FEATURES
 if estimator is not None:
  sample=[features(target,last.prepared,last.footfall,last.rain_mm,last.event_scale,last.holiday,history)]
  assert estimator.predict(sample)[0]==loaded['estimator'].predict(sample)[0]
 (out/'training-results.json').write_text(json.dumps(report,indent=2))
 print(json.dumps(dict(records=len(history),selected_model=report['model'],split=report['split'],mae=report['holdout_mae_meals'],consumption_r2=report['r_squared_consumption'],surplus_r2=report['r_squared_surplus'],saved_model_reload_verified=True)))
if __name__=='__main__':main()
