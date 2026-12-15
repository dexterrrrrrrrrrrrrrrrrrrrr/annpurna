"""Local daily-consumption prediction with selection separate from final testing."""
from datetime import date,timedelta
import hashlib,json,math
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
FEATURES=['weekday','planned_meals','expected_footfall','rain_mm','event_scale','holiday','lag_consumption','rolling7_consumption','same_weekday_consumption']
VERSION='daily-consumption-v3'
def features(day,planned,footfall,rain,event,holiday,prior):
 dt=date.fromisoformat(day);past=[h for h in prior if h.day<day];values=[h.consumed for h in past]
 same=[h.consumed for h in past if date.fromisoformat(h.day).weekday()==dt.weekday()]
 return [dt.weekday(),planned,footfall,rain,event,int(holiday),values[-1] if values else 0,float(np.mean(values[-7:])) if values else 0,float(np.mean(same[-4:])) if same else (float(np.mean(values[-7:])) if values else 0)]
def model():return GradientBoostingRegressor(n_estimators=100,max_depth=2,loss='huber',learning_rate=.06,random_state=17)
def bounded(values,prepared):return np.clip(values,0,np.asarray(prepared,dtype=float))
def metrics(actual,predicted):
 a=np.asarray(actual,dtype=float);p=np.asarray(predicted,dtype=float);err=a-p;den=float(np.abs(a).sum())
 return dict(mae=round(float(np.mean(abs(err))),3),rmse=round(float(np.sqrt(np.mean(err**2))),3),wape_percent=round(float(abs(err).sum()/den*100),3) if den else None,bias_meals=round(float(np.mean(p-a)),3),n=len(a))
def predict(history,day,planned,footfall,rain,event,holiday):
 prior=sorted([h for h in history if h.day<day],key=lambda h:h.day)[-730:]
 if len(prior)<14:return dict(available=False,reason='At least 14 prior daily records required. Import daily actuals to train a forecast.',records=len(prior),version=VERSION)
 inputs=dict(day=day,planned=planned,footfall=footfall,rain_mm=rain,event_scale=event,holiday=holiday)
 x=np.array([features(h.day,h.prepared,h.footfall,h.rain_mm,h.event_scale,h.holiday,prior[:i]) for i,h in enumerate(prior)])
 y=np.array([h.consumed for h in prior],dtype=float);prepared=np.array([h.prepared for h in prior]);n=len(prior)
 test_start=max(10,int(n*.85));selection_start=max(7,int(n*.65));test_start=max(selection_start+2,min(test_start,n-2))
 baseline=bounded(x[:,-1],prepared);chosen='Same-weekday baseline';ml=None;selection={};importances=[]
 if n>=42:
  ml=model();ml.fit(x[:selection_start],y[:selection_start]);v=bounded(ml.predict(x[selection_start:test_start]),prepared[selection_start:test_start]);base=baseline[selection_start:test_start]
  selection=dict(boosting_mae=metrics(y[selection_start:test_start],v)['mae'],baseline_mae=metrics(y[selection_start:test_start],base)['mae'],records=test_start-selection_start)
  if selection['boosting_mae']<selection['baseline_mae']:chosen='Gradient boosting'
  calibration=np.abs(y[selection_start:test_start]-(v if chosen=='Gradient boosting' else base))
 else:calibration=np.abs(y[selection_start:test_start]-baseline[selection_start:test_start])
 if chosen=='Gradient boosting':
  ml.fit(x[:test_start],y[:test_start]);test=bounded(ml.predict(x[test_start:]),prepared[test_start:])
 else:test=baseline[test_start:]
 score=metrics(y[test_start:],test);base_score=metrics(y[test_start:],baseline[test_start:]);error=float(np.quantile(calibration,.9,method='higher'))
 inp=features(day,planned,footfall,rain,event,holiday,prior)
 if chosen=='Gradient boosting':
  ml.fit(x,y);cons=float(bounded(ml.predict([inp]),[planned])[0]);importances=[dict(feature=k,importance=round(float(v),4)) for k,v in sorted(zip(FEATURES,ml.feature_importances_),key=lambda x:x[1],reverse=True)]
 else:cons=float(bounded([inp[-1]],[planned])[0])
 estimate=planned-cons;warnings=[]
 for idx,name,value in [(1,'planned meals',planned),(2,'footfall',footfall),(3,'rain',rain),(4,'event scale',event)]:
  lo,hi=float(x[:,idx].min()),float(x[:,idx].max())
  if value<lo or value>hi:warnings.append(f'{name} {value} is outside training range {lo:g}-{hi:g}; tree predictions do not reliably extrapolate.')
 gaps=sum((date.fromisoformat(b.day)-date.fromisoformat(a.day)).days>1 for a,b in zip(prior,prior[1:]))
 if gaps:warnings.append(f'{gaps} gaps in daily history; lag features use available prior observations.')
 horizon=(date.fromisoformat(day)-date.fromisoformat(prior[-1].day)).days
 if horizon>1:warnings.append(f'Last actual is {horizon} days before target; no intervening consumption is known. Treat as a scenario, not a validated multi-day forecast.')
 synthetic=any(h.synthetic for h in prior)
 fingerprint=hashlib.sha256(json.dumps([(h.day,h.prepared,h.consumed,h.footfall,h.rain_mm,h.event_scale,h.holiday,h.synthetic) for h in prior],separators=(',',':')).encode()).hexdigest()
 rows=[]
 for i,p in enumerate(test,start=test_start):
  low=max(0,prepared[i]-p-error);high=min(prepared[i],prepared[i]-p+error);actual=int(prepared[i]-y[i])
  rows.append(dict(day=prior[i].day,prepared=int(prepared[i]),actual_consumed=int(y[i]),predicted_consumed=round(float(p),2),actual_surplus=actual,predicted_surplus=round(float(prepared[i]-p),2),low=round(float(low),2),high=round(float(high),2),covered=bool(low<=actual<=high)))
 coverage=sum(r['covered'] for r in rows)/len(rows)*100
 return dict(available=True,model=chosen,version=VERSION,inputs=inputs,predicted_surplus=round(estimate),low=max(0,math.floor(estimate-error)),high=min(planned,math.ceil(estimate+error)),predicted_consumption=round(cons),holdout_mae_meals=score['mae'],baseline_mae_meals=base_score['mae'],metrics=score,baseline_metrics=base_score,selection=selection,split=dict(training=selection_start,selection=test_start-selection_start,untouched_test=n-test_start),test_rows=rows,observed_interval_coverage_percent=round(coverage,2),interval='Empirical error band calibrated on selection days; final test coverage reported separately. Future coverage is not guaranteed.',records=n,holdout_records=len(rows),features=FEATURES,feature_importance=importances,synthetic=synthetic,quality='Synthetic demo evidence only' if synthetic else 'User-entered kitchen history; independent field accuracy not yet established.',confidence='Error and coverage are measured on held-out days, not a claimed accuracy percentage.',warnings=warnings,data_fingerprint=fingerprint,last_actual_day=prior[-1].day,evaluated_horizon='One-day forecasts using only actuals available before each target day.')
