.PHONY: install run test eval docker
install:
	python3 -m pip install -r requirements.txt
run:
	python3 -m uvicorn researchai.main:app --reload
test:
	python3 -m unittest discover -s tests -v
eval:
	python3 -m evals.run
docker:
	docker compose up --build
