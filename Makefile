.PHONY: run test check

run:
	python3 app.py

test:
	python3 -m unittest discover -s tests -v

check:
	python3 -m compileall -q app.py quickhelp tests
