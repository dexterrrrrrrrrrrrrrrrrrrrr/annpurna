"""One process owns the durable SQLite queue; threads serve polling during inference."""
import os
bind = '0.0.0.0:' + os.environ.get('PORT', '5055')
workers = 1
threads = 4
timeout = 240
graceful_timeout = 200
accesslog = '-'
errorlog = '-'
preload_app = False
# No management socket/home directory is needed in the non-root container.
control_socket_disable = True
