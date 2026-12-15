"""Live analytics from kitchen history, stored forecasts and actual records."""
from sqlalchemy import select
from .models import History,Forecast
from .forecast import metrics

def kitchen_analysis(s,uid):
 rows=list(s.scalars(select(History).where(History.donor_id==uid).order_by(History.day)))
 prepared=sum(h.prepared for h in rows);consumed=sum(h.consumed for h in rows);lookup={h.day:h for h in rows}
 # First prediction per day prevents cherry-picking the best later scenario.
 forecasts=list(s.scalars(select(Forecast).where(Forecast.donor_id==uid).order_by(Forecast.created)))
 evaluated={}
 for f in forecasts:
  h=lookup.get(f.day)
  if not h or not f.report.get('available') or f.day in evaluated:continue
  # Only compare like production quantities. Other scenarios remain unscored.
  if f.planned!=h.prepared:continue
  evaluated[f.day]=dict(day=f.day,forecast_id=f.id,predicted=f.report['predicted_surplus'],actual=h.prepared-h.consumed,synthetic=h.synthetic or f.report.get('synthetic',False))
 actual=list(evaluated.values())
 return dict(records=len(rows),total_prepared=prepared,total_consumed=consumed,total_surplus=prepared-consumed,surplus_percent=round((prepared-consumed)/prepared*100,2) if prepared else None,synthetic=any(h.synthetic for h in rows),daily=[dict(day=h.day,prepared=h.prepared,consumed=h.consumed,surplus=h.prepared-h.consumed,footfall=h.footfall,rain_mm=h.rain_mm,synthetic=h.synthetic) for h in rows[-90:]],weekday=[dict(weekday=i,days=len(items),mean_surplus=round(sum(h.prepared-h.consumed for h in items)/len(items),2)) for i in range(7) if (items:=[h for h in rows if __import__('datetime').date.fromisoformat(h.day).weekday()==i])],feedback=dict(records=actual,metrics=metrics([r['actual'] for r in actual],[r['predicted'] for r in actual]) if actual else None,notice='First saved forecast per day, matching actual preparation only. No post-hoc choice of the best scenario.'))
