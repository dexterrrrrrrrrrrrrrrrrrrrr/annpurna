"""One process owns the durable SQLite queue; threads serve polling during inference."""
from annapurna.configuration import environment
settings=environment()
bind = '0.0.0.0:' + settings.get('PORT', '5055')
workers = 1
threads = 4
timeout = 240
graceful_timeout = 200
accesslog = '-'
errorlog = '-'
preload_app = False
# No management socket/home directory is needed in the non-root container.
control_socket_disable = True
