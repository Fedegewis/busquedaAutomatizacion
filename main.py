"""Entrada por URL: scrapea la oferta (LinkedIn o página de empresa) y corre
el pipeline. Si el scraping falla, pide los datos a mano."""
import pipeline

pipeline.require_env()

from job_scraper import scrape_job_url  # noqa: E402


def main():
    pipeline.banner()
    url = input("URL de la oferta (LinkedIn o empresa): ").strip()
    if not url:
        print("URL vacía. Saliendo.")
        return

    print("\n[1/4] Scrapeando oferta...")
    try:
        job_info = scrape_job_url(url)
    except Exception as e:
        print(f"Error al scrapear: {e}")
        print("Ingresá la descripción manualmente:")
        job_info = {
            "title": input("Título del puesto: ").strip(),
            "company": input("Empresa: ").strip(),
            "description": _multiline_input("Pegá la descripción (Enter vacío para terminar):"),
            "url": url,
        }

    pipeline.run(job_info)


def _multiline_input(prompt: str) -> str:
    print(prompt)
    lines = []
    while True:
        line = input()
        if line == "":
            if lines:
                break
        else:
            lines.append(line)
    return "\n".join(lines)


if __name__ == "__main__":
    main()
