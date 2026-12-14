"""Genera un PDF del CV base (sin customización por oferta).

Toma cv_base.json tal cual, lo manda a Reactive Resume y descarga el PDF.
Útil para tener un CV genérico ATS-friendly listo para subir a talent databases
o portales que no requieren customización por puesto.

Uso:
    python generate_base_cv.py
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from ats_report import build_report
from rxresume_downloader import download_cv_pdf

CV_BASE_PATH = Path("cv_base.json")


def main():
    if not os.getenv("REACTIVE_RESUME_API_KEY"):
        print("ERROR: Falta REACTIVE_RESUME_API_KEY en .env")
        print("Generala en rxresu.me → Settings → API Keys")
        sys.exit(1)

    if not os.getenv("BASE_RESUME_ID"):
        print("ERROR: Falta BASE_RESUME_ID en .env")
        sys.exit(1)

    cv_data = json.loads(CV_BASE_PATH.read_text(encoding="utf-8"))

    job_info = {
        "title": "cv",
        "company": "base",
        "description": "",
        "url": "",
    }

    print("Generando PDF del CV base (sin customización)...")
    try:
        pdf_path = download_cv_pdf(cv_data, job_info, "Spanish")
        print(f"\nCV base generado: {pdf_path}")
        print(build_report(pdf_path, cv_data, [], "Spanish"))
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
