import os
import uvicorn
if __name__=='__main__':uvicorn.run('desurplus.api:app',host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','5055')),workers=1)
