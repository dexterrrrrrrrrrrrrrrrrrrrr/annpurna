from annapurna.configuration import environment
settings=environment()
from annapurna import create_app

app = create_app()
if __name__ == '__main__':
    app.run(host=settings.get('HOST','127.0.0.1'), port=int(settings.get('PORT','5055')), debug=False)
