"""Grounded delivery answers. No external model, guessed dispatch, or inferred GPS."""
import time
from sqlalchemy import select
from .models import Shipment, User, Batch

TEXT = {
'en': dict(empty='No deliveries are allocated to your organization yet. Publish a need in Demand; allocation follows confirmed supply and administrator review.', states=['Reserved; food has NOT been dispatched. Awaiting a driver.','Driver assigned; food has NOT been dispatched. Pickup is not confirmed.','Dispatched: pickup confirmed. Food is on the way; arrival is not yet confirmed.','Drop-off confirmed. Your organization still needs to inspect and acknowledge the actual meals received.','Receipt confirmed. Delivery is complete.','Cancelled. This delivery will not proceed.'], unknown='Status unavailable; contact the administrator.',driver='Driver',unassigned='Not assigned',location='Last shared driver location',stale='Old location (over 5 minutes); this is NOT the current position.',fresh='A recent shared fix, not continuous live tracking.',missing='Driver location has not been shared.',closed='Driver location is hidden after delivery or cancellation.',noeta='Arrival time is not guaranteed. Review the latest route estimate in Routes.',accepted='Accepted meals',meals='Allocated meals',help='I can check dispatch, delivery status and driver location for your selected rescue. I cannot change a delivery or certify food safety.'),
'hi': dict(empty='आपके संगठन को अभी कोई डिलीवरी आवंटित नहीं हुई है। Demand में ज़रूरत दर्ज करें; पुष्टि किए गए भोजन और व्यवस्थापक की समीक्षा के बाद आवंटन होता है।',states=['भोजन आरक्षित है; अभी रवाना नहीं हुआ। ड्राइवर की प्रतीक्षा है।','ड्राइवर नियुक्त है; भोजन अभी रवाना नहीं हुआ। पिकअप की पुष्टि बाकी है।','भोजन रवाना हो गया: पिकअप की पुष्टि हो गई। भोजन रास्ते में है; पहुँचने की पुष्टि बाकी है।','ड्रॉप की पुष्टि हो गई। आपका संगठन भोजन जाँचकर प्राप्त मात्रा की पुष्टि करे।','प्राप्ति की पुष्टि हो गई। डिलीवरी पूरी है।','डिलीवरी रद्द है। यह आगे नहीं बढ़ेगी।'],unknown='स्थिति उपलब्ध नहीं; व्यवस्थापक से संपर्क करें।',driver='ड्राइवर',unassigned='नियुक्त नहीं',location='ड्राइवर की आखिरी साझा लोकेशन',stale='पुरानी लोकेशन (5 मिनट से अधिक); यह वर्तमान स्थान नहीं है।',fresh='हाल में साझा किया गया स्थान; लगातार लाइव ट्रैकिंग नहीं।',missing='ड्राइवर ने लोकेशन साझा नहीं की है।',closed='डिलीवरी या रद्द होने के बाद ड्राइवर की लोकेशन छिपाई जाती है।',noeta='पहुँचने का समय निश्चित नहीं है। Routes में नवीनतम अनुमान देखें।',accepted='स्वीकार किए गए भोजन',meals='आवंटित भोजन',help='मैं चुनी गई डिलीवरी का रवाना होना, स्थिति और ड्राइवर की लोकेशन बता सकता हूँ। मैं डिलीवरी बदल या भोजन की सुरक्षा प्रमाणित नहीं कर सकता।'),
'kn': dict(empty='ನಿಮ್ಮ ಸಂಸ್ಥೆಗೆ ಇನ್ನೂ ವಿತರಣೆ ಹಂಚಿಕೆಯಾಗಿಲ್ಲ. Demand ವಿಭಾಗದಲ್ಲಿ ಬೇಡಿಕೆ ದಾಖಲಿಸಿ; ಆಹಾರ ದೃಢೀಕರಣ ಮತ್ತು ನಿರ್ವಾಹಕರ ಪರಿಶೀಲನೆಯ ನಂತರ ಹಂಚಿಕೆಯಾಗುತ್ತದೆ.',states=['ಆಹಾರ ಕಾಯ್ದಿರಿಸಲಾಗಿದೆ; ಇನ್ನೂ ರವಾನೆಯಾಗಿಲ್ಲ. ಚಾಲಕರಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ.','ಚಾಲಕರನ್ನು ನೇಮಿಸಲಾಗಿದೆ; ಆಹಾರ ಇನ್ನೂ ರವಾನೆಯಾಗಿಲ್ಲ. ಪಿಕಪ್ ದೃಢೀಕರಣ ಬಾಕಿಯಿದೆ.','ಆಹಾರ ರವಾನೆಯಾಗಿದೆ: ಪಿಕಪ್ ದೃಢಪಟ್ಟಿದೆ. ಆಹಾರ ದಾರಿಯಲ್ಲಿದೆ; ಆಗಮನ ಇನ್ನೂ ದೃಢಪಟ್ಟಿಲ್ಲ.','ತಲುಪಿಸಿರುವುದು ದೃಢಪಟ್ಟಿದೆ. ನಿಮ್ಮ ಸಂಸ್ಥೆ ಆಹಾರ ಪರಿಶೀಲಿಸಿ ಸ್ವೀಕರಿಸಿದ ಪ್ರಮಾಣವನ್ನು ದೃಢೀಕರಿಸಬೇಕು.','ಸ್ವೀಕೃತಿ ದೃಢಪಟ್ಟಿದೆ. ವಿತರಣೆ ಪೂರ್ಣಗೊಂಡಿದೆ.','ವಿತರಣೆ ರದ್ದಾಗಿದೆ. ಇದು ಮುಂದುವರಿಯುವುದಿಲ್ಲ.'],unknown='ಸ್ಥಿತಿ ಲಭ್ಯವಿಲ್ಲ; ನಿರ್ವಾಹಕರನ್ನು ಸಂಪರ್ಕಿಸಿ.',driver='ಚಾಲಕ',unassigned='ನೇಮಕವಾಗಿಲ್ಲ',location='ಚಾಲಕರು ಕೊನೆಯದಾಗಿ ಹಂಚಿಕೊಂಡ ಸ್ಥಳ',stale='ಹಳೆಯ ಸ್ಥಳ (5 ನಿಮಿಷಕ್ಕಿಂತ ಹೆಚ್ಚು); ಇದು ಈಗಿನ ಸ್ಥಳವಲ್ಲ.',fresh='ಇತ್ತೀಚೆಗೆ ಹಂಚಿಕೊಂಡ ಸ್ಥಳ; ನಿರಂತರ ನೇರ ಟ್ರ್ಯಾಕಿಂಗ್ ಅಲ್ಲ.',missing='ಚಾಲಕರು ಸ್ಥಳವನ್ನು ಹಂಚಿಕೊಂಡಿಲ್ಲ.',closed='ವಿತರಣೆ ಅಥವಾ ರದ್ದತಿಯ ನಂತರ ಚಾಲಕರ ಸ್ಥಳವನ್ನು ಮರೆಮಾಡಲಾಗುತ್ತದೆ.',noeta='ಆಗಮನದ ಸಮಯ ಖಚಿತವಲ್ಲ. Routes ವಿಭಾಗದಲ್ಲಿ ಇತ್ತೀಚಿನ ಅಂದಾಜು ನೋಡಿ.',accepted='ಸ್ವೀಕರಿಸಿದ ಊಟಗಳು',meals='ಹಂಚಿಕೆಯಾದ ಊಟಗಳು',help='ಆಯ್ದ ವಿತರಣೆಯ ರವಾನೆ, ಸ್ಥಿತಿ ಮತ್ತು ಚಾಲಕರ ಸ್ಥಳವನ್ನು ತಿಳಿಸಬಹುದು. ವಿತರಣೆ ಬದಲಿಸಲು ಅಥವಾ ಆಹಾರ ಸುರಕ್ಷತೆಯನ್ನು ಪ್ರಮಾಣೀಕರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ.')}
HUB_STATUS={'en':'Food is held at the hub for physical inspection. It has NOT departed for your organization.','hi':'भोजन हब पर जाँच के लिए रोका गया है। आपके संगठन के लिए अभी रवाना नहीं हुआ है।','kn':'ಆಹಾರವನ್ನು ಭೌತಿಕ ಪರಿಶೀಲನೆಗಾಗಿ ಹಬ್‌ನಲ್ಲಿ ಇರಿಸಲಾಗಿದೆ. ನಿಮ್ಮ ಸಂಸ್ಥೆಗೆ ಇನ್ನೂ ರವಾನೆಯಾಗಿಲ್ಲ.'}
STATUSES=['allocated','assigned','picked_up','delivered','received','cancelled']
def answer(s, receiver_id, language, shipment_id, message):
 t=TEXT[language];now=time.time()
 rows=list(s.scalars(select(Shipment).where(Shipment.receiver_id==receiver_id).order_by(Shipment.id.desc())))
 choices=[dict(id=x.id,title=s.get(Batch,x.batch_id).title) for x in rows]
 selected=next((x for x in rows if x.id==shipment_id),None) if shipment_id else None
 if shipment_id and not selected: return None
 if not selected and len(rows)==1:selected=rows[0]
 result=dict(at=now,language=language,choices=choices,shipment_id=selected.id if selected else None,location=None)
 if not rows:return dict(result,text=t['empty'])
 if not selected:return dict(result,text={'en':'Choose a rescue below so I can check the correct delivery.','hi':'सही डिलीवरी जाँचने के लिए नीचे एक डिलीवरी चुनें।','kn':'ಸರಿಯಾದ ವಿತರಣೆಯನ್ನು ಪರಿಶೀಲಿಸಲು ಕೆಳಗೆ ಒಂದು ವಿತರಣೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ.'}[language])
 sh=selected;driver=s.get(User,sh.driver_id) if sh.driver_id else None
 lines=[f"#{sh.id} · {s.get(Batch,sh.batch_id).title}",t['states'][STATUSES.index(sh.status)] if sh.status in STATUSES else HUB_STATUS[language] if sh.status=='at_hub' else t['unknown'],f"{t['meals']}: {sh.meals}",f"{t['driver']}: {driver.name if driver else t['unassigned']}"]
 if sh.status in ('delivered','received','cancelled'):lines.append(t['closed'])
 elif driver and driver.location_at and 0<=now-driver.location_at:
  result['location']=dict(lat=driver.lat,lng=driver.lng,at=driver.location_at,stale=now-driver.location_at>300)
  lines.extend([t['location'],t['stale'] if result['location']['stale'] else t['fresh']])
 else:lines.append(t['missing'])
 if sh.status=='received':lines.append(f"{t['accepted']}: {sh.accepted or 0}")
 elif sh.status in ('allocated','assigned','picked_up'):lines.append(t['noeta'])
 lines.append(t['help'])
 return dict(result,text='\n'.join(lines))
