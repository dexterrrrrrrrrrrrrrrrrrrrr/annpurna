.PHONY: run seed test
run:
	python run.py
seed:
	python -m flask --app run seed
test:
	python -m pytest -q
	node --check annapurna/static/app.js
