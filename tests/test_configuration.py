from datetime import timedelta
from annapurna import db
from annapurna.configuration import environment
from annapurna.safety import now,stamp
from conftest import sign_in


def test_local_env_is_literal_and_process_settings_win(tmp_path,monkeypatch):
    path=tmp_path/'.env';path.write_text('NVIDIA_API_KEY="literal-${HOME}-$(echo unsafe)"\nPORT=5059\n')
    monkeypatch.setenv('ANNAPURNA_ENV_FILE',str(path));monkeypatch.delenv('NVIDIA_API_KEY',raising=False)
    monkeypatch.setenv('PORT','5060')
    config=environment()
    assert config['NVIDIA_API_KEY']=='literal-${HOME}-$(echo unsafe)'
    assert config['PORT']=='5060'


def test_expired_batches_do_not_inflate_available_count(app,client):
    sign_in(client,'admin');before=client.get('/api/state').json['analytics']['available']
    assert before==2
    with app.app_context():
        db().execute("UPDATE foods SET consume_by=? WHERE status='available'",(stamp(now()-timedelta(minutes=1)),));db().commit()
    s=client.get('/api/state').json
    assert s['analytics']['available']==0
    assert len([f for f in s['foods'] if f['status']=='available'])==2 # audit history preserved
