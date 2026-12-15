"""Chronological consumption forecasting; no model download or cloud inference."""
from datetime import date
import math
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
FEATURES=['weekday','planned_meals','expected_footfall','rain_mm','event_scale','holiday','lag_consumption','rolling7_consumption','same_weekday_consumption']
def features(day,planned,footfall,rain,event,holiday,prior):
 dt=date.fromisoformat(day);past=[h for h in prior if h.day<day]
 values=[h.consumed for h in past]
 same=[h.consumed for h in past if date.fromisoformat(h.day).weekday()==dt.weekday()]
 return [dt.weekday(),planned,footfall,rain,event,int(holiday),values[-1] if values else 0,float(np.mean(values[-7:])) if values else 0,same[-1] if same else (float(np.mean(values)) if values else 0)]
def predict(history,day,planned,footfall,rain,event,holiday):
 prior=sorted([h for h in history if h.day<day],key=lambda h:h.day)[-730:]
 if len(prior)<14:return dict(available=False,reason='At least 14 prior daily records required. No trained forecast is available.',records=len(prior))
 x=[features(h.day,h.prepared,h.footfall,h.rain_mm,h.event_scale,h.holiday,prior[:i]) for i,h in enumerate(prior)]
 y=np.array([h.consumed for h in prior],dtype=float)
 use_ml=len(prior)>=42
 cut=max(7,int(len(prior)*.8));baseline=np.array([row[-1] for row in x[cut:]])
 if use_ml:
  model=GradientBoostingRegressor(n_estimators=60,max_depth=2,loss='huber',random_state=17)
  model.fit(x[:cut],y[:cut]);test=np.maximum(0,model.predict(x[cut:]));mae=float(np.mean(abs(y[cut:]-test)))
  base_mae=float(np.mean(abs(y[cut:]-baseline)))
  # Prefer a transparent baseline when held-out boosting underperforms.
  use_ml=mae<=base_mae
 else:mae=base_mae=float(np.mean(abs(y[cut:]-baseline)))
 residual=abs(y[cut:]-(test if use_ml else baseline))
 error=float(np.quantile(residual,.9,method='higher'))
 inp=features(day,planned,footfall,rain,event,holiday,prior)
 if use_ml:model.fit(x,y);cons=max(0,float(model.predict([inp])[0]))
 else:cons=inp[-1]
 estimate=max(0,planned-cons)
 return dict(available=True,model='Gradient boosting' if use_ml else 'Same-weekday baseline',predicted_surplus=round(estimate),low=max(0,math.floor(planned-cons-error)),high=min(planned,math.ceil(max(0,planned-cons+error))),predicted_consumption=round(cons),holdout_mae_meals=round(mae if use_ml else base_mae,2),baseline_mae_meals=round(base_mae,2),interval='Empirical 90th-percentile holdout error band; coverage is not guaranteed.',records=len(prior),holdout_records=len(residual),features=FEATURES,synthetic=any(h.synthetic for h in prior),quality='Synthetic demo evidence only' if any(h.synthetic for h in prior) else 'Limited historical backtest; validate on future operations.',confidence='Uncertainty range shown, not a calibrated probability.')
