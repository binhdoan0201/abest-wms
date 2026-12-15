# ABEST WMS - Multi-platform Makefile

ifeq ($(OS),Windows_NT)
    VENV_BIN = .venv/Scripts
    PYTHON = $(VENV_BIN)/python.exe
    PIP = $(PYTHON) -m pip
    RUFF = $(VENV_BIN)/ruff.exe
    BLACK = $(VENV_BIN)/black.exe
    MYPY = $(VENV_BIN)/mypy.exe
    PYTEST = $(VENV_BIN)/pytest.exe
    UVICORN = $(VENV_BIN)/uvicorn.exe
    BASH = "C:/Program Files/Git/bin/bash.exe"
else
    VENV_BIN = .venv/bin
    PYTHON = $(VENV_BIN)/python
    PIP = $(PYTHON) -m pip
    RUFF = $(VENV_BIN)/ruff
    BLACK = $(VENV_BIN)/black
    MYPY = $(VENV_BIN)/mypy
    PYTEST = $(VENV_BIN)/pytest
    UVICORN = $(VENV_BIN)/uvicorn
    BASH = bash
endif

.PHONY: help install db-reset db-test lint typecheck test ci run-server run-client run-socket run-socket-gui run-socket-client run-desktop

help:
	@echo "Danh sach cac lenh ho tro:"
	@echo "  make install      - Tao moi truong ao va cai dat thu vien"
	@echo "  make db-reset     - Reset va seed CSDL (chay scripts/reset_db.sh)"
	@echo "  make db-test      - Chay kiem thu CSDL (chay scripts/run_db_tests.sh)"
	@echo "  make lint         - Kiem tra dinh dang ma nguon (Black & Ruff)"
	@echo "  make typecheck    - Kiem tra kieu tinh voi MyPy"
	@echo "  make test         - Chay Pytest tren CSDL rieng abest_wms_test (khong dung CSDL demo)"
	@echo "  make ci           - Chay toan bo kiem tra CI (lint + typecheck + db-test + test)"
	@echo "  make run-server   - Khoi chay FastAPI server backend"
	@echo "  make run-client   - Khoi chay FastAPI client web"
	@echo "  make run-socket   - Khoi chay socket server TCP (cong 9000)"
	@echo "  make run-socket-gui - Socket server kem man hinh theo doi 3 tab nhat ky"
	@echo "  make run-socket-client - Client dong lenh ket noi socket server"
	@echo "  make run-desktop     - Client desktop (Tkinter) ket noi socket server"

install:
	python -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r server/requirements.txt
	$(PIP) install -r client/requirements.txt

db-reset:
	$(BASH) scripts/reset_db.sh

db-test:
	$(BASH) scripts/run_db_tests.sh

lint:
	$(BLACK) --check .
	$(RUFF) check .

typecheck:
	$(MYPY) server client scripts netproto common desktop

test:
	$(BASH) scripts/test_local.sh

ci: lint typecheck db-test test

run-server:
	$(UVICORN) server.app.main:app --host 0.0.0.0 --port 8000 --reload

run-client:
	$(UVICORN) client.app.main:app --host 0.0.0.0 --port 3000 --reload

run-socket:
	$(PYTHON) -m server.socket_app

run-socket-gui:
	$(PYTHON) -m server.socket_app --gui

run-socket-client:
	$(PYTHON) -m scripts.socket_client

run-desktop:
	$(PYTHON) -m desktop
